/* The devctl size rules (arm_devctl_size_check), the same function src/resmgr/main.c calls before it decodes a
 * message. Stated here as the API promises them (docs/API.md), not copied from the code:
 *  - a command that carries a struct (CLAIM, TORQUE, GOALS, CLEAR_FAULT) gets EINVAL unless the client declared
 *    and actually sent at least the whole struct;
 *  - a command that returns a struct (STATE, LAST_REFUSAL) gets EINVAL unless the client's buffer holds all of it
 *    and the reply fits in one message;
 *  - RELEASE and HEARTBEAT carry nothing and are never refused for size;
 *  - any other command number gets ENOSYS (the caller sees ENOTTY).
 * Exhaustive near the boundaries, then 2,000,000 random (dcmd, sizes). Prints "devctl: all passed" or exits 1. */
#include "../../src/common/arm.h"
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>

static int fails;
#define CHECK(cond, ...) do { if (!(cond)) { printf("FAIL: " __VA_ARGS__); printf("\n"); if (++fails > 20) exit(1); } } while (0)

struct cmd { unsigned dcmd; const char *name; size_t in, out; };
static const struct cmd CMDS[] = {
	{STS_DCMD_CLAIM, "CLAIM", sizeof(struct sts_claim), 0},
	{STS_DCMD_TORQUE, "TORQUE", sizeof(struct sts_torque), 0},
	{STS_DCMD_GOALS, "GOALS", sizeof(struct sts_goals), 0},
	{STS_DCMD_CLEAR_FAULT, "CLEAR_FAULT", sizeof(struct sts_mask), 0},
	{STS_DCMD_STATE, "STATE", 0, sizeof(struct sts_state)},
	{STS_DCMD_LAST_REFUSAL, "LAST_REFUSAL", 0, sizeof(struct sts_refusal)},
	{STS_DCMD_RELEASE, "RELEASE", 0, 0},
	{STS_DCMD_HEARTBEAT, "HEARTBEAT", 0, 0},
};
#define NCMDS (sizeof CMDS / sizeof *CMDS)
#define CAP 2048 /* rattr.msg_max_size in src/resmgr/main.c, ignoring the reply header */

static int expected(const struct cmd *c, size_t nbytes, size_t avail, size_t cap)
{
	if (c->in && (nbytes < c->in || avail < c->in))
		return EINVAL;
	if (c->out && (nbytes < c->out || c->out > cap))
		return EINVAL;
	return 0;
}

static unsigned long long rs = 0x2545F4914F6CDD1Dull;
static unsigned rnd(void) { rs ^= rs << 13; rs ^= rs >> 7; rs ^= rs << 17; return (unsigned)(rs >> 11); }

int main(void)
{
	/* the replies must fit the resource manager's message size, or STATE could never succeed */
	CHECK(sizeof(struct sts_state) < CAP, "sts_state (%zu bytes) does not fit msg_max_size %d", sizeof(struct sts_state), CAP);
	for (size_t i = 0; i < NCMDS; i++) {
		const struct cmd *c = &CMDS[i];
		size_t s = c->in ? c->in : c->out;
		for (size_t nb = 0; nb <= s + 16; nb++)
			for (size_t av = 0; av <= s + 16; av += (av < s - 1 || av > s + 1) ? 4 : 1) {
				int got = arm_devctl_size_check(c->dcmd, nb, av, CAP);
				int want = expected(c, nb, av, CAP);
				CHECK(got == want, "%s nbytes=%zu avail=%zu: got %d want %d", c->name, nb, av, got, want);
			}
		if (c->in) {
			CHECK(arm_devctl_size_check(c->dcmd, c->in - 1, c->in, CAP) == EINVAL, "%s: one byte short declared", c->name);
			CHECK(arm_devctl_size_check(c->dcmd, c->in, c->in - 1, CAP) == EINVAL, "%s: one byte short sent", c->name);
			CHECK(arm_devctl_size_check(c->dcmd, c->in, c->in, CAP) == 0, "%s: exact size", c->name);
		}
		if (c->out) {
			CHECK(arm_devctl_size_check(c->dcmd, c->out - 1, 0, CAP) == EINVAL, "%s: reply buffer one byte short", c->name);
			CHECK(arm_devctl_size_check(c->dcmd, c->out, 0, c->out - 1) == EINVAL, "%s: reply larger than a message", c->name);
			CHECK(arm_devctl_size_check(c->dcmd, c->out, 0, CAP) == 0, "%s: exact buffer", c->name);
		}
	}
	unsigned unknown = 0;
	for (int it = 0; it < 2000000; it++) {
		const struct cmd *c = NULL;
		unsigned dcmd;
		if (rnd() % 4) {
			c = &CMDS[rnd() % NCMDS];
			dcmd = c->dcmd;
		} else {
			dcmd = rnd() ^ (rnd() << 21);
			for (size_t i = 0; i < NCMDS; i++)
				if (CMDS[i].dcmd == dcmd)
					c = &CMDS[i];
		}
		size_t nb = rnd() % 4096, av = rnd() % 4096, cap = rnd() % 4096;
		if (rnd() % 2) { nb = rnd() % 1200; av = rnd() % 1200; } /* dwell near the struct sizes */
		int got = arm_devctl_size_check(dcmd, nb, av, cap);
		if (!c) {
			unknown++;
			CHECK(got == ENOSYS, "unknown dcmd 0x%08x: got %d", dcmd, got);
		} else {
			CHECK(got == expected(c, nb, av, cap), "%s nbytes=%zu avail=%zu cap=%zu: got %d", c->name, nb, av, cap, got);
		}
	}
	if (fails)
		return 1;
	printf("devctl: all passed (%zu commands at every boundary, 2000000 random, %u unknown dcmds)\n", NCMDS, unknown);
	return 0;
}
