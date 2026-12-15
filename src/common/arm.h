/* Driver core: owns the bus, keeps shadow state, enforces the safety rules.
 * Portable C (QNX resource manager on target; plain process for host tests).
 * Single-threaded: the caller serialises arm_* calls. */
#ifndef ARM_H
#define ARM_H
#include "../../include/sts3215.h"
#include "bus.h"

#define STS_R_PRESENT_RANGE_TEXT "present outside calibrated range"

struct joint_cfg {
	uint8_t id;
	char name[16];
	int32_t min, max;     /* calibrated limits; -1 = adopt the servo's EEPROM values */
	int32_t max_step;     /* max step per command, ticks (0 = no limit), measured from step_ref */
	int step_from_goal;   /* 0: step = |goal - present|; 1: step = |goal - previous goal| (grippers: the jaw stops
	                       * on the object while the goal goes to "closed", so present lags by design) */
	int32_t stall_load;   /* |Present_Load| at or above this counts as stalled (0..1000) */
	int32_t stall_ms;     /* continuous time above stall_load before backing off */
	int32_t backoff;      /* ticks to back off (23 ~= 2 deg) */
};

enum clear_method { CLEAR_MODE_ROUNDTRIP = 0, CLEAR_RESET_INSTR = 1 };

struct arm_cfg {
	struct joint_cfg j[STS_NJOINTS];
	int njoints;
	int poll_ms;
	int default_heartbeat_ms;
	int mode_dwell_ms;       /* time spent in velocity mode during a turn-count clear */
	enum clear_method clear; /* first method tried; the other is the fallback */
	int simulated;           /* bus is the simulator (shown in status) */
	int strict_limits;       /* refuse torque if servo EEPROM limits != config */
};

struct arm {
	struct bus *bus;
	struct arm_cfg cfg;
	struct sts_state st;       /* public snapshot */
	int host_torque[STS_NJOINTS];
	int32_t goal[STS_NJOINTS];
	long long stall_since[STS_NJOINTS];
	int stall_backoffs[STS_NJOINTS];
	int self_cut[STS_NJOINTS]; /* the servo dropped torque by itself; cleared by the host's next torque command */
	int32_t phase[STS_NJOINTS];
	int ready;
	/* controller */
	uint32_t ctrl_gen;        /* generation of the current claim, 0 = none */
	uint32_t next_gen;
	int ctrl_pid;
	int hb_ms;
	int on_loss;
	int last_repeats;         /* identical refusals since the last one logged (counted, not logged) */
	int ctrl_oneshot;         /* claim made implicitly by one text line: no HOLD when its fd closes */
	long long last_hb;
	long long last_goal_write_ms; /* monotonic ms of the last Goal_Position write */
	uint32_t torque_off_resends;
	/* last refusal (global, for the text status) */
	struct sts_refusal last;
	uint32_t torque_mismatch_fixes;
	uint32_t overload_trips;
	uint32_t holds_applied;
	void (*log)(const char *line);
};

void arm_default_cfg(struct arm_cfg *c);
int arm_load_cfg(struct arm_cfg *c, const char *path); /* 0 ok, -1 error (message logged) */

/* Bring-up: ping, read limits/phase/torque, set Lock=1, adopt existing torque state. 0 ok. */
int arm_init(struct arm *a, struct bus *bus, const struct arm_cfg *cfg, void (*log)(const char *));
void arm_poll(struct arm *a, long long now_ms);

/* Controller management. Return 0 or an errno; *r filled on refusal. */
int arm_claim(struct arm *a, uint32_t *gen, int pid, const struct sts_claim *c, long long now, struct sts_refusal *r);
int arm_release(struct arm *a, uint32_t gen);  /* applies on_loss; 0 */
int arm_owner_check(struct arm *a, uint32_t gen, struct sts_refusal *r);
void arm_heartbeat(struct arm *a, uint32_t gen, long long now);
void arm_client_gone(struct arm *a, uint32_t gen); /* fd closed (incl. process death) */

int arm_torque(struct arm *a, uint32_t gen, const struct sts_torque *t, long long now, struct sts_refusal *r);
int arm_goals(struct arm *a, uint32_t gen, const struct sts_goals *g, long long now, struct sts_refusal *r);
int arm_clear_fault(struct arm *a, uint32_t gen, uint32_t mask, long long now, struct sts_refusal *r);

/* Diagnostics helpers */
int arm_check_turn_offset(struct arm *a, int j, int32_t *present, int32_t *extended); /* 1 mismatch, 0 ok, -1 bus */
int arm_format_status(struct arm *a, char *buf, int cap);
int arm_format_diag(struct arm *a, char *buf, int cap);
/* Size rules for a devctl message, shared by the resource manager and the host tests. nbytes: the data size the
 * client declared; in_avail: payload bytes actually received (msglen minus the header); reply_cap: payload bytes a
 * reply can carry (msg_max_size minus the header). Returns 0, EINVAL (payload or reply buffer too small) or ENOSYS
 * (unknown command; QNX's devctl() reports it to the caller as ENOTTY). */
int arm_devctl_size_check(unsigned dcmd, size_t nbytes, size_t in_avail, size_t reply_cap);
int arm_claim_devctl(struct arm *a, uint32_t *gen, int pid, const struct sts_claim *c, long long now,
                     struct sts_refusal *r); /* STS_DCMD_CLAIM: heartbeat always on */
int arm_text_command(struct arm *a, uint32_t *gen, int pid, const char *line, long long now, struct sts_refusal *r);

const char *arm_reason_name(uint32_t reason);
const char *arm_errno_name(int err);

#endif
