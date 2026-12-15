/* Permanent root drop for the driver (-U uid:gid). Portable POSIX; unit-tested on the host. */
#ifndef PRIVDROP_H
#define PRIVDROP_H
#include <stddef.h>
/* Strict "uid:gid" parse: decimal only, both > 0 (never root or the root group), no trailing text.
 * Returns 0 or -1 (errno EINVAL). */
int priv_parse(const char *spec, unsigned *uid, unsigned *gid);
/* Drop to uid:gid for good, then verify: real/effective ids match and setuid(0) is refused.
 * Returns 0, or -1 with a message in err. A non-root caller may only "drop" to its own ids. */
int priv_drop(unsigned uid, unsigned gid, char *err, size_t errlen);
#endif
