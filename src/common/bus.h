/* Half-duplex Feetech bus transport over a file descriptor (QNX serial device or,
 * for host-side tests, a TCP socket to the simulator). Single-threaded use only. */
#ifndef BUS_H
#define BUS_H
#include "feetech.h"
#include <stdint.h>

struct bus {
	int fd;
	int timeout_ms;   /* per status packet */
	int discard_echo; /* adapter echoes TX bytes (some 1-wire adapters do) */
	uint32_t tx_pkts, rx_pkts, timeouts, bad_checksums, servo_errors;
	uint8_t rxbuf[1024];
	size_t rxlen;
};

int bus_open_serial(struct bus *b, const char *path, int baud);
int bus_open_tcp(struct bus *b, const char *host, int port); /* host builds only */
void bus_close(struct bus *b);

/* All return 0 on success, -1 on timeout / I/O error / bad packet.
 * *err (if non-NULL) gets the servo's status error byte. */
int bus_ping(struct bus *b, uint8_t id, uint8_t *err);
int bus_read(struct bus *b, uint8_t id, uint8_t addr, uint8_t len, uint8_t *out, uint8_t *err);
int bus_write(struct bus *b, uint8_t id, uint8_t addr, const uint8_t *data, uint8_t len, uint8_t *err);
int bus_write_u8(struct bus *b, uint8_t id, uint8_t addr, uint8_t v);
int bus_write_u16(struct bus *b, uint8_t id, uint8_t addr, uint16_t v);
int bus_read_u8(struct bus *b, uint8_t id, uint8_t addr, uint8_t *v);
int bus_read_u16(struct bus *b, uint8_t id, uint8_t addr, uint16_t *v);
int bus_reset(struct bus *b, uint8_t id); /* instruction 0x0A */
/* Sync read: out gets nids*len bytes. ok_mask bit i set if servo ids[i] answered.
 * Returns number of servos that answered. */
int bus_sync_read(struct bus *b, uint8_t addr, uint8_t len, const uint8_t *ids, int nids, uint8_t *out,
                  uint32_t *ok_mask);
int bus_sync_write(struct bus *b, uint8_t addr, uint8_t len, const uint8_t *ids, int nids, const uint8_t *data);

#endif
