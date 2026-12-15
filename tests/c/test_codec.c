/* Codec checks against packets quoted in lerobot #5324's log (bytes on a real STS3215 bus). */
#include "../../src/common/feetech.h"
#include <stdio.h>
#include <string.h>
static int fails;
#define CHECK(c) do { if (!(c)) { printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); fails++; } } while (0)
int main(void)
{
	uint8_t p[64];
	/* "TX ff ff 02 04 02 00 57 a0   READ 87 bytes from address 0" */
	int n = ft_build_read(p, sizeof p, 2, 0, 87);
	const uint8_t rd[] = {0xff, 0xff, 0x02, 0x04, 0x02, 0x00, 0x57, 0xa0};
	CHECK(n == 8 && !memcmp(p, rd, 8));
	/* "TX ff ff 02 02 0a f1   RESET (0x0A)" */
	n = ft_build(p, sizeof p, 2, FT_RESET, NULL, 0);
	const uint8_t rs[] = {0xff, 0xff, 0x02, 0x02, 0x0a, 0xf1};
	CHECK(n == 6 && !memcmp(p, rs, 6));
	/* "RX ff ff 02 02 00 fb   status, error 0" */
	const uint8_t st[] = {0xff, 0xff, 0x02, 0x02, 0x00, 0xfb};
	struct ft_status s;
	CHECK(ft_parse_status(st, sizeof st, &s, NULL) == 6 && s.id == 2 && s.error == 0 && s.nparams == 0);
	/* partial / garbage / bad checksum */
	CHECK(ft_parse_status(st, 4, &s, NULL) == 0);
	const uint8_t junk[] = {0x00, 0xff, 0xff};
	CHECK(ft_parse_status(junk, 3, &s, NULL) == -1);
	uint8_t bad[6];
	memcpy(bad, st, 6);
	bad[5] ^= 1;
	size_t bl = 0;
	CHECK(ft_parse_status(bad, 6, &s, &bl) == -2 && bl == 6);
	/* Present_Position = 0x1815 = 6165 and 0x0816 = 2070 (little endian) */
	const uint8_t pp[] = {0x15, 0x18};
	CHECK(ft_decode_sm(ft_u16(pp), 15) == 6165);
	/* sign-magnitude: Homing_Offset -1772 (bit 11), negative extended -3226 (bit 15) */
	CHECK(ft_decode_sm(ft_encode_sm(-1772, 11), 11) == -1772);
	CHECK(ft_encode_sm(-1772, 11) == (1772 | 0x800));
	CHECK(ft_decode_sm(ft_encode_sm(-3226, 15), 15) == -3226);
	CHECK(ft_decode_sm(ft_encode_sm(508, 10), 10) == 508);
	/* sync write layout */
	uint8_t ids[2] = {1, 2}, data[4] = {0x10, 0x08, 0x20, 0x08};
	n = ft_build_sync_write(p, sizeof p, 42, 2, ids, 2, data);
	const uint8_t sw[] = {0xff, 0xff, 0xfe, 0x0a, 0x83, 42, 2, 1, 0x10, 0x08, 2, 0x20, 0x08};
	CHECK(n == 14 && !memcmp(p, sw, 13) && p[13] == ft_checksum(p + 2, 11));
	printf(fails ? "codec: %d FAILED\n" : "codec: all passed\n", fails);
	return fails != 0;
}
