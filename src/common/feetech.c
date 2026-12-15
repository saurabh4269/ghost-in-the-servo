/* Feetech protocol v1 codec. See feetech.h. */
#include "feetech.h"
#include <string.h>

uint8_t ft_checksum(const uint8_t *p, size_t n)
{
	unsigned s = 0;
	for (size_t i = 0; i < n; i++)
		s += p[i];
	return (uint8_t)(~s & 0xff);
}

int ft_build(uint8_t *out, size_t cap, uint8_t id, uint8_t instr, const uint8_t *params, size_t nparams)
{
	size_t total = nparams + 6;
	if (total > cap || nparams + 2 > 255)
		return -1;
	out[0] = 0xff;
	out[1] = 0xff;
	out[2] = id;
	out[3] = (uint8_t)(nparams + 2);
	out[4] = instr;
	if (nparams)
		memcpy(out + 5, params, nparams);
	out[5 + nparams] = ft_checksum(out + 2, nparams + 3);
	return (int)total;
}

int ft_build_read(uint8_t *out, size_t cap, uint8_t id, uint8_t addr, uint8_t len)
{
	uint8_t p[2] = {addr, len};
	return ft_build(out, cap, id, FT_READ, p, 2);
}

int ft_build_write(uint8_t *out, size_t cap, uint8_t id, uint8_t addr, const uint8_t *data, size_t len)
{
	uint8_t p[FT_MAX_PKT];
	if (len + 1 > sizeof p)
		return -1;
	p[0] = addr;
	memcpy(p + 1, data, len);
	return ft_build(out, cap, id, FT_WRITE, p, len + 1);
}

int ft_build_sync_read(uint8_t *out, size_t cap, uint8_t addr, uint8_t len, const uint8_t *ids, size_t nids)
{
	uint8_t p[FT_MAX_PKT];
	if (nids + 2 > sizeof p)
		return -1;
	p[0] = addr;
	p[1] = len;
	memcpy(p + 2, ids, nids);
	return ft_build(out, cap, FT_BROADCAST, FT_SYNC_READ, p, nids + 2);
}

int ft_build_sync_write(uint8_t *out, size_t cap, uint8_t addr, uint8_t len, const uint8_t *ids, size_t nids,
                        const uint8_t *data)
{
	uint8_t p[FT_MAX_PKT];
	size_t n = 2 + nids * (1 + (size_t)len);
	if (n > sizeof p)
		return -1;
	p[0] = addr;
	p[1] = len;
	uint8_t *w = p + 2;
	for (size_t i = 0; i < nids; i++) {
		*w++ = ids[i];
		memcpy(w, data + i * len, len);
		w += len;
	}
	return ft_build(out, cap, FT_BROADCAST, FT_SYNC_WRITE, p, n);
}

int ft_parse_status(const uint8_t *buf, size_t n, struct ft_status *st, size_t *bad_len)
{
	if (n < 1)
		return 0;
	if (buf[0] != 0xff)
		return -1;
	if (n < 2)
		return 0;
	if (buf[1] != 0xff)
		return -1;
	if (n < 4)
		return 0;
	if (buf[2] == 0xff) /* tolerate a third 0xff */
		return -1;
	uint8_t len = buf[3];
	if (len < 2)
		return -1;
	size_t total = (size_t)len + 4;
	if (n < total)
		return 0;
	uint8_t chk = ft_checksum(buf + 2, total - 3);
	if (chk != buf[total - 1]) {
		if (bad_len)
			*bad_len = total;
		return -2;
	}
	st->id = buf[2];
	st->error = buf[4];
	st->nparams = (uint8_t)(len - 2);
	memcpy(st->params, buf + 5, st->nparams);
	return (int)total;
}

int32_t ft_decode_sm(uint16_t raw, int sign_bit)
{
	uint16_t mag = raw & (uint16_t)((1u << sign_bit) - 1);
	return (raw >> sign_bit) & 1 ? -(int32_t)mag : (int32_t)mag;
}

uint16_t ft_encode_sm(int32_t v, int sign_bit)
{
	uint32_t maxmag = (1u << sign_bit) - 1;
	if (v < 0) {
		uint32_t m = (uint32_t)(-v);
		if (m > maxmag)
			m = maxmag;
		return (uint16_t)(m | (1u << sign_bit));
	}
	if ((uint32_t)v > maxmag)
		v = (int32_t)maxmag;
	return (uint16_t)v;
}
