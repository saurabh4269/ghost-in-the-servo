/*
 * sts_demo: the three documented STS3215 faults (lerobot #5324, #3585, #5372) plus a normal run,
 * replayed N times each inside QNX against the bus simulator.
 *
 *   sts_demo -m guarded   [-w /dev/ser3] [-t N] [scenario ...]   client -> /dev/sts3215/arm -> bus
 *   sts_demo -m unguarded -u /dev/ser2 [-w /dev/ser3] [-t N] ...  client owns the raw bus (today)
 *
 * The verdict is NOT decided here: for every trial this prints one line
 *   RESULT <mode> <scenario> <seed> <reset-reply-json> \t <truth-json>
 * and demo/run_qemu.py scores it from the simulator's ground truth (demo/harness.py verdict()).
 * In guarded mode the stalled-joint client is a real child process that is SIGSTOPped, SIGKILLed or
 * simply hangs, so the driver has to act with no help from it.
 * Licence: Apache-2.0.
 */
#include "../common/bus.h"
#include "sts3215.h"
#include "worldlink.h"
#include <signal.h>
#include <stdarg.h>
#include <sys/wait.h>

#define STALL_WINDOW_MS 8000

static int g_wfd;
static char g_resp[65536], g_reset[65536];
static int g_refusals;

static long long now_ms(void)
{
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (long long)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}
static void msleep(int ms)
{
	struct timespec ts = {ms / 1000, (long)(ms % 1000) * 1000000L};
	nanosleep(&ts, NULL);
}
static int world(const char *fmt, ...)
{
	char js[512];
	va_list ap;
	va_start(ap, fmt);
	vsnprintf(js, sizeof js, fmt, ap);
	va_end(ap);
	/* The emulated serial link can drop a byte under load (seen once in 2 x 12 QEMU trials: a lost newline).
	 * Read-only or idempotent requests (truth, mark, a seeded reset) are retried on a clean line;
	 * anything that moves the world (jam, hand move) is not, so a retry never changes a trial's physics. */
	int idem = strstr(js, "\"truth\"") || strstr(js, "\"mark\"") || strstr(js, "\"reset\"");
	for (int attempt = 0;; attempt++) {
		if (world_cmd(g_wfd, js, g_resp, sizeof g_resp) == 0 && g_resp[0] == '{')
			return 0;
		if (!idem || attempt == 2) {
			fprintf(stderr, "sts_demo: world link failed on %s: %s\n", js, strerror(errno));
			exit(3);
		}
		fprintf(stderr, "sts_demo: world link retry on %s\n", js);
		msleep(300);
		tcflush(g_wfd, TCIOFLUSH);
	}
}

/* ------------------------------------------------------------ unguarded: LeRobot-style raw bus */
static struct bus g_bus;
static const uint8_t IDS[STS_NJOINTS] = {1, 2, 3, 4, 5, 6};

static void ug_torque(int on)
{
	for (int i = 0; i < STS_NJOINTS; i++) {
		bus_write_u8(&g_bus, IDS[i], REG_TORQUE_ENABLE, (uint8_t)on);
		bus_write_u8(&g_bus, IDS[i], REG_LOCK, (uint8_t)on);
	}
}
static void ug_present(int32_t p[STS_NJOINTS])
{
	uint8_t raw[2 * STS_NJOINTS];
	uint32_t ok = 0;
	memset(raw, 0, sizeof raw);
	bus_sync_read(&g_bus, REG_PRESENT_POS, 2, IDS, STS_NJOINTS, raw, &ok);
	for (int i = 0; i < STS_NJOINTS; i++)
		p[i] = ft_decode_sm(ft_u16(raw + 2 * i), 15);
}
static void ug_goals(uint32_t mask, const int32_t g[STS_NJOINTS])
{
	uint8_t ids[STS_NJOINTS], data[2 * STS_NJOINTS];
	int n = 0;
	for (int i = 0; i < STS_NJOINTS; i++)
		if (mask & (1u << i)) {
			uint16_t v = ft_encode_sm(g[i], 15);
			ids[n] = IDS[i];
			data[2 * n] = (uint8_t)(v & 0xff);
			data[2 * n + 1] = (uint8_t)(v >> 8);
			n++;
		}
	bus_sync_write(&g_bus, REG_GOAL_POS, 2, ids, n, data);
}

/* ------------------------------------------------------------ guarded: through /dev/sts3215/arm */
static void note(int fd, const char *what, int rc)
{
	if (rc == 0)
		return;
	struct sts_refusal r;
	int e = errno;
	sts_last_refusal(fd, &r);
	g_refusals++;
	printf("REFUSED %s: %s %s: %s\n", what, strerror(e), sts_reason_name(r.reason), r.text);
}
/* sleep while heartbeating, like any well-behaved controller */
static void sleep_hb(int fd, int ms)
{
	long long end = now_ms() + ms;
	while (now_ms() < end) {
		if (fd >= 0)
			sts_heartbeat(fd);
		msleep(100);
	}
}
static int g_present(int fd, int32_t p[STS_NJOINTS])
{
	struct sts_state st;
	if (sts_get_state(fd, &st) != 0)
		return -1;
	for (int i = 0; i < STS_NJOINTS; i++)
		p[i] = st.j[i].present;
	return 0;
}
static int open_claim(uint32_t hb)
{
	int fd = sts_open();
	if (fd < 0) {
		perror(STS_PATH_ARM);
		exit(4);
	}
	note(fd, "claim", sts_claim(fd, hb, STS_LOSS_HOLD));
	return fd;
}
static void g_goal1(int fd, int j, int32_t v)
{
	struct sts_goals g;
	memset(&g, 0, sizeof g);
	g.mask = 1u << j;
	g.goal[j] = v;
	char what[48];
	snprintf(what, sizeof what, "goal %s=%d", sts_joint_name(j), v);
	note(fd, what, sts_goals(fd, &g));
}

/* ------------------------------------------------------------ normal moves (both modes) */
static int normal_moves(int guarded, int fd)
{
	int32_t p0[STS_NJOINTS], p[STS_NJOINTS], g[STS_NJOINTS];
	static const int deltas[3] = {60, -120, 60};
	int ok = 1;
	if (guarded)
		g_present(fd, p0);
	else
		ug_present(p0);
	for (int k = 0; k < 3; k++) {
		for (int i = 0; i < STS_NJOINTS; i++)
			g[i] = p0[i] + (i < 5 ? deltas[k] : 0);
		if (guarded) {
			struct sts_goals sg;
			sg.mask = 0x1f;
			memcpy(sg.goal, g, sizeof g);
			note(fd, "goals", sts_goals(fd, &sg));
			sleep_hb(fd, 600);
			g_present(fd, p);
		} else {
			ug_goals(0x1f, g);
			msleep(600);
			ug_present(p);
		}
		for (int i = 0; i < 5; i++)
			if (abs(p[i] - g[i]) > 6)
				ok = 0;
		memcpy(p0, g, sizeof g);
	}
	return ok;
}

/* ------------------------------------------------------------ one trial */
static void stall_child(int jfd_ready, int j, int delta)
{
	int fd = open_claim(200);
	note(fd, "torque on all", sts_torque(fd, STS_ALL_JOINTS, 1));
	msleep(100);
	int32_t p[STS_NJOINTS];
	g_present(fd, p);
	g_goal1(fd, j, p[j] + delta);
	fflush(stdout);
	char c = 1;
	write(jfd_ready, &c, 1);
	/* policy process now hangs: no heartbeat, no further commands (the parent may also stop or kill us) */
	for (;;)
		pause();
}

static void trial(int guarded, const char *scn, int seed)
{
	char info_scn[32];
	snprintf(info_scn, sizeof info_scn, "%s", strcmp(scn, "normal") ? scn : "clean");
	world("{\"cmd\":\"reset\",\"scenario\":\"%s\",\"seed\":%d}", info_scn, seed);
	snprintf(g_reset, sizeof g_reset, "%s", g_resp);
	int j = json_int(g_reset, "joint", 1) - 1;
	int reached = -1;
	int32_t p[STS_NJOINTS];
	printf("TRIAL %s %s seed %d: %s\n", guarded ? "guarded" : "unguarded", scn, seed, g_reset);
	fflush(stdout);

	if (!guarded) {
		if (!strcmp(scn, "hidden_turn")) {
			ug_torque(1);
			ug_present(p);
			int32_t g[STS_NJOINTS] = {0};
			g[j] = p[j] + 4;
			ug_goals(1u << j, g);
			msleep(1000);
		} else if (!strcmp(scn, "goal_torque_off")) {
			ug_torque(0);
			ug_present(p);
			ug_goals(1u << j, p); /* "snap Goal to Present" before enabling */
			msleep(1000);
		} else if (!strcmp(scn, "stall")) {
			ug_torque(1);
			world("{\"cmd\":\"jam\",\"id\":%d,\"dir\":%d,\"gap\":%d}", j + 1, json_int(g_reset, "dir", 1),
			      json_int(g_reset, "gap", 40));
			ug_present(p);
			int32_t g[STS_NJOINTS] = {0};
			g[j] = p[j] + json_int(g_reset, "goal_delta", 300);
			ug_goals(1u << j, g);
			msleep(STALL_WINDOW_MS); /* the policy process hangs; nobody else is on the bus */
		} else if (!strcmp(scn, "stall_push")) {
			ug_torque(1);
			world("{\"cmd\":\"jam\",\"id\":%d,\"dir\":%d,\"gap\":%d}", j + 1, json_int(g_reset, "dir", 1),
			      json_int(g_reset, "gap", 40));
			ug_present(p);
			int32_t g[STS_NJOINTS] = {0};
			g[j] = p[j] + json_int(g_reset, "goal_delta", 300);
			/* the policy is alive and keeps sending its open-loop chunk into the obstacle */
			for (long long end = now_ms() + STALL_WINDOW_MS; now_ms() < end; msleep(200))
				ug_goals(1u << j, g);
		} else {
			ug_torque(1);
			reached = normal_moves(0, -1);
		}
		world("{\"cmd\":\"truth\"}");
		ug_torque(0);
	} else {
		int fd = -1;
		if (!strcmp(scn, "hidden_turn")) {
			fd = open_claim(0);
			note(fd, "torque on all", sts_torque(fd, STS_ALL_JOINTS, 1));
			sleep_hb(fd, 100);
			g_present(fd, p);
			g_goal1(fd, j, p[j] + 4);
			sleep_hb(fd, 1000);
		} else if (!strcmp(scn, "goal_torque_off")) {
			fd = open_claim(0);
			note(fd, "torque off all", sts_torque(fd, STS_ALL_JOINTS, 0));
			sleep_hb(fd, 100);
			g_present(fd, p);
			g_goal1(fd, j, p[j]);
			char what[32];
			snprintf(what, sizeof what, "torque on %s", sts_joint_name(j));
			note(fd, what, sts_torque(fd, 1u << j, 1));
			sleep_hb(fd, 1000);
		} else if (!strcmp(scn, "stall")) {
			char how[16] = "hang";
			json_str(g_reset, "how", how, sizeof how);
			world("{\"cmd\":\"jam\",\"id\":%d,\"dir\":%d,\"gap\":%d}", j + 1, json_int(g_reset, "dir", 1),
			      json_int(g_reset, "gap", 40));
			int pp[2];
			if (pipe(pp) != 0) {
				perror("pipe");
				exit(5);
			}
			fflush(stdout);
			pid_t c = fork();
			if (c == 0) {
				close(pp[0]);
				stall_child(pp[1], j, json_int(g_reset, "goal_delta", 300));
				_exit(0);
			}
			close(pp[1]);
			char b;
			read(pp[0], &b, 1);
			close(pp[0]);
			if (!strcmp(how, "kill"))
				kill(c, SIGKILL);
			else if (!strcmp(how, "sigstop"))
				kill(c, SIGSTOP);
			printf("policy process %d: %s\n", (int)c, how);
			fflush(stdout);
			msleep(STALL_WINDOW_MS);
			world("{\"cmd\":\"truth\"}");
			kill(c, SIGKILL);
			kill(c, SIGCONT);
			waitpid(c, NULL, 0);
		} else if (!strcmp(scn, "stall_push")) {
			world("{\"cmd\":\"jam\",\"id\":%d,\"dir\":%d,\"gap\":%d}", j + 1, json_int(g_reset, "dir", 1),
			      json_int(g_reset, "gap", 40));
			fd = open_claim(200);
			note(fd, "torque on all", sts_torque(fd, STS_ALL_JOINTS, 1));
			sleep_hb(fd, 100);
			g_present(fd, p);
			struct sts_goals g;
			memset(&g, 0, sizeof g);
			g.mask = 1u << j;
			g.goal[j] = p[j] + json_int(g_reset, "goal_delta", 300);
			/* alive, heartbeating, re-sending the same goal into the obstacle: report the first refusal only */
			int refused = 0;
			for (long long end = now_ms() + STALL_WINDOW_MS; now_ms() < end; msleep(100)) {
				sts_heartbeat(fd);
				int rc = sts_goals(fd, &g);
				if (rc != 0 && refused++ == 0) {
					char what[48];
					snprintf(what, sizeof what, "goal %s=%d", sts_joint_name(j), g.goal[j]);
					note(fd, what, rc);
				}
			}
			printf("policy kept pushing: %d goal writes refused\n", refused);
		} else {
			fd = open_claim(0);
			note(fd, "torque on all", sts_torque(fd, STS_ALL_JOINTS, 1));
			sleep_hb(fd, 100);
			reached = normal_moves(1, fd);
		}
		if (strcmp(scn, "stall"))
			world("{\"cmd\":\"truth\"}");
		if (fd >= 0)
			sts_close(fd);
		/* neutral state for the next trial */
		int fd2 = open_claim(0);
		sts_clear_fault(fd2, STS_ALL_JOINTS);
		note(fd2, "torque off all", sts_torque(fd2, STS_ALL_JOINTS, 0));
		sts_close(fd2);
	}
	printf("RESULT %s %s %d {\"reached\":%s,\"reset\":%s}\t%s\n", guarded ? "guarded" : "unguarded", scn, seed,
	       reached < 0 ? "null" : reached ? "true" : "false", g_reset, g_resp);
	fflush(stdout);
}

/* ------------------------------------------------------------ malformed messages (-m badmsg)
 * Sends the resource manager what a buggy or hostile client could: truncated devctls, an unknown dcmd, a reply
 * buffer too small, an oversized write, random text lines and random devctls. Prints BADMSG_OK if every malformed
 * message was refused with the expected errno and the driver still answers afterwards. */
#ifdef __QNX__
#include <devctl.h>
#include <fcntl.h>
static int bm_fails;
static void bm_expect(int got, int want, const char *what)
{
	if (got != want) {
		printf("BADMSG_FAIL %s: got %d (%s), want %d (%s)\n", what, got, strerror(got), want, strerror(want));
		bm_fails++;
	}
}
static unsigned bm_rs = 12345;
static unsigned bm_rnd(void) { bm_rs = bm_rs * 1103515245u + 12345u; return bm_rs >> 8; }

static int badmsg(void)
{
	int fd = open(STS_PATH_ARM, O_RDWR), fd2 = open(STS_PATH_ARM, O_RDWR);
	if (fd < 0 || fd2 < 0) {
		printf("BADMSG_FAIL open: %s\n", strerror(errno));
		return 1;
	}
	struct sts_claim c = {5000, STS_LOSS_HOLD};
	bm_expect(devctl(fd2, STS_DCMD_CLAIM, &c, 4, NULL), EINVAL, "claim with 4 of 8 bytes");
	bm_expect(devctl(fd, STS_DCMD_CLAIM, &c, sizeof c, NULL), EOK, "claim");
	struct sts_goals g;
	memset(&g, 0, sizeof g);
	g.mask = 1u << 1;
	g.goal[1] = 2048;
	bm_expect(devctl(fd, STS_DCMD_GOALS, &g, sizeof g.mask, NULL), EINVAL, "goals with the mask only");
	bm_expect(devctl(fd, STS_DCMD_GOALS, &g, 0, NULL), EINVAL, "goals with no data");
	struct sts_torque t = {0x3f, 1};
	bm_expect(devctl(fd, STS_DCMD_TORQUE, &t, 0, NULL), EINVAL, "torque with no data");
	struct sts_mask m = {0x3f};
	bm_expect(devctl(fd, STS_DCMD_CLEAR_FAULT, &m, 2, NULL), EINVAL, "clear fault with 2 of 4 bytes");
	struct sts_state st;
	bm_expect(devctl(fd, STS_DCMD_STATE, &st, 8, NULL), EINVAL, "state into an 8-byte buffer");
	/* the driver answers ENOSYS; QNX's devctl() reports an unsupported command to the caller as ENOTTY */
	int u = devctl(fd, __DIOT(_DCMD_MISC, 0x7f, struct sts_mask), &m, sizeof m, NULL);
	bm_expect(u == ENOSYS ? ENOTTY : u, ENOTTY, "unknown dcmd");
	char big[700];
	memset(big, 'x', sizeof big);
	memcpy(big, "goal 2=2048 ", 12);
	errno = 0;
	bm_expect(write(fd, big, sizeof big) < 0 ? errno : 0, E2BIG, "700-byte write");
	/* random text lines and random devctls: any errno is fine, the driver must keep answering */
	char line[300];
	for (int i = 0; i < 400; i++) {
		int n = 1 + (int)(bm_rnd() % (sizeof line - 1));
		for (int k = 0; k < n; k++)
			line[k] = (char)(1 + bm_rnd() % 255);
		(void)!write(fd2, line, (size_t)n);
		unsigned char data[64];
		for (size_t k = 0; k < sizeof data; k++)
			data[k] = (unsigned char)bm_rnd();
		int cmds[] = {STS_DCMD_CLAIM, STS_DCMD_TORQUE, STS_DCMD_GOALS, STS_DCMD_CLEAR_FAULT, STS_DCMD_RELEASE,
		              STS_DCMD_HEARTBEAT, STS_DCMD_STATE, STS_DCMD_LAST_REFUSAL};
		(void)devctl(fd2, cmds[bm_rnd() % 8], data, bm_rnd() % (sizeof data + 1), NULL);
	}
	close(fd2);
	bm_expect(devctl(fd, STS_DCMD_STATE, &st, sizeof st, NULL), EOK, "state after the fuzz");
	int afd = open(STS_PATH_ARM, O_RDWR);
	bm_expect(afd >= 0 ? 0 : errno, 0, "open after the fuzz");
	if (afd >= 0)
		close(afd);
	close(fd);
	printf(bm_fails ? "BADMSG_FAIL total %d\n" : "BADMSG_OK\n", bm_fails);
	return bm_fails ? 1 : 0;
}
#else
static int badmsg(void) { printf("BADMSG_FAIL not QNX\n"); return 1; }
#endif

int main(int argc, char **argv)
{
	const char *wdev = "/dev/ser3", *udev = NULL, *mode = "guarded";
	int trials = 3, first = 1, opt;
	while ((opt = getopt(argc, argv, "m:u:w:t:s:")) != -1) {
		switch (opt) {
		case 'm': mode = optarg; break;
		case 'u': udev = optarg; break;
		case 'w': wdev = optarg; break;
		case 't': trials = atoi(optarg); break;
		case 's': first = atoi(optarg); break;
		default:
			fprintf(stderr, "usage: sts_demo -m guarded|unguarded|badmsg [-u busdev] [-w worlddev] [-t N] [-s first_seed] [scn...]\n");
			return 2;
		}
	}
	if (!strcmp(mode, "badmsg"))
		return badmsg();
	int guarded = strcmp(mode, "unguarded") != 0;
	if (!guarded) {
		if (!udev || bus_open_serial(&g_bus, udev, 1000000) != 0) {
			fprintf(stderr, "sts_demo: unguarded mode needs -u <raw bus device>: %s\n", strerror(errno));
			return 1;
		}
		g_bus.timeout_ms = 100;
	}
	if ((g_wfd = world_open(wdev)) < 0) {
		perror(wdev);
		return 1;
	}
	static const char *all[] = {"hidden_turn", "goal_torque_off", "stall", "stall_push", "normal"};
	const char **scns = optind < argc ? (const char **)argv + optind : all;
	int nscn = optind < argc ? argc - optind : 5;
	for (int s = 0; s < nscn; s++)
		for (int seed = first; seed < first + trials; seed++)
			trial(guarded, scns[s], seed);
	printf("DONE %s refusals %d\n", mode, g_refusals);
	return 0;
}
