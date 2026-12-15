/* sts_world: send one JSON command to the STS3215 simulator's world port and print the reply.
 * usage: sts_world [-w /dev/ser3] '{"cmd":"truth"}'      (simulation only) */
#include "worldlink.h"
int main(int argc, char **argv)
{
	const char *dev = "/dev/ser3";
	int i = 1;
	if (argc > 2 && !strcmp(argv[1], "-w")) {
		dev = argv[2];
		i = 3;
	}
	if (i >= argc) {
		fprintf(stderr, "usage: sts_world [-w dev] '<json>'\n");
		return 2;
	}
	int fd = world_open(dev);
	if (fd < 0) {
		perror(dev);
		return 1;
	}
	static char resp[65536];
	if (world_cmd(fd, argv[i], resp, sizeof resp) != 0) {
		perror("world");
		return 1;
	}
	puts(resp);
	return 0;
}
