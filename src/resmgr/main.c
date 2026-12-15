/*
 * sts3215: QNX 8.0 resource manager that is the sole owner of an SO-101's Feetech STS3215 bus.
 * Registers /dev/sts3215/arm (commands + status) and /dev/sts3215/diag (read-only diagnostics).
 *
 * usage: sts3215 [-d serial_dev] [-b baud] [-c config] [-p poll_ms] [-U uid:gid] [-S] [-v]
 *   -U  after opening the bus and attaching its paths, drop to this uid:gid for good (recommended)
 *   -d  servo bus device (default /dev/serusb1, devc-serusb's first unit)
 *   -b  baud (default 1000000)
 *   -c  joint config file (limits, stall thresholds); default: adopt servo EEPROM limits
 *   -S  bus is the STS3215 simulator (shown in status, nothing else changes)
 *
 * Single-threaded: one dispatch loop handles client messages and the poll-timer pulse, so all bus
 * traffic and rule checks are serialised without locks. Licence: Apache-2.0.
 */
struct sts_ocb;
#define IOFUNC_OCB_T struct sts_ocb
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/iofunc.h>
#include <sys/dispatch.h>
#include <sys/neutrino.h>
#include <sys/procmgr.h>
#include <time.h>
#include <unistd.h>
#include <grp.h>

#include "../common/arm.h"
#include "../common/privdrop.h"

struct sts_ocb {
	iofunc_ocb_t hdr;
	uint32_t gen;               /* claim generation held by this open, 0 = none */
	struct sts_refusal last;    /* last refusal on this fd */
	uint32_t nrefusals;
	int is_diag;
	char *snap;                 /* read snapshot (taken at offset 0) */
	int snaplen;
	char wpart[256];            /* partial text line across writes */
	int wpartlen;
};

static struct arm g_arm;
static struct bus g_bus;
static struct arm_cfg g_cfg;
static const char *g_dev = "/dev/serusb1";
static int g_baud = 1000000;
static int g_verbose;
static iofunc_attr_t g_attr_arm, g_attr_diag;
static long long g_last_init_try;

static long long now_ms(void)
{
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (long long)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static void log_line(const char *s)
{
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	fprintf(stderr, "sts3215: %s\n", s);
	fflush(stderr);
}

static IOFUNC_OCB_T *ocb_calloc(resmgr_context_t *ctp, IOFUNC_ATTR_T *attr)
{
	(void)ctp;
	struct sts_ocb *o = calloc(1, sizeof *o);
	if (o)
		o->is_diag = (attr == &g_attr_diag);
	return o;
}

static void ocb_free(IOFUNC_OCB_T *o)
{
	free(o->snap);
	free(o);
}

static iofunc_funcs_t g_ocb_funcs = {.nfuncs = _IOFUNC_NFUNCS, .ocb_calloc = ocb_calloc, .ocb_free = ocb_free};
static iofunc_mount_t g_mount = {.funcs = &g_ocb_funcs};

static int io_close_ocb(resmgr_context_t *ctp, void *reserved, struct sts_ocb *o)
{
	/* Runs on close() and when the kernel tears down a dead client's fds. */
	if (o->gen)
		arm_client_gone(&g_arm, o->gen);
	return iofunc_close_ocb_default(ctp, reserved, &o->hdr);
}

static int io_open(resmgr_context_t *ctp, io_open_t *msg, RESMGR_HANDLE_T *handle, void *extra)
{
	if (handle == &g_attr_diag && (msg->connect.ioflag & _IO_FLAG_WR))
		return EACCES;
	return iofunc_open_default(ctp, msg, handle, extra);
}

static int io_read(resmgr_context_t *ctp, io_read_t *msg, struct sts_ocb *o)
{
	int st = iofunc_read_verify(ctp, msg, &o->hdr, NULL);
	if (st != EOK)
		return st;
	if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE)
		return ENOSYS;
	if (o->hdr.offset == 0 || !o->snap) {
		free(o->snap);
		o->snap = malloc(8192);
		if (!o->snap)
			return ENOMEM;
		o->snaplen = o->is_diag ? arm_format_diag(&g_arm, o->snap, 8192) : arm_format_status(&g_arm, o->snap, 8192);
		if (!o->is_diag && o->last.reason)
			o->snaplen += snprintf(o->snap + o->snaplen, (size_t)(8192 - o->snaplen), "this_fd_refusal: %s %s %s\n",
			                       arm_errno_name(o->last.err), arm_reason_name(o->last.reason), o->last.text);
	}
	off_t off = o->hdr.offset;
	int n = 0;
	if (off < o->snaplen) {
		n = o->snaplen - (int)off;
		if ((size_t)n > msg->i.nbytes)
			n = (int)msg->i.nbytes;
	}
	o->hdr.offset += n;
	_IO_SET_READ_NBYTES(ctp, n);
	SETIOV(ctp->iov, o->snap + off, n);
	return _RESMGR_NPARTS(n ? 1 : 0);
}

static int io_write(resmgr_context_t *ctp, io_write_t *msg, struct sts_ocb *o)
{
	int st = iofunc_write_verify(ctp, msg, &o->hdr, NULL);
	if (st != EOK)
		return st;
	if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE)
		return ENOSYS;
	size_t nbytes = _IO_WRITE_GET_NBYTES(msg);
	char buf[512];
	if (nbytes > sizeof buf - 1)
		return E2BIG;
	if (resmgr_msgget(ctp, buf, nbytes, sizeof msg->i) == -1)
		return errno;
	buf[nbytes] = 0;
	int err = 0;
	char *p = buf;
	for (;;) {
		char *nl = strchr(p, '\n');
		if (!nl) {
			/* keep a partial line; a write without a newline is executed as one line */
			if (*p) {
				struct sts_refusal r;
				err = arm_text_command(&g_arm, &o->gen, ctp->info.pid, p, now_ms(), &r);
				if (err) {
					o->last = r;
					o->nrefusals++;
				}
			}
			break;
		}
		*nl = 0;
		struct sts_refusal r;
		int e = arm_text_command(&g_arm, &o->gen, ctp->info.pid, p, now_ms(), &r);
		if (e) {
			o->last = r;
			o->nrefusals++;
			err = e;
			break; /* stop at the first refused line */
		}
		p = nl + 1;
	}
	if (err)
		return err;
	_IO_SET_WRITE_NBYTES(ctp, nbytes);
	return EOK;
}

static int io_devctl(resmgr_context_t *ctp, io_devctl_t *msg, struct sts_ocb *o)
{
	int st = iofunc_devctl_default(ctp, msg, &o->hdr);
	if (st != _RESMGR_DEFAULT)
		return st;
	void *data = _DEVCTL_DATA(msg->i);
	long long now = now_ms();
	struct sts_refusal r;
	int e = 0, outlen = 0;
	memset(&r, 0, sizeof r);
	if (o->is_diag && msg->i.dcmd != STS_DCMD_STATE)
		return EACCES;
	/* A devctl that carries data must carry all of it: a short message would otherwise be decoded from whatever an
	 * earlier message left in the receive buffer (rules in arm_devctl_size_check, tested on the host). */
	size_t hin = sizeof msg->i, hout = sizeof msg->o;
	size_t in_avail = (size_t)ctp->info.msglen > hin ? (size_t)ctp->info.msglen - hin : 0;
	size_t reply_cap = (size_t)ctp->msg_max_size > hout ? (size_t)ctp->msg_max_size - hout : 0;
	int sc = arm_devctl_size_check(msg->i.dcmd, msg->i.nbytes, in_avail, reply_cap);
	if (sc)
		return sc; /* EINVAL for a short payload or reply buffer, ENOSYS for an unknown command */
	switch (msg->i.dcmd) {
	case STS_DCMD_STATE:
		memcpy(data, &g_arm.st, sizeof g_arm.st);
		outlen = sizeof g_arm.st;
		break;
	case STS_DCMD_CLAIM: {
		struct sts_claim c;
		memcpy(&c, data, sizeof c);
		if (c.heartbeat_ms == UINT32_MAX)
			c.heartbeat_ms = 0; /* devctl clients always run a heartbeat */
		e = arm_claim(&g_arm, &o->gen, ctp->info.pid, &c, now, &r);
		break;
	}
	case STS_DCMD_RELEASE:
		e = arm_release(&g_arm, o->gen);
		o->gen = 0;
		break;
	case STS_DCMD_HEARTBEAT:
		e = arm_owner_check(&g_arm, o->gen, &r);
		if (!e)
			arm_heartbeat(&g_arm, o->gen, now);
		break;
	case STS_DCMD_TORQUE: {
		struct sts_torque t;
		memcpy(&t, data, sizeof t);
		e = arm_torque(&g_arm, o->gen, &t, now, &r);
		break;
	}
	case STS_DCMD_GOALS: {
		struct sts_goals g;
		memcpy(&g, data, sizeof g);
		e = arm_goals(&g_arm, o->gen, &g, now, &r);
		break;
	}
	case STS_DCMD_CLEAR_FAULT: {
		struct sts_mask m;
		memcpy(&m, data, sizeof m);
		e = arm_clear_fault(&g_arm, o->gen, m.mask, now, &r);
		break;
	}
	case STS_DCMD_LAST_REFUSAL:
		o->last.count = o->nrefusals;
		memcpy(data, &o->last, sizeof o->last);
		outlen = sizeof o->last;
		break;
	default:
		return ENOSYS;
	}
	if (e) {
		o->last = r;
		o->nrefusals++;
		return e;
	}
	memset(&msg->o, 0, sizeof msg->o);
	msg->o.nbytes = (uint32_t)outlen;
	return _RESMGR_PTR(ctp, &msg->o, sizeof msg->o + (size_t)outlen);
}

static int poll_pulse(message_context_t *ctp, int code, unsigned flags, void *handle)
{
	(void)ctp; (void)code; (void)flags; (void)handle;
	long long now = now_ms();
	if (!g_arm.ready) {
		if (now - g_last_init_try >= 1000) {
			g_last_init_try = now;
			if (arm_init(&g_arm, &g_bus, &g_cfg, log_line) == 0)
				log_line("bus ready");
		}
		return 0;
	}
	arm_poll(&g_arm, now);
	return 0;
}

int main(int argc, char **argv)
{
	const char *cfgpath = NULL;
	int simulated = 0, poll_ms = 0, opt;
	const char *drop = NULL;
	unsigned drop_uid = 0, drop_gid = 0;
	while ((opt = getopt(argc, argv, "d:b:c:p:U:Sv")) != -1) {
		switch (opt) {
		case 'd': g_dev = optarg; break;
		case 'b': g_baud = atoi(optarg); break;
		case 'c': cfgpath = optarg; break;
		case 'p': poll_ms = atoi(optarg); break;
		case 'S': simulated = 1; break;
		case 'v': g_verbose = 1; break;
		case 'U': drop = optarg; break;
		default:
			fprintf(stderr, "usage: sts3215 [-d dev] [-b baud] [-c cfg] [-p poll_ms] [-U uid:gid] [-S] [-v]\n");
			return 1;
		}
	}
	if (drop && priv_parse(drop, &drop_uid, &drop_gid) != 0) {
		fprintf(stderr, "sts3215: -U wants uid:gid, both non-zero decimal (got '%s')\n", drop);
		return 1;
	}
	arm_default_cfg(&g_cfg);
	if (cfgpath && arm_load_cfg(&g_cfg, cfgpath) != 0) {
		fprintf(stderr, "sts3215: cannot read config %s: %s\n", cfgpath, strerror(errno));
		return 1;
	}
	if (poll_ms > 0)
		g_cfg.poll_ms = poll_ms;
	g_cfg.simulated = simulated;

	if (bus_open_serial(&g_bus, g_dev, g_baud) != 0) {
		fprintf(stderr, "sts3215: cannot open %s: %s\n", g_dev, strerror(errno));
		return 1;
	}
	if (arm_init(&g_arm, &g_bus, &g_cfg, log_line) == 0)
		log_line("bus ready");
	else
		log_line("bus not ready; retrying every second");
	g_last_init_try = now_ms();

	dispatch_t *dpp = dispatch_create_channel(-1, DISPATCH_FLAG_NOLOCK);
	if (!dpp) {
		perror("dispatch_create");
		return 1;
	}
	static resmgr_connect_funcs_t cfuncs;
	static resmgr_io_funcs_t iofuncs;
	iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &cfuncs, _RESMGR_IO_NFUNCS, &iofuncs);
	cfuncs.open = io_open;
	iofuncs.read = io_read;
	iofuncs.write = io_write;
	iofuncs.devctl = io_devctl;
	iofuncs.close_ocb = io_close_ocb;

	iofunc_attr_init(&g_attr_arm, S_IFCHR | 0666, NULL, NULL);
	iofunc_attr_init(&g_attr_diag, S_IFCHR | 0444, NULL, NULL);
	g_attr_arm.mount = &g_mount;
	g_attr_diag.mount = &g_mount;

	resmgr_attr_t rattr;
	memset(&rattr, 0, sizeof rattr);
	rattr.nparts_max = 1;
	rattr.msg_max_size = 2048;
	if (resmgr_attach(dpp, &rattr, STS_PATH_ARM, _FTYPE_ANY, 0, &cfuncs, &iofuncs, &g_attr_arm) == -1 ||
	    resmgr_attach(dpp, &rattr, STS_PATH_DIAG, _FTYPE_ANY, 0, &cfuncs, &iofuncs, &g_attr_diag) == -1) {
		perror("resmgr_attach");
		return 1;
	}

	/* Periodic poll pulse delivered to our own channel. */
	int code = pulse_attach(dpp, MSG_FLAG_ALLOC_PULSE, 0, poll_pulse, NULL);
	int coid = message_connect(dpp, MSG_FLAG_SIDE_CHANNEL);
	struct sigevent ev;
	SIGEV_PULSE_INIT(&ev, coid, SIGEV_PULSE_PRIO_INHERIT, code, 0);
	timer_t tid;
	if (code == -1 || coid == -1 || timer_create(CLOCK_MONOTONIC, &ev, &tid) == -1) {
		perror("poll timer");
		return 1;
	}
	struct itimerspec its;
	its.it_value.tv_sec = 0;
	its.it_value.tv_nsec = (long)g_cfg.poll_ms * 1000000L;
	its.it_interval = its.it_value;
	timer_settime(tid, 0, &its, NULL);

	log_line("attached /dev/sts3215/arm and /dev/sts3215/diag");
	if (drop) {
		/* Everything that needs root is done: the bus fd is open, the paths are attached, the timer exists.
		 * Drop root for good, so a bug in the driver cannot be used for anything else, and an ordinary
		 * process cannot signal it (only its own uid or a privileged process can). */
		char err[128];
		if (priv_drop(drop_uid, drop_gid, err, sizeof err) != 0) {
			fprintf(stderr, "sts3215: cannot drop to %s: %s\n", drop, err);
			return 1;
		}
		char m[64];
		snprintf(m, sizeof m, "running as uid %u gid %u", drop_uid, drop_gid);
		log_line(m);
	}
	dispatch_context_t *ctp = dispatch_context_alloc(dpp);
	for (;;) {
		if (!(ctp = dispatch_block(ctp))) {
			perror("dispatch_block");
			return 1;
		}
		dispatch_handler(ctp);
	}
}
