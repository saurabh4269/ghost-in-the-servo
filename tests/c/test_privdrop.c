/* Host tests for the driver's -U uid:gid root drop (src/common/privdrop.c).
 * The real drop from root is exercised in QEMU (demo/run_qemu.py: "running as uid 99", kill by uid 100 refused). */
#include "../../src/common/privdrop.h"
#include <errno.h>
#include <stdio.h>
#include <unistd.h>
static int fails;
#define CHECK(c) do { if (!(c)) { printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); fails++; } } while (0)
int main(void)
{
	unsigned u = 7, g = 7;
	CHECK(priv_parse("99:99", &u, &g) == 0 && u == 99 && g == 99);
	CHECK(priv_parse("100:200", &u, &g) == 0 && u == 100 && g == 200);
	const char *bad[] = {"", "99", "99:", ":99", "0:99", "99:0", "0:0", "-1:5", "5:-1", "99:99x", "99x:99",
	                     " 99:99", "99: 99", "99:99:99", "4294967297:1", "abc:def", "+5:5", NULL};
	for (int i = 0; bad[i]; i++) {
		errno = 0;
		int r = priv_parse(bad[i], &u, &g);
		if (r != -1 || errno != EINVAL)
			printf("  accepted bad spec '%s'\n", bad[i]);
		CHECK(r == -1 && errno == EINVAL);
	}
	CHECK(priv_parse(NULL, &u, &g) == -1);
	char err[128];
	if (geteuid() != 0) {
		/* non-root: "dropping" to our own ids succeeds and proves root cannot be regained */
		CHECK(priv_drop((unsigned)getuid(), (unsigned)getgid(), err, sizeof err) == 0);
		/* any other uid is refused, with a reason */
		CHECK(priv_drop((unsigned)getuid() + 1, (unsigned)getgid(), err, sizeof err) == -1 && err[0]);
	} else {
		printf("  running as root: skipping drop checks (they are covered in QEMU)\n");
	}
	printf(fails ? "privdrop: %d FAILED\n" : "privdrop: all passed\n", fails);
	return fails != 0;
}
