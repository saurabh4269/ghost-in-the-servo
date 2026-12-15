/* See privdrop.h. */
#include "privdrop.h"
#include <errno.h>
#include <grp.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static int parse_id(const char *s, const char *end, unsigned *out)
{
	if (s == end || end - s > 9)
		return -1;
	unsigned long v = 0;
	for (const char *p = s; p < end; p++) {
		if (*p < '0' || *p > '9')
			return -1;
		v = v * 10 + (unsigned long)(*p - '0');
	}
	if (v == 0 || v > INT_MAX)
		return -1;
	*out = (unsigned)v;
	return 0;
}

int priv_parse(const char *spec, unsigned *uid, unsigned *gid)
{
	const char *colon = spec ? strchr(spec, ':') : NULL;
	if (!colon || parse_id(spec, colon, uid) || parse_id(colon + 1, colon + 1 + strlen(colon + 1), gid)) {
		errno = EINVAL;
		return -1;
	}
	return 0;
}

int priv_drop(unsigned uid, unsigned gid, char *err, size_t errlen)
{
	const char *step = "";
	if (geteuid() == 0) {
		step = "setgroups";
		if (setgroups(0, NULL) != 0)
			goto fail;
		step = "setgid";
		if (setgid((gid_t)gid) != 0)
			goto fail;
		step = "setuid";
		if (setuid((uid_t)uid) != 0)
			goto fail;
	} else if ((unsigned)getuid() != uid || (unsigned)geteuid() != uid || (unsigned)getgid() != gid) {
		errno = EPERM;
		step = "not root, cannot change ids";
		goto fail;
	}
	step = "verify ids";
	if ((unsigned)getuid() != uid || (unsigned)geteuid() != uid || (unsigned)getgid() != gid || (unsigned)getegid() != gid) {
		errno = EPERM;
		goto fail;
	}
	step = "verify root cannot be regained";
	if (setuid(0) == 0 || seteuid(0) == 0) {
		errno = EPERM;
		goto fail;
	}
	return 0;
fail:
	snprintf(err, errlen, "%s: %s", step, strerror(errno));
	return -1;
}
