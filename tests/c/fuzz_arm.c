/* Fuzz the driver core's input paths against the STS3215 simulator (build with ASan + UBSan: `make test` does).
 *
 *   fuzz_arm <sim bus port> <config> <iterations> <seed> [malformed]
 *
 * With "malformed" it sends only lines that are invalid by construction and requires EINVAL / BAD_ARG with no
 * state change for every one (run_malformed below). Otherwise:
 *
 * Inputs, mixed at random across 3 clients:
 *  - text API lines (what `echo ... > /dev/sts3215/arm` delivers): keywords, joint names, numbers including
 *    overflowing ones, separators, stray bytes, oversized and truncated lines (cut at 511 bytes as io_write does);
 *  - the devctl structs with arbitrary contents: claim, torque, goals (any int32), clear fault, release;
 *  - client death (fd closed) and poll ticks.
 * After every call it checks the invariants a client must never be able to break:
 *  - a joint with host torque on has its goal inside the calibrated limits;
 *  - a refusal carries a known reason and the errno that goes with it, and NUL-terminated text;
 *  - a joint the host turned off is never left with torque on after the next poll.
 * Sanitizers catch memory errors and undefined behaviour along the way. Prints "fuzz: ok ..." or exits 1. */
#include "../../src/common/arm.h"
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
long long arm_now_ms(void); /* arm.c */

static unsigned long long rs;
static unsigned rnd(void)
{
	rs ^= rs << 13;
	rs ^= rs >> 7;
	rs ^= rs << 17;
	return (unsigned)(rs >> 11);
}
static int pick(int n) { return (int)(rnd() % (unsigned)n); }

static void quiet(const char *s) { (void)s; }

static const char *WORDS[] = {"claim", "release", "hb", "torque", "on", "off", "all", "goal", "goaldeg", "clear",
                              "1", "2", "3", "4", "5", "6", "7", "0", "-1", "gripper", "shoulder_lift", "wrist_roll",
                              "shoulder_pan", "elbow_flex", "wrist_flex", "nosuch", "=", ",", "1,2", "1,,2", "6=",
                              "=2100", "2=2100", "6=2700", "2=-2147483648", "3=2147483647",
                              "4=99999999999999999999999", "5=1e9", "gripper=45.5", "2=0x800", "1,2,3,4,5,6",
                              "500", "20", "5000", "4294967295", "200 off", "\t", "  ", "#", "%s%n%x", "\\", "\"",
                              "goal 2=2100 3=2100 4=2100 5=2100 6=2100 1=2100 2=2101"};

static int gen_line(char *out, int cap)
{
	int n = 0, kind = pick(10);
	if (kind == 0) { /* raw bytes, no NUL */
		int len = 1 + pick(cap - 1);
		for (int i = 0; i < len; i++)
			out[n++] = (char)(1 + pick(255));
	} else if (kind == 1) { /* one huge token */
		int len = 200 + pick(cap - 201);
		for (int i = 0; i < len; i++)
			out[n++] = "goal=123456789,"[pick(15)];
	} else {
		int words = 1 + pick(kind == 2 ? 120 : 8);
		for (int w = 0; w < words && n < cap - 64; w++) {
			const char *t = WORDS[pick((int)(sizeof WORDS / sizeof *WORDS))];
			if (pick(8) == 0) { /* number token */
				char num[48];
				snprintf(num, sizeof num, "%d=%d", pick(9) - 1, (int32_t)(rnd() - (pick(2) ? 0u : 0x40000000u)));
				t = num;
				n += snprintf(out + n, (size_t)(cap - n), "%s%s", w ? " " : "", t);
				continue;
			}
			n += snprintf(out + n, (size_t)(cap - n), "%s%s", w ? " " : "", t);
		}
		if (pick(6) == 0 && n > 1) /* truncated mid-token */
			n = 1 + pick(n);
	}
	if (n > 511) /* io_write refuses anything longer with E2BIG; what reaches the parser is <= 511 bytes */
		n = 511;
	out[n] = 0;
	return n;
}

static int fails;
#define BAD(...) do { printf("FUZZ FAIL: " __VA_ARGS__); printf("\n"); fails++; } while (0)

static void check_refusal(int e, const struct sts_refusal *r, const char *what)
{
	if (!e)
		return;
	if (r->reason == 0 || r->reason >= STS_R__COUNT) {
		BAD("%s: errno %d with reason %u", what, e, r->reason);
		return;
	}
	if (r->err != e)
		BAD("%s: returned errno %d but refusal says %d (%s)", what, e, r->err, arm_reason_name(r->reason));
	if (memchr(r->text, 0, sizeof r->text) == NULL)
		BAD("%s: refusal text not terminated", what);
}

static void check_goals(struct arm *a, const char *what)
{
	for (int j = 0; j < a->cfg.njoints; j++) {
		const struct sts_joint_state *s = &a->st.j[j];
		if (!a->host_torque[j] || s->min > s->max)
			continue;
		if (a->goal[j] < s->min || a->goal[j] > s->max)
			BAD("%s: joint %d goal %d outside [%d,%d]", what, j + 1, a->goal[j], s->min, s->max);
	}
}

/* ---- malformed-only mode: every line below is invalid by construction, so the only right answer is
 * EINVAL / BAD_ARG with nothing changed: no claim taken, no torque or goal changed, no bus write. ---- */
static const char *BADNUM[] = {"x", "21x", "0x800", "1e3", "1.5", "-", "+", "--1", "99999999999999999999",
                               "-99999999999999999999", "4294969396", "2100abc", "=", "nan", "inf", "\x01", "\xff"};
static const char *BADJOINT[] = {"0", "7", "-1", "99", "nosuch", "Gripper", "1.0", "1,7", "x,1", ",", ",,", "2a"};
static const char *NOTCMD[] = {"GOAL", "Torque", "goals", "go", "claimx", "relea", "tor", "goal2=2100", "torque_on",
                               "=", "#", "%n%n", "\\", "\x7f", "\xc3\xa9", "hbb", "clearall", "goaldegx"};
#define PW(w) ((w)[pick((int)(sizeof(w) / sizeof *(w)))])
static int is_cmd(const char *t, size_t n)
{
	static const char *C[] = {"claim", "release", "hb", "torque", "clear", "goal", "goaldeg"};
	for (size_t i = 0; i < sizeof C / sizeof *C; i++)
		if (strlen(C[i]) == n && !memcmp(C[i], t, n))
			return 1;
	return 0;
}

static int gen_malformed(char *out, int cap)
{
	int n = 0;
	switch (pick(9)) {
	case 0: /* the first word is not a command: random bytes, or a near miss */
		if (pick(2)) {
			n = snprintf(out, (size_t)cap, "%s%s", PW(NOTCMD), pick(2) ? " 2=2100" : " all");
		} else {
			char raw[220];
			int len = 1 + pick(200);
			for (int i = 0; i < len; i++)
				raw[i] = (char)(1 + pick(255));
			raw[len] = 0;
			size_t a = strspn(raw, " \t\r\n"), b = strcspn(raw + a, " \t\r\n");
			/* empty, or a real command after all: prefix a byte so the first word is a near miss */
			n = snprintf(out, (size_t)cap, "%s%s", (raw[a] == 0 || is_cmd(raw + a, b)) ? "X" : "", raw);
		}
		break;
	case 1: /* claim with a bad heartbeat, a bad second word, or a stray third word */
		switch (pick(4)) {
		case 0: n = snprintf(out, (size_t)cap, "claim %s", pick(2) ? PW(BADNUM) : (pick(2) ? "5001" : "-1")); break;
		case 1: n = snprintf(out, (size_t)cap, "claim 200 %s", PW(NOTCMD)); break;
		case 2: n = snprintf(out, (size_t)cap, "claim 200 hold %s", pick(2) ? "x" : "hold"); break;
		default: n = snprintf(out, (size_t)cap, "claim %s off", PW(BADNUM)); break;
		}
		break;
	case 2: /* torque: missing or wrong on/off, a bad joint list, a stray word */
		switch (pick(4)) {
		case 0: n = snprintf(out, (size_t)cap, "torque"); break;
		case 1: n = snprintf(out, (size_t)cap, "torque %s all", pick(2) ? "ON" : PW(BADNUM)); break;
		case 2: n = snprintf(out, (size_t)cap, "torque %s %s", pick(2) ? "on" : "off", PW(BADJOINT)); break;
		default: n = snprintf(out, (size_t)cap, "torque off all %s", pick(2) ? "now" : "1"); break;
		}
		break;
	case 3: /* clear: a bad joint list or a stray word */
		n = pick(2) ? snprintf(out, (size_t)cap, "clear %s", PW(BADJOINT)) : snprintf(out, (size_t)cap, "clear 1 extra");
		break;
	case 4: /* goal with nothing, no '=', a bad joint or a bad number */
		switch (pick(4)) {
		case 0: n = snprintf(out, (size_t)cap, pick(2) ? "goal" : "goaldeg"); break;
		case 1: n = snprintf(out, (size_t)cap, "goal %s", pick(2) ? "2" : "gripper"); break;
		case 2: n = snprintf(out, (size_t)cap, "goal %s=2100", PW(BADJOINT)); break;
		default: n = snprintf(out, (size_t)cap, "goal 2=%s", pick(4) ? PW(BADNUM) : ""); break;
		}
		break;
	case 5: { /* goaldeg out of range or not a number */
		static const char *BD[] = {"361", "-361", "1e9", "nan", "inf", "-inf", "1e400", "0x10", "45deg", ""};
		n = snprintf(out, (size_t)cap, "goaldeg %d=%s", 1 + pick(6), PW(BD));
		break;
	}
	case 6: /* valid goals first, then one bad token: all or nothing */
		n = snprintf(out, (size_t)cap, "goal");
		for (int k = pick(5); k > 0; k--)
			n += snprintf(out + n, (size_t)(cap - n), " %d=2100", 1 + pick(6));
		n += snprintf(out + n, (size_t)(cap - n), " %s", pick(2) ? "3=21x" : "9=2100");
		break;
	case 7: { /* a valid command made too long: lines of 512+ bytes are refused whole */
		int target = 512 + pick(150);
		n = snprintf(out, (size_t)cap, "goal 2=2100");
		while (n < target)
			out[n++] = ' ';
		n += snprintf(out + n, (size_t)(cap - n), "3=2100");
		break;
	}
	default: { /* a valid command cut inside a token so that it no longer parses */
		static const char *CUT[] = {"torq", "torque o", "goal 2", "goal 2=", "goaldeg 1", "goaldeg 1=", "clai",
		                            "claim 20 hol", "claim 200 of", "goal gripp=2700", "torque on gripp", "cle", "rel"};
		n = snprintf(out, (size_t)cap, "%s", PW(CUT));
		break;
	}
	}
	return n;
}

struct snap { uint32_t ctrl_gen, gens[3], tx; int host_torque[STS_NJOINTS]; int32_t goal[STS_NJOINTS]; };
static void take(struct snap *z, const struct arm *a, const uint32_t *gens, const struct bus *b)
{
	memset(z, 0, sizeof *z);
	z->ctrl_gen = a->ctrl_gen;
	memcpy(z->gens, gens, sizeof z->gens);
	z->tx = b->tx_pkts;
	for (int j = 0; j < a->cfg.njoints; j++) {
		z->host_torque[j] = a->host_torque[j];
		z->goal[j] = a->goal[j];
	}
}

static int run_malformed(struct arm *a, struct bus *b, int iters)
{
	uint32_t gens[3] = {0, 0, 0};
	long long now = arm_now_ms();
	struct sts_refusal r;
	char line[800];
	unsigned lines = 0, held = 0;
	for (int it = 0; it < iters && fails < 20; it++) {
		if (it % 400 == 0) { /* alternate: nobody holds the arm / client 0 holds it with torque on */
			if ((it / 400) % 2) {
				int e = arm_text_command(a, &gens[0], 1000, "claim 0", now, &r);
				if (!e)
					e = arm_text_command(a, &gens[0], 1000, "torque on all", now, &r);
				if (e)
					BAD("setup: claim / torque on refused: %s", r.text);
				held = 1;
			} else {
				arm_client_gone(a, gens[0]);
				gens[0] = 0;
				held = 0;
			}
			arm_poll(a, now);
		}
		gen_malformed(line, (int)sizeof line);
		int c = pick(3);
		struct snap before, after;
		take(&before, a, gens, b);
		memset(&r, 0, sizeof r);
		int e = arm_text_command(a, &gens[c], 1000 + c, line, now, &r);
		take(&after, a, gens, b);
		if (e != EINVAL || r.reason != STS_R_BAD_ARG)
			BAD("client %d (%s) got errno %d %s, want EINVAL BAD_ARG: [%.80s]", c,
			    held ? "client 0 holds the arm" : "nobody holds the arm", e, e ? arm_reason_name(r.reason) : "OK", line);
		else if (memcmp(&before, &after, sizeof before))
			BAD("malformed line changed state (claim, torque, goal or a bus write): [%.80s]", line);
		check_refusal(e, &r, "malformed");
		lines++;
		now += 5;
	}
	if (fails) {
		printf("fuzz malformed: %d FAILED\n", fails);
		return 1;
	}
	printf("fuzz malformed: ok lines=%u, every one EINVAL BAD_ARG with no state change\n", lines);
	return 0;
}

int main(int argc, char **argv)
{
	if (argc < 5) {
		fprintf(stderr, "usage: fuzz_arm <port> <cfg> <iterations> <seed>\n");
		return 2;
	}
	int port = atoi(argv[1]), iters = atoi(argv[3]);
	rs = 0x9E3779B97F4A7C15ull ^ (unsigned long long)atoll(argv[4]);
	struct bus bus;
	struct arm_cfg cfg;
	static struct arm arm;
	arm_default_cfg(&cfg);
	if (arm_load_cfg(&cfg, argv[2]) != 0) {
		fprintf(stderr, "bad cfg\n");
		return 2;
	}
	cfg.simulated = 1;
	if (bus_open_tcp(&bus, "127.0.0.1", port) != 0 || arm_init(&arm, &bus, &cfg, quiet) != 0) {
		fprintf(stderr, "bring-up failed\n");
		return 2;
	}
	if (argc > 5 && !strcmp(argv[5], "malformed"))
		return run_malformed(&arm, &bus, iters);
	uint32_t gens[3] = {0, 0, 0};
	long long now = arm_now_ms();
	char line[700];
	unsigned counts[8] = {0};
	unsigned refused = 0;
	for (int it = 0; it < iters && fails < 20; it++) {
		int c = pick(3), action = pick(16);
		struct sts_refusal r;
		memset(&r, 0, sizeof r);
		int e = 0;
		now += pick(40);
		const char *what = "?";
		if (action < 8) {
			gen_line(line, sizeof line);
			e = arm_text_command(&arm, &gens[c], 1000 + c, line, now, &r);
			what = "text";
			counts[0]++;
		} else if (action == 8) {
			struct sts_claim cl = {rnd() % 3 ? (uint32_t)pick(6000) : rnd(), rnd() % 4 ? STS_LOSS_HOLD : rnd()};
			e = arm_claim(&arm, &gens[c], 1000 + c, &cl, now, &r);
			what = "claim";
			counts[1]++;
		} else if (action == 9) {
			struct sts_torque t = {rnd() % 2 ? (uint32_t)pick(64) : rnd(), rnd() % 3 ? (uint32_t)pick(2) : rnd()};
			e = arm_torque(&arm, gens[c], &t, now, &r);
			what = "torque";
			counts[2]++;
		} else if (action <= 12) {
			struct sts_goals g;
			g.mask = rnd() % 2 ? (uint32_t)pick(64) : rnd();
			for (int j = 0; j < STS_NJOINTS; j++) {
				int32_t p = arm.st.j[j].present;
				switch (pick(4)) {
				case 0: g.goal[j] = (int32_t)rnd(); break;
				case 1: g.goal[j] = (int32_t)((uint32_t)p + (uint32_t)(pick(1000) - 500)); break;
				case 2: g.goal[j] = (int32_t)((uint32_t)p + (uint32_t)(pick(60) - 30)); break;
				default: g.goal[j] = pick(2) ? INT32_MIN : INT32_MAX; break;
				}
			}
			e = arm_goals(&arm, gens[c], &g, now, &r);
			what = "goals";
			counts[3]++;
		} else if (action == 13) {
			e = arm_clear_fault(&arm, gens[c], rnd(), now, &r);
			what = "clear";
			counts[4]++;
		} else if (action == 14) {
			if (pick(2)) {
				arm_client_gone(&arm, gens[c]);
				gens[c] = 0;
				what = "close";
			} else {
				e = arm_release(&arm, gens[c]);
				what = "release";
			}
			counts[5]++;
		} else {
			arm_poll(&arm, now);
			what = "poll";
			counts[6]++;
		}
		if (e) {
			refused++;
			check_refusal(e, &r, what);
		}
		check_goals(&arm, what);
		if (it % 64 == 0) {
			/* let the simulated servos act on what was sent, then check no unwanted torque survives a poll */
			arm_poll(&arm, now);
			struct timespec ts = {0, 25 * 1000000L};
			nanosleep(&ts, NULL);
			arm_poll(&arm, now);
			for (int j = 0; j < arm.cfg.njoints; j++)
				if (!arm.host_torque[j] && (arm.st.j[j].flags & STS_JF_TORQUE_ON)) {
					arm_poll(&arm, now); /* one poll to see the fix land */
					if (!arm.host_torque[j] && (arm.st.j[j].flags & STS_JF_TORQUE_ON))
						BAD("joint %d torque on without host intent after two polls", j + 1);
				}
		}
	}
	if (fails) {
		printf("fuzz: %d FAILED\n", fails);
		return 1;
	}
	printf("fuzz: ok iterations=%d text=%u claim=%u torque=%u goals=%u clear=%u close=%u poll=%u refused=%u\n", iters,
	       counts[0], counts[1], counts[2], counts[3], counts[4], counts[5], counts[6], refused);
	return 0;
}
