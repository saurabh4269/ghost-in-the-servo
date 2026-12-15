/*
 * hostdrv: the driver core (arm.c, bus.c, feetech.c, unchanged) as a plain host process talking to the
 * simulator over TCP. Development harness only; the product is the QNX resource manager in src/resmgr.
 *
 * stdin lines:  <client> <text-api line>     e.g. "c1 claim 200", "c1 torque on all", "c2 goal 2=2100"
 *               <client> close               (fd closed / process died)
 *               <client> hb                  (heartbeat)
 *               status | diag | quit
 * stdout:       "OK" | "ERR <ERRNO> <REASON> <text>" per command, status blocks, driver log lines "# ..."
 * The poll runs every poll_ms between commands, like the resmgr's timer pulse.
 */
#include "../common/arm.h"
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static long long now_ms(void)
{
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (long long)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static void log_line(const char *s)
{
	printf("# %s\n", s);
	fflush(stdout);
}

#define NCLIENTS 8
static uint32_t gens[NCLIENTS];

int main(int argc, char **argv)
{
	int port = argc > 1 ? atoi(argv[1]) : 5550;
	const char *cfgpath = argc > 2 ? argv[2] : NULL;
	struct bus bus;
	struct arm_cfg cfg;
	static struct arm arm;
	arm_default_cfg(&cfg);
	if (cfgpath && arm_load_cfg(&cfg, cfgpath) != 0) {
		fprintf(stderr, "bad config %s\n", cfgpath);
		return 1;
	}
	cfg.simulated = 1;
	if (bus_open_tcp(&bus, "127.0.0.1", port) != 0) {
		perror("connect sim");
		return 1;
	}
	if (arm_init(&arm, &bus, &cfg, log_line) != 0)
		log_line("bus not ready");
	printf("READY\n");
	fflush(stdout);
	char line[512];
	size_t len = 0;
	int skipping = 0; /* inside an oversized line: drop bytes up to its newline */
	long long next_poll = now_ms();
	for (;;) {
		long long now = now_ms();
		if (now >= next_poll) {
			arm_poll(&arm, now);
			next_poll = now + cfg.poll_ms;
		}
		struct pollfd p = {0, POLLIN, 0};
		int wait = (int)(next_poll - now_ms());
		if (wait < 0)
			wait = 0;
		if (poll(&p, 1, wait) <= 0)
			continue;
		ssize_t r = read(0, line + len, sizeof line - 1 - len);
		if (r <= 0)
			break;
		len += (size_t)r;
		line[len] = 0;
		if (skipping || (len == sizeof line - 1 && !strchr(line, '\n'))) {
			/* like io_write: a line longer than 511 bytes is refused whole (E2BIG), never cut and executed */
			char *nl = strchr(line, '\n');
			if (!skipping) {
				printf("ERR E2BIG BAD_ARG line longer than %zu bytes\n", sizeof line - 1);
				fflush(stdout);
			}
			skipping = !nl;
			if (!nl) {
				len = 0;
				continue;
			}
			memmove(line, nl + 1, len - (size_t)(nl + 1 - line) + 1);
			len = strlen(line);
		}
		char *nl;
		while ((nl = strchr(line, '\n'))) {
			*nl = 0;
			char cmdline[512];
			snprintf(cmdline, sizeof cmdline, "%s", line);
			memmove(line, nl + 1, len - (size_t)(nl + 1 - line) + 1);
			len = strlen(line);
			if (!strcmp(cmdline, "quit"))
				return 0;
			static char buf[8192];
			if (!strcmp(cmdline, "status") || !strcmp(cmdline, "diag")) {
				int n = !strcmp(cmdline, "status") ? arm_format_status(&arm, buf, sizeof buf)
				                                    : arm_format_diag(&arm, buf, sizeof buf);
				fwrite(buf, 1, (size_t)n, stdout);
				printf("END\n");
				fflush(stdout);
				continue;
			}
			int c = (cmdline[0] == 'c') ? atoi(cmdline + 1) : -1;
			char *rest = strchr(cmdline, ' ');
			if (c < 0 || c >= NCLIENTS || !rest) {
				printf("ERR EINVAL BAD_ARG usage\n");
				fflush(stdout);
				continue;
			}
			rest++;
			struct sts_refusal ref;
			int e = 0;
			if (!strcmp(rest, "close")) {
				arm_client_gone(&arm, gens[c]);
				gens[c] = 0;
			} else if (!strncmp(rest, "claimdev", 8)) {
				/* devctl-style claim: heartbeat always on */
				struct sts_claim cl = {(uint32_t)strtoul(rest + 8, NULL, 10), STS_LOSS_HOLD};
				e = arm_claim_devctl(&arm, &gens[c], 1000 + c, &cl, now_ms(), &ref);
			} else {
				e = arm_text_command(&arm, &gens[c], 1000 + c, rest, now_ms(), &ref);
			}
			if (e)
				printf("ERR %s %s %s\n", arm_errno_name(e), arm_reason_name(ref.reason), ref.text);
			else
				printf("OK\n");
			fflush(stdout);
		}
	}
	return 0;
}
