/* Thin client library for /dev/sts3215/arm. See include/sts3215.h. Licence: Apache-2.0. */
#include "sts3215.h"
#include <errno.h>
#include <fcntl.h>
#include <string.h>
#include <unistd.h>
#ifdef __QNX__
#include <devctl.h>
static int dc(int fd, int cmd, void *data, size_t len)
{
	int r = devctl(fd, cmd, data, len, NULL);
	if (r != EOK) {
		errno = r;
		return -1;
	}
	return 0;
}
#else
static int dc(int fd, int cmd, void *data, size_t len)
{
	(void)fd; (void)cmd; (void)data; (void)len;
	errno = ENOSYS;
	return -1;
}
#endif

int sts_open(void) { return open(STS_PATH_ARM, O_RDWR); }
int sts_close(int fd) { return close(fd); }

int sts_claim(int fd, uint32_t heartbeat_ms, uint32_t on_loss)
{
	struct sts_claim c = {heartbeat_ms, on_loss};
	return dc(fd, STS_DCMD_CLAIM, &c, sizeof c);
}
int sts_release(int fd) { return dc(fd, STS_DCMD_RELEASE, NULL, 0); }
int sts_heartbeat(int fd) { return dc(fd, STS_DCMD_HEARTBEAT, NULL, 0); }
int sts_torque(int fd, uint32_t mask, int on)
{
	struct sts_torque t = {mask, on ? 1u : 0u};
	return dc(fd, STS_DCMD_TORQUE, &t, sizeof t);
}
int sts_goals(int fd, const struct sts_goals *g)
{
	struct sts_goals c = *g;
	return dc(fd, STS_DCMD_GOALS, &c, sizeof c);
}
int sts_get_state(int fd, struct sts_state *out) { return dc(fd, STS_DCMD_STATE, out, sizeof *out); }
int sts_last_refusal(int fd, struct sts_refusal *out)
{
	memset(out, 0, sizeof *out);
	return dc(fd, STS_DCMD_LAST_REFUSAL, out, sizeof *out);
}
int sts_clear_fault(int fd, uint32_t mask)
{
	struct sts_mask m = {mask};
	return dc(fd, STS_DCMD_CLEAR_FAULT, &m, sizeof m);
}

static const char *const reasons[STS_R__COUNT] = {
	"NONE", "NOT_CONTROLLER", "GOAL_TORQUE_OFF", "GOAL_RANGE", "GOAL_STEP", "TURN_OFFSET", "JOINT_STALLED",
	"HEARTBEAT_LOST", "BUS_ERROR", "NOT_CALIBRATED", "BAD_ARG", "FORBIDDEN", "NOT_READY", "PRESENT_RANGE", "OVERLOAD"};
const char *sts_reason_name(uint32_t r) { return r < STS_R__COUNT ? reasons[r] : "UNKNOWN"; }

static const char *const names[STS_NJOINTS] = {"shoulder_pan", "shoulder_lift", "elbow_flex",
                                                "wrist_flex", "wrist_roll", "gripper"};
const char *sts_joint_name(int j) { return j >= 0 && j < STS_NJOINTS ? names[j] : "?"; }

double sts_ticks_to_deg(int32_t ticks, int32_t min, int32_t max)
{
	return (ticks - (min + max) / 2) * 360.0 / STS_TICKS_PER_TURN;
}
int32_t sts_deg_to_ticks(double deg, int32_t min, int32_t max)
{
	double t = deg * STS_TICKS_PER_TURN / 360.0;
	return (min + max) / 2 + (int32_t)(t >= 0 ? t + 0.5 : t - 0.5);
}
