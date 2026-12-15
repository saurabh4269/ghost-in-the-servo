/* Line-based JSON link to the simulator's "world" port (QEMU 3rd serial port -> sim TCP 5551).
 * Simulation-only: hand moves, jams, power cycles and ground truth. Never used on hardware. */
#ifndef WORLDLINK_H
#define WORLDLINK_H
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

static int world_open(const char *dev)
{
	int fd = open(dev, O_RDWR | O_NOCTTY);
	if (fd < 0)
		return -1;
	struct termios t;
	if (tcgetattr(fd, &t) == 0) {
		cfmakeraw(&t);
		t.c_cflag |= CLOCAL | CREAD;
		t.c_cc[VMIN] = 0;
		t.c_cc[VTIME] = 0;
		cfsetispeed(&t, 115200);
		cfsetospeed(&t, 115200);
		tcsetattr(fd, TCSANOW, &t);
	}
	tcflush(fd, TCIOFLUSH);
	return fd;
}

/* Send one JSON line, read one JSON line back into resp (NUL terminated). 0 ok, -1 error/timeout. */
static int world_cmd(int fd, const char *json, char *resp, size_t cap)
{
	size_t len = strlen(json);
	char *out = malloc(len + 2);
	if (!out)
		return -1;
	memcpy(out, json, len);
	out[len] = '\n';
	ssize_t w = write(fd, out, len + 1);
	free(out);
	if (w != (ssize_t)(len + 1))
		return -1;
	size_t n = 0;
	struct timespec t0, t1;
	clock_gettime(CLOCK_MONOTONIC, &t0);
	for (;;) {
		struct pollfd p = {fd, POLLIN, 0};
		if (poll(&p, 1, 200) > 0) {
			char chunk[1024];
			ssize_t r;
			while ((r = read(fd, chunk, sizeof chunk)) > 0) {
				for (ssize_t i = 0; i < r; i++) {
					if (chunk[i] == '\n') {
						resp[n] = 0;
						return 0; /* one reply per request: nothing follows the newline */
					}
					if (n + 1 < cap)
						resp[n++] = chunk[i];
				}
			}
		}
		clock_gettime(CLOCK_MONOTONIC, &t1);
		if ((t1.tv_sec - t0.tv_sec) * 1000 + (t1.tv_nsec - t0.tv_nsec) / 1000000 > 4000) {
			errno = ETIMEDOUT;
			return -1;
		}
	}
}

/* Tiny JSON field readers (flat keys only; enough for the simulator's replies). */
static const char *json_find(const char *js, const char *key)
{
	char k[64];
	snprintf(k, sizeof k, "\"%s\":", key);
	const char *p = strstr(js, k);
	if (!p)
		return NULL;
	p += strlen(k);
	while (*p == ' ')
		p++;
	return p;
}
__attribute__((unused)) static int json_int(const char *js, const char *key, int dflt)
{
	const char *p = json_find(js, key);
	return p ? atoi(p) : dflt;
}
__attribute__((unused)) static int json_str(const char *js, const char *key, char *out, size_t cap)
{
	const char *p = json_find(js, key);
	if (!p || *p != '"')
		return -1;
	p++;
	size_t n = 0;
	while (*p && *p != '"' && n + 1 < cap)
		out[n++] = *p++;
	out[n] = 0;
	return 0;
}
#endif
