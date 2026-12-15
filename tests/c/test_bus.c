/* Bus transport edge cases (src/common/bus.c) against a scripted fake servo on a socketpair:
 * bad checksum, no answer (timeout), answer from the wrong id, garbage before a packet, adapter echo,
 * and a sync read with one servo missing in the middle. */
#include "../../src/common/bus.h"
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

static int fails;
#define CHECK(c) do { if (!(c)) { printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); fails++; } } while (0)

enum mode { GOOD, BAD_CHECKSUM, SILENT, WRONG_ID, GARBAGE_FIRST, ECHO, BAD_THEN_GOOD, SYNC_MISSING_2 };

struct fake {
	int fd;
	enum mode mode;
	int requests; /* instruction packets seen */
};

/* Read one instruction packet (FF FF id len ...) from the socket. Returns length or -1 on EOF. */
static int read_pkt(int fd, uint8_t *pkt)
{
	int n = 0;
	while (n < 4) {
		ssize_t r = read(fd, pkt + n, 1);
		if (r <= 0)
			return -1;
		n++;
		if (n == 2 && !(pkt[0] == 0xff && pkt[1] == 0xff)) {
			pkt[0] = pkt[1];
			n = 1;
		}
	}
	int total = pkt[3] + 4;
	while (n < total) {
		ssize_t r = read(fd, pkt + n, (size_t)(total - n));
		if (r <= 0)
			return -1;
		n += (int)r;
	}
	return n;
}

static void reply(int fd, uint8_t id, const uint8_t *params, size_t np, int corrupt)
{
	uint8_t out[FT_MAX_PKT];
	int n = ft_build(out, sizeof out, id, 0 /* error byte */, params, np);
	if (corrupt)
		out[n - 1] ^= 0x5a;
	if (write(fd, out, (size_t)n) != n)
		perror("fake write");
}

static void *servo(void *arg)
{
	struct fake *f = arg;
	uint8_t pkt[FT_MAX_PKT];
	const uint8_t data[2] = {0x34, 0x12};
	int n;
	while ((n = read_pkt(f->fd, pkt)) > 0) {
		f->requests++;
		uint8_t id = pkt[2], instr = pkt[4];
		if (f->mode == ECHO && write(f->fd, pkt, (size_t)n) != n)
			perror("echo");
		if (instr == FT_SYNC_READ) {
			uint8_t len = pkt[6];
			int nids = pkt[3] - 4;
			uint8_t buf[8] = {0};
			for (int i = 0; i < nids; i++) {
				uint8_t sid = pkt[7 + i];
				if (f->mode == SYNC_MISSING_2 && sid == 2)
					continue; /* cable pulled */
				buf[0] = sid;
				reply(f->fd, sid, buf, len, 0);
			}
			continue;
		}
		switch (f->mode) {
		case GOOD:
		case ECHO:
			reply(f->fd, id, data, instr == FT_READ ? 2 : 0, 0);
			break;
		case BAD_CHECKSUM:
			reply(f->fd, id, data, instr == FT_READ ? 2 : 0, 1);
			break;
		case SILENT:
			break;
		case WRONG_ID:
			reply(f->fd, (uint8_t)(id + 1), data, instr == FT_READ ? 2 : 0, 0);
			break;
		case GARBAGE_FIRST: {
			const uint8_t junk[] = {0x00, 0x13, 0xff, 0x7e};
			if (write(f->fd, junk, sizeof junk) != (ssize_t)sizeof junk)
				perror("junk");
			reply(f->fd, id, data, instr == FT_READ ? 2 : 0, 0);
			break;
		}
		case BAD_THEN_GOOD:
			reply(f->fd, id, data, instr == FT_READ ? 2 : 0, f->requests == 1);
			break;
		default:
			break;
		}
	}
	return NULL;
}

struct rig {
	struct bus b;
	struct fake f;
	pthread_t th;
};

static void start(struct rig *r, enum mode m)
{
	int sv[2];
	if (socketpair(AF_UNIX, SOCK_STREAM, 0, sv) != 0) {
		perror("socketpair");
		fails++;
		return;
	}
	memset(&r->b, 0, sizeof r->b);
	r->b.fd = sv[0];
	r->b.timeout_ms = 30;
	r->b.discard_echo = (m == ECHO);
	r->f.fd = sv[1];
	r->f.mode = m;
	r->f.requests = 0;
	pthread_create(&r->th, NULL, servo, &r->f);
}

static void stop(struct rig *r)
{
	close(r->b.fd);
	pthread_join(r->th, NULL);
	close(r->f.fd);
}

int main(void)
{
	struct rig r;
	uint16_t v = 0;

	start(&r, GOOD);
	CHECK(bus_read_u16(&r.b, 3, REG_PRESENT_POS, &v) == 0 && v == 0x1234);
	CHECK(r.b.timeouts == 0 && r.b.bad_checksums == 0);
	stop(&r);

	/* a corrupted status packet is never accepted; the request is tried twice, then fails */
	start(&r, BAD_CHECKSUM);
	v = 0;
	CHECK(bus_read_u16(&r.b, 3, REG_PRESENT_POS, &v) == -1 && v == 0);
	CHECK(r.b.bad_checksums >= 1);
	CHECK(r.f.requests == 2);
	stop(&r);

	/* one corrupted reply, then a good one: the retry recovers */
	start(&r, BAD_THEN_GOOD);
	CHECK(bus_read_u16(&r.b, 3, REG_PRESENT_POS, &v) == 0 && v == 0x1234);
	CHECK(r.b.bad_checksums == 1 && r.f.requests == 2);
	stop(&r);

	/* no answer at all: bounded wait, counted as timeouts, error returned (not a hang) */
	start(&r, SILENT);
	CHECK(bus_read_u16(&r.b, 3, REG_PRESENT_POS, &v) == -1);
	CHECK(r.b.timeouts == 2 && r.f.requests == 2);
	CHECK(bus_write_u8(&r.b, 3, REG_TORQUE_ENABLE, 0) == -1);
	stop(&r);

	/* an answer from another servo is not taken as this servo's answer */
	start(&r, WRONG_ID);
	CHECK(bus_read_u16(&r.b, 3, REG_PRESENT_POS, &v) == -1);
	stop(&r);

	/* line noise before the packet is skipped */
	start(&r, GARBAGE_FIRST);
	v = 0;
	CHECK(bus_read_u16(&r.b, 3, REG_PRESENT_POS, &v) == 0 && v == 0x1234);
	stop(&r);

	/* adapters that echo TX bytes: the echo is discarded, not parsed as a reply */
	start(&r, ECHO);
	v = 0;
	CHECK(bus_read_u16(&r.b, 3, REG_PRESENT_POS, &v) == 0 && v == 0x1234);
	stop(&r);

	/* sync read with servo 2 of 1..4 missing: the others are still read and placed correctly */
	start(&r, SYNC_MISSING_2);
	const uint8_t ids[4] = {1, 2, 3, 4};
	uint8_t out[4 * 2];
	uint32_t ok = 0;
	memset(out, 0xee, sizeof out);
	int got = bus_sync_read(&r.b, REG_PRESENT_POS, 2, ids, 4, out, &ok);
	CHECK(got == 3);
	CHECK(ok == ((1u << 0) | (1u << 2) | (1u << 3)));
	CHECK(out[0] == 1 && out[4] == 3 && out[6] == 4);
	stop(&r);

	if (fails) {
		printf("bus: %d FAILED\n", fails);
		return 1;
	}
	printf("bus: all passed\n");
	return 0;
}
