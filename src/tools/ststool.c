/*
 * ststool: inspect the /dev/sts3215 driver, or talk to the raw bus during hardware bring-up.
 *
 *   ststool state                       driver state via devctl (STS_DCMD_STATE)
 *   ststool raw -d DEV [-b BAUD] CMD    raw Feetech bus, ONLY while the driver is not running:
 *       scan                            ping ids 1..253
 *       ping ID
 *       read ID ADDR LEN                hex dump
 *       read16 ID ADDR [SIGNBIT]        u16 (sign-magnitude decode if SIGNBIT given, e.g. 15)
 *       write ID ADDR BYTE...           e.g. write 2 55 1   (Lock=1)
 *       write16 ID ADDR VALUE
 *       reset ID                        instruction 0x0A
 *       pos ID                          Present_Position with Phase bit 4 clear and set (#5324 check)
 *       dump ID                         the registers that matter for the three faults
 * Licence: Apache-2.0.
 */
#include "../common/bus.h"
#include "sts3215.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static int state(void)
{
	int fd = open(STS_PATH_ARM, O_RDONLY);
	if (fd < 0) {
		perror(STS_PATH_ARM);
		return 1;
	}
	struct sts_state s;
	if (sts_get_state(fd, &s) != 0) {
		perror("STS_DCMD_STATE");
		return 1;
	}
	printf("api %u flags 0x%x seq %u controller %d\n", s.api_version, s.bus_flags, s.seq, s.controller_pid);
	printf("j id name           present extended  goal   min   max  load flags\n");
	for (int j = 0; j < STS_NJOINTS; j++) {
		struct sts_joint_state *x = &s.j[j];
		printf("%d %2u %-14s %7d %8d %5d %5d %5d %5d 0x%04x\n", j + 1, x->id, sts_joint_name(j), x->present,
		       x->extended, x->goal, x->min, x->max, x->load, x->flags);
	}
	printf("refusals:");
	for (int i = 1; i < STS_R__COUNT; i++)
		if (s.refusals[i])
			printf(" %s=%u", sts_reason_name((uint32_t)i), s.refusals[i]);
	printf("\n");
	return 0;
}

static int u16cmd(struct bus *b, int id, int addr, int signbit)
{
	uint16_t v;
	if (bus_read_u16(b, (uint8_t)id, (uint8_t)addr, &v) != 0) {
		printf("id %d: no answer\n", id);
		return 1;
	}
	if (signbit)
		printf("%d\n", ft_decode_sm(v, signbit));
	else
		printf("%u\n", v);
	return 0;
}

static int pos(struct bus *b, int id)
{
	uint8_t ph;
	uint16_t a, c;
	if (bus_read_u8(b, (uint8_t)id, REG_PHASE, &ph) || bus_read_u16(b, (uint8_t)id, REG_PRESENT_POS, &a))
		return printf("id %d: no answer\n", id), 1;
	/* Phase lives in EEPROM: write it with Lock=1 so the change stays in RAM only */
	bus_write_u8(b, (uint8_t)id, REG_LOCK, 1);
	bus_write_u8(b, (uint8_t)id, REG_PHASE, (uint8_t)(ph | 0x10));
	bus_read_u16(b, (uint8_t)id, REG_PRESENT_POS, &c);
	bus_write_u8(b, (uint8_t)id, REG_PHASE, ph);
	int n = ft_decode_sm(a, 15), e = ft_decode_sm(c, 15);
	printf("id %d phase %u present %d extended %d -> %s\n", id, ph, n, e,
	       n == e ? "OK" : "HIDDEN TURN COUNT (lerobot #5324)");
	return 0;
}

static int dump(struct bus *b, int id)
{
	static const struct { const char *n; int a, len, sb; } R[] = {
		{"Model", REG_MODEL, 2, 0}, {"Min_Position_Limit", REG_MIN_POS, 2, 0},
		{"Max_Position_Limit", REG_MAX_POS, 2, 0}, {"Max_Torque_Limit(EEPROM)", REG_MAX_TORQUE, 2, 0},
		{"Phase", REG_PHASE, 1, 0}, {"Homing_Offset", REG_HOMING_OFFSET, 2, 11},
		{"Operating_Mode", REG_MODE, 1, 0}, {"Torque_Enable", REG_TORQUE_ENABLE, 1, 0},
		{"Goal_Position", REG_GOAL_POS, 2, 15}, {"Torque_Limit(RAM,48)", REG_TORQUE_LIMIT, 2, 0},
		{"Lock", REG_LOCK, 1, 0}, {"Present_Position", REG_PRESENT_POS, 2, 15},
		{"Present_Load", REG_PRESENT_LOAD, 2, 10}, {"Present_Voltage", REG_PRESENT_VOLT, 1, 0},
		{"Present_Temperature", REG_PRESENT_TEMP, 1, 0}, {"Status", REG_STATUS, 1, 0}};
	for (size_t i = 0; i < sizeof R / sizeof R[0]; i++) {
		uint8_t d[2] = {0, 0};
		if (bus_read(b, (uint8_t)id, (uint8_t)R[i].a, (uint8_t)R[i].len, d, NULL) != 0) {
			printf("%-26s (reg %d) no answer\n", R[i].n, R[i].a);
			continue;
		}
		int v = R[i].len == 2 ? ft_u16(d) : d[0];
		if (R[i].sb)
			v = ft_decode_sm((uint16_t)v, R[i].sb);
		printf("%-26s (reg %2d) %d\n", R[i].n, R[i].a, v);
	}
	return 0;
}

static int raw(int argc, char **argv)
{
	const char *dev = "/dev/serusb1";
	int baud = 1000000, opt;
	optind = 1;
	while ((opt = getopt(argc, argv, "d:b:")) != -1) {
		if (opt == 'd') dev = optarg;
		else if (opt == 'b') baud = atoi(optarg);
		else return 2;
	}
	if (optind >= argc)
		return fprintf(stderr, "ststool raw: missing command\n"), 2;
	struct bus b;
	if (bus_open_serial(&b, dev, baud) != 0)
		return perror(dev), 1;
	char **a = argv + optind;
	int n = argc - optind;
#define A(i) (n > (i) ? atoi(a[i]) : 0)
	if (!strcmp(a[0], "scan")) {
		b.timeout_ms = 10;
		for (int id = 1; id < 254; id++)
			if (bus_ping(&b, (uint8_t)id, NULL) == 0)
				printf("id %d answers\n", id);
		return 0;
	}
	if (!strcmp(a[0], "ping")) {
		uint8_t e;
		int r = bus_ping(&b, (uint8_t)A(1), &e);
		printf(r ? "id %d: no answer\n" : "id %d: ok, error byte 0x%02x\n", A(1), e);
		return r != 0;
	}
	if (!strcmp(a[0], "read")) {
		uint8_t d[256];
		if (bus_read(&b, (uint8_t)A(1), (uint8_t)A(2), (uint8_t)A(3), d, NULL) != 0)
			return printf("no answer\n"), 1;
		for (int i = 0; i < A(3); i++)
			printf("%02x%c", d[i], i + 1 == A(3) ? '\n' : ' ');
		return 0;
	}
	if (!strcmp(a[0], "read16"))
		return u16cmd(&b, A(1), A(2), A(3));
	if (!strcmp(a[0], "write") && n >= 4) {
		uint8_t d[64];
		int k = 0;
		for (int i = 3; i < n && k < 64; i++)
			d[k++] = (uint8_t)atoi(a[i]);
		uint8_t e = 0;
		int r = bus_write(&b, (uint8_t)A(1), (uint8_t)A(2), d, (uint8_t)k, &e);
		printf(r ? "no answer\n" : "ok, error byte 0x%02x\n", e);
		return r != 0;
	}
	if (!strcmp(a[0], "write16")) {
		int r = bus_write_u16(&b, (uint8_t)A(1), (uint8_t)A(2), (uint16_t)A(3));
		printf(r ? "no answer\n" : "ok\n");
		return r != 0;
	}
	if (!strcmp(a[0], "reset")) {
		int r = bus_reset(&b, (uint8_t)A(1));
		printf(r ? "no answer\n" : "ok\n");
		return r != 0;
	}
	if (!strcmp(a[0], "pos"))
		return pos(&b, A(1));
	if (!strcmp(a[0], "dump"))
		return dump(&b, A(1));
	fprintf(stderr, "ststool raw: unknown command %s\n", a[0]);
	return 2;
}

int main(int argc, char **argv)
{
	if (argc >= 2 && !strcmp(argv[1], "state"))
		return state();
	if (argc >= 2 && !strcmp(argv[1], "raw"))
		return raw(argc - 1, argv + 1);
	fprintf(stderr, "usage: ststool state | ststool raw -d DEV [-b BAUD] scan|ping|read|read16|write|write16|reset|pos|dump ...\n");
	return 2;
}
