/* Feetech SCS/STS protocol v1 (STS3215) packet codec. Portable C99, no I/O. */
#ifndef FEETECH_H
#define FEETECH_H
#include <stddef.h>
#include <stdint.h>

/* Instructions */
#define FT_PING 0x01
#define FT_READ 0x02
#define FT_WRITE 0x03
#define FT_REG_WRITE 0x04
#define FT_ACTION 0x05
#define FT_RESET 0x0A /* clears the multi-turn count, keeps registers (lerobot #5324) */
#define FT_SYNC_READ 0x82
#define FT_SYNC_WRITE 0x83
#define FT_BROADCAST 0xFE

/* STS3215 control table (verified against LeRobot tables.py @d0bb6ba) */
#define REG_MODEL 3            /* 2 bytes, 777 */
#define REG_ID 5
#define REG_MIN_POS 9          /* 2 */
#define REG_MAX_POS 11         /* 2 */
#define REG_MAX_TORQUE 16      /* 2, EEPROM */
#define REG_PHASE 18           /* bit 4: Present_Position shows the multi-turn value */
#define REG_HOMING_OFFSET 31   /* 2, sign-magnitude bit 11 */
#define REG_MODE 33            /* 0 position, 1 velocity, 2 PWM, 3 step */
#define REG_TORQUE_ENABLE 40
#define REG_ACCEL 41
#define REG_GOAL_POS 42        /* 2, sign-magnitude bit 15 */
#define REG_GOAL_TIME 44
#define REG_GOAL_VEL 46
#define REG_TORQUE_LIMIT 48    /* 2, RAM; reset to Max_Torque_Limit at power-on */
#define REG_LOCK 55
#define REG_PRESENT_POS 56     /* 2, sign-magnitude bit 15 */
#define REG_PRESENT_VEL 58     /* 2, sign bit 15 */
#define REG_PRESENT_LOAD 60    /* 2, sign bit 10 */
#define REG_PRESENT_VOLT 62
#define REG_PRESENT_TEMP 63
#define REG_STATUS 65
#define REG_MOVING 66
#define REG_PRESENT_CURRENT 69

#define PHASE_MULTITURN_VIEW 0x10

#define FT_MAX_PKT 256

/* Build instruction packets. Return packet length, or -1 if it does not fit. */
int ft_build(uint8_t *out, size_t cap, uint8_t id, uint8_t instr, const uint8_t *params, size_t nparams);
int ft_build_read(uint8_t *out, size_t cap, uint8_t id, uint8_t addr, uint8_t len);
int ft_build_write(uint8_t *out, size_t cap, uint8_t id, uint8_t addr, const uint8_t *data, size_t len);
int ft_build_sync_read(uint8_t *out, size_t cap, uint8_t addr, uint8_t len, const uint8_t *ids, size_t nids);
/* data is nids * len bytes, servo i's bytes at data + i*len */
int ft_build_sync_write(uint8_t *out, size_t cap, uint8_t addr, uint8_t len, const uint8_t *ids, size_t nids,
                        const uint8_t *data);

uint8_t ft_checksum(const uint8_t *pkt_from_id, size_t n);

/* Parse one status packet from buf. Returns:
 *  >0  bytes consumed, *st filled
 *   0  need more bytes
 *  -1  garbage at the start (caller drops 1 byte and retries)
 *  -2  bad checksum (caller drops the packet: returns length in *bad_len) */
struct ft_status {
	uint8_t id;
	uint8_t error;
	uint8_t nparams;
	uint8_t params[FT_MAX_PKT];
};
int ft_parse_status(const uint8_t *buf, size_t n, struct ft_status *st, size_t *bad_len);

/* Little-endian 16-bit with sign-magnitude decode/encode */
static inline uint16_t ft_u16(const uint8_t *p) { return (uint16_t)(p[0] | (p[1] << 8)); }
static inline void ft_put_u16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)(v & 0xff); p[1] = (uint8_t)(v >> 8); }
int32_t ft_decode_sm(uint16_t raw, int sign_bit);
uint16_t ft_encode_sm(int32_t v, int sign_bit);

#endif
