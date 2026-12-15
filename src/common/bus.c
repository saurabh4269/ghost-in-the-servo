/* Feetech bus transport. See bus.h. */
#include "bus.h"
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <string.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>
#ifndef __QNX__
#include <arpa/inet.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/socket.h>
#endif

static long long now_ms(void)
{
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (long long)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static void bus_init(struct bus *b, int fd)
{
	memset(b, 0, sizeof *b);
	b->fd = fd;
	b->timeout_ms = 50;
}

int bus_open_serial(struct bus *b, const char *path, int baud)
{
	int fd = open(path, O_RDWR | O_NOCTTY);
	if (fd < 0)
		return -1;
	struct termios t;
	if (tcgetattr(fd, &t) == 0) {
		cfmakeraw(&t);
		t.c_cflag |= CLOCAL | CREAD;
		t.c_cflag &= ~(CSTOPB | PARENB);
#ifdef CRTSCTS
		t.c_cflag &= ~CRTSCTS;
#endif
#ifdef IHFLOW
		t.c_cflag &= ~(IHFLOW | OHFLOW);
#endif
		t.c_cc[VMIN] = 0;
		t.c_cc[VTIME] = 0;
		cfsetispeed(&t, (speed_t)baud);
		cfsetospeed(&t, (speed_t)baud);
		if (tcsetattr(fd, TCSANOW, &t) != 0) {
			/* keep going: some drivers refuse unusual speeds; caller logs the real speed */
		}
	}
	bus_init(b, fd);
	return 0;
}

#ifndef __QNX__
int bus_open_tcp(struct bus *b, const char *host, int port)
{
	int fd = socket(AF_INET, SOCK_STREAM, 0);
	if (fd < 0)
		return -1;
	struct sockaddr_in a;
	memset(&a, 0, sizeof a);
	a.sin_family = AF_INET;
	a.sin_port = htons((uint16_t)port);
	inet_pton(AF_INET, host, &a.sin_addr);
	if (connect(fd, (struct sockaddr *)&a, sizeof a) != 0) {
		close(fd);
		return -1;
	}
	int one = 1;
	setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
	bus_init(b, fd);
	return 0;
}
#else
int bus_open_tcp(struct bus *b, const char *host, int port)
{
	(void)b; (void)host; (void)port;
	errno = ENOTSUP;
	return -1;
}
#endif

void bus_close(struct bus *b)
{
	if (b->fd >= 0)
		close(b->fd);
	b->fd = -1;
}

static void drain(struct bus *b)
{
	uint8_t junk[256];
	struct pollfd p = {b->fd, POLLIN, 0};
	while (poll(&p, 1, 0) > 0 && (p.revents & POLLIN)) {
		if (read(b->fd, junk, sizeof junk) <= 0)
			break;
	}
	b->rxlen = 0;
}

static int send_pkt(struct bus *b, const uint8_t *pkt, int n)
{
	drain(b);
	int off = 0;
	while (off < n) {
		ssize_t w = write(b->fd, pkt + off, (size_t)(n - off));
		if (w < 0) {
			if (errno == EINTR)
				continue;
			return -1;
		}
		off += (int)w;
	}
	b->tx_pkts++;
	if (b->discard_echo) {
		/* read back exactly n echoed bytes */
		uint8_t tmp[FT_MAX_PKT + 8];
		int got = 0;
		long long dl = now_ms() + b->timeout_ms;
		while (got < n) {
			int left = (int)(dl - now_ms());
			if (left <= 0)
				return -1;
			struct pollfd p = {b->fd, POLLIN, 0};
			if (poll(&p, 1, left) <= 0)
				return -1;
			ssize_t r = read(b->fd, tmp + got, (size_t)(n - got));
			if (r <= 0)
				return -1;
			got += (int)r;
		}
	}
	return 0;
}

/* Receive one status packet, waiting up to timeout_ms. */
static int recv_status(struct bus *b, struct ft_status *st)
{
	long long dl = now_ms() + b->timeout_ms;
	for (;;) {
		while (b->rxlen > 0) {
			size_t bad = 0;
			int r = ft_parse_status(b->rxbuf, b->rxlen, st, &bad);
			if (r > 0) {
				memmove(b->rxbuf, b->rxbuf + r, b->rxlen - (size_t)r);
				b->rxlen -= (size_t)r;
				b->rx_pkts++;
				if (st->error)
					b->servo_errors++;
				return 0;
			}
			if (r == 0)
				break;
			size_t drop = (r == -2) ? bad : 1;
			if (r == -2)
				b->bad_checksums++;
			memmove(b->rxbuf, b->rxbuf + drop, b->rxlen - drop);
			b->rxlen -= drop;
		}
		int left = (int)(dl - now_ms());
		if (left <= 0) {
			b->timeouts++;
			return -1;
		}
		struct pollfd p = {b->fd, POLLIN, 0};
		int pr = poll(&p, 1, left);
		if (pr < 0 && errno == EINTR)
			continue;
		if (pr <= 0) {
			b->timeouts++;
			return -1;
		}
		ssize_t r = read(b->fd, b->rxbuf + b->rxlen, sizeof b->rxbuf - b->rxlen);
		if (r <= 0) {
			if (r < 0 && errno == EINTR)
				continue;
			return -1;
		}
		b->rxlen += (size_t)r;
		if (b->rxlen == sizeof b->rxbuf)
			b->rxlen = 0; /* runaway garbage */
	}
}

static int txrx(struct bus *b, const uint8_t *pkt, int n, uint8_t id, struct ft_status *st)
{
	for (int attempt = 0; attempt < 2; attempt++) {
		if (send_pkt(b, pkt, n) != 0)
			continue;
		if (recv_status(b, st) == 0 && st->id == id)
			return 0;
	}
	return -1;
}

int bus_ping(struct bus *b, uint8_t id, uint8_t *err)
{
	uint8_t pkt[8];
	struct ft_status st;
	int n = ft_build(pkt, sizeof pkt, id, FT_PING, NULL, 0);
	if (txrx(b, pkt, n, id, &st) != 0)
		return -1;
	if (err)
		*err = st.error;
	return 0;
}

int bus_read(struct bus *b, uint8_t id, uint8_t addr, uint8_t len, uint8_t *out, uint8_t *err)
{
	uint8_t pkt[8];
	struct ft_status st;
	int n = ft_build_read(pkt, sizeof pkt, id, addr, len);
	if (txrx(b, pkt, n, id, &st) != 0 || st.nparams != len)
		return -1;
	memcpy(out, st.params, len);
	if (err)
		*err = st.error;
	return 0;
}

int bus_write(struct bus *b, uint8_t id, uint8_t addr, const uint8_t *data, uint8_t len, uint8_t *err)
{
	uint8_t pkt[FT_MAX_PKT];
	struct ft_status st;
	int n = ft_build_write(pkt, sizeof pkt, id, addr, data, len);
	if (n < 0)
		return -1;
	if (id == FT_BROADCAST)
		return send_pkt(b, pkt, n);
	if (txrx(b, pkt, n, id, &st) != 0)
		return -1;
	if (err)
		*err = st.error;
	return 0;
}

int bus_write_u8(struct bus *b, uint8_t id, uint8_t addr, uint8_t v) { return bus_write(b, id, addr, &v, 1, NULL); }

int bus_write_u16(struct bus *b, uint8_t id, uint8_t addr, uint16_t v)
{
	uint8_t d[2];
	ft_put_u16(d, v);
	return bus_write(b, id, addr, d, 2, NULL);
}

int bus_read_u8(struct bus *b, uint8_t id, uint8_t addr, uint8_t *v) { return bus_read(b, id, addr, 1, v, NULL); }

int bus_read_u16(struct bus *b, uint8_t id, uint8_t addr, uint16_t *v)
{
	uint8_t d[2];
	if (bus_read(b, id, addr, 2, d, NULL) != 0)
		return -1;
	*v = ft_u16(d);
	return 0;
}

int bus_reset(struct bus *b, uint8_t id)
{
	uint8_t pkt[8];
	struct ft_status st;
	int n = ft_build(pkt, sizeof pkt, id, FT_RESET, NULL, 0);
	return txrx(b, pkt, n, id, &st);
}

int bus_sync_read(struct bus *b, uint8_t addr, uint8_t len, const uint8_t *ids, int nids, uint8_t *out,
                  uint32_t *ok_mask)
{
	uint8_t pkt[FT_MAX_PKT];
	int n = ft_build_sync_read(pkt, sizeof pkt, addr, len, ids, (size_t)nids);
	*ok_mask = 0;
	if (n < 0 || send_pkt(b, pkt, n) != 0)
		return 0;
	int got = 0;
	for (int k = 0; k < nids; k++) {
		struct ft_status st;
		if (recv_status(b, &st) != 0)
			break; /* a missing servo ends the burst; later ones would have answered already */
		for (int i = 0; i < nids; i++) {
			if (ids[i] == st.id && st.nparams == len && !(*ok_mask & (1u << i))) {
				memcpy(out + i * len, st.params, len);
				*ok_mask |= 1u << i;
				got++;
				break;
			}
		}
	}
	return got;
}

int bus_sync_write(struct bus *b, uint8_t addr, uint8_t len, const uint8_t *ids, int nids, const uint8_t *data)
{
	uint8_t pkt[FT_MAX_PKT];
	int n = ft_build_sync_write(pkt, sizeof pkt, addr, len, ids, (size_t)nids, data);
	if (n < 0)
		return -1;
	return send_pkt(b, pkt, n);
}
