/*
 * sts3215.h - client API of the /dev/sts3215 resource manager (QNX 8.0).
 *
 * The driver is the ONLY process that opens the Feetech STS3215 serial bus.
 * Clients talk to it through:
 *   /dev/sts3215/arm   devctl() API below (C clients) + a line-based text API
 *                      (write "torque on", "goal 1=2048 2=2100", read = status)
 *   /dev/sts3215/diag  read-only text: per-joint registers, counters, refusals
 *
 * Every refused command returns an errno AND records a reason code + text
 * that the same open file descriptor can fetch with STS_DCMD_LAST_REFUSAL.
 *
 * API version 1. Stable: fields are only ever appended; reason codes and
 * DCMD numbers never change meaning.
 * Licence: Apache-2.0.
 */
#ifndef STS3215_H
#define STS3215_H

#include <stdint.h>
#ifdef __QNX__
#include <devctl.h>
#else /* host builds of the client lib/tests */
#define _DCMD_MISC 0x0d
#define __DION(c, n) (((c) << 8) | (n))
#define __DIOF(c, n, t) ((2u << 30) | (sizeof(t) << 16) | ((c) << 8) | (n))
#define __DIOT(c, n, t) ((1u << 30) | (sizeof(t) << 16) | ((c) << 8) | (n))
#define __DIOTF(c, n, t) ((3u << 30) | (sizeof(t) << 16) | ((c) << 8) | (n))
#endif

#define STS_API_VERSION 1
#define STS_PATH_ARM "/dev/sts3215/arm"
#define STS_PATH_DIAG "/dev/sts3215/diag"
#define STS_NJOINTS 6
#define STS_TICKS_PER_TURN 4096
#define STS_ALL_JOINTS 0x3fu /* mask bit i = joint index i (servo ID i+1) */

/* Joint index -> SO-101 joint name (servo ID = index + 1). */
#define STS_J_SHOULDER_PAN 0
#define STS_J_SHOULDER_LIFT 1
#define STS_J_ELBOW_FLEX 2
#define STS_J_WRIST_FLEX 3
#define STS_J_WRIST_ROLL 4
#define STS_J_GRIPPER 5

/* Why a command was refused. errno class in brackets. */
enum sts_reason {
	STS_R_NONE = 0,
	STS_R_NOT_CONTROLLER = 1,   /* [EBUSY]  another client holds control of the arm */
	STS_R_GOAL_TORQUE_OFF = 2,  /* [EPERM]  goal while host intends torque OFF (lerobot #3585) */
	STS_R_GOAL_RANGE = 3,       /* [ERANGE] goal outside the calibrated [min,max] (lerobot #3585) */
	STS_R_GOAL_STEP = 4,        /* [ERANGE] |goal - present| above the joint's max_step */
	STS_R_TURN_OFFSET = 5,      /* [ESTALE] extended != present and could not be cleared (lerobot #5324) */
	STS_R_JOINT_STALLED = 6,    /* [EAGAIN] stall guard backed this joint off; STS_DCMD_CLEAR_FAULT first (lerobot #5372) */
	STS_R_HEARTBEAT_LOST = 7,   /* [ETIMEDOUT] controller missed its heartbeat; arm is holding; CLAIM again */
	STS_R_BUS_ERROR = 8,        /* [EIO]    servo did not answer / bad checksum / servo error bit */
	STS_R_NOT_CALIBRATED = 9,   /* [ENXIO]  servo EEPROM limits differ from the driver's calibration file */
	STS_R_BAD_ARG = 10,         /* [EINVAL] malformed request, unknown joint, empty mask */
	STS_R_FORBIDDEN = 11,       /* [EACCES] reserved: v1 has no raw register access, nothing returns it */
	STS_R_NOT_READY = 12,       /* [EAGAIN] bus bring-up not finished */
	STS_R_PRESENT_RANGE = 13,   /* [ERANGE] torque-on refused: joint rests outside [min,max]; the firmware
	                               would drive it to the clamped limit (lerobot #3585 Test A) */
	STS_R_OVERLOAD = 14,        /* [EIO]    goal to a joint whose servo cut its own torque (overload/overheat/power loss);
	                               torque on again to retry */
	STS_R__COUNT
};

/* Per-joint flags in sts_joint_state.flags */
#define STS_JF_TORQUE_ON 0x0001u     /* Torque_Enable reads 1 on the servo */
#define STS_JF_HOST_TORQUE 0x0002u   /* the driver's controller asked for torque ON */
#define STS_JF_TURN_OFFSET 0x0004u   /* last check: extended != present (hidden turn count) */
#define STS_JF_STALLED 0x0008u       /* stall guard fired; goals refused until CLEAR_FAULT */
#define STS_JF_OUT_OF_RANGE 0x0010u  /* present outside [min,max] */
#define STS_JF_BUS_ERROR 0x0020u     /* last transaction with this servo failed */
#define STS_JF_TORQUE_MISMATCH 0x0040u /* servo torque differs from host intent (e.g. #3585 auto-enable seen) */

struct sts_joint_state {
	uint8_t id;          /* servo bus ID (1..6) */
	uint8_t servo_error; /* last status-packet error byte */
	uint16_t flags;      /* STS_JF_* */
	int32_t present;     /* Present_Position, single-turn view (Phase bit 4 clear), ticks */
	int32_t extended;    /* multi-turn view (Phase bit 4 set) at the last check, ticks */
	int32_t goal;        /* last goal the driver wrote to the servo, ticks */
	int32_t min;         /* calibrated Min_Position_Limit */
	int32_t max;         /* calibrated Max_Position_Limit */
	int32_t load;        /* Present_Load, signed, 0..1000 = 0..100 % */
	int32_t velocity;    /* Present_Velocity, signed ticks/s */
	uint16_t voltage_dv; /* Present_Voltage, 0.1 V */
	uint16_t temp_c;     /* Present_Temperature, deg C */
	uint32_t stall_count;     /* times the stall guard fired on this joint */
	uint32_t offset_clears;   /* times the driver cleared a hidden turn count */
};

#define STS_BUS_READY 0x0001u       /* bring-up done, all joints answered */
#define STS_BUS_HOLDING 0x0002u     /* controller lost (closed/killed/heartbeat) -> holding */
#define STS_BUS_SIMULATED 0x0004u   /* bus is the STS3215 simulator, not hardware */

struct sts_state {
	uint32_t api_version;   /* STS_API_VERSION */
	uint32_t bus_flags;     /* STS_BUS_* */
	uint32_t seq;           /* increments every driver poll cycle */
	int32_t controller_pid; /* pid of the controlling client, 0 if none */
	uint32_t refusals[STS_R__COUNT]; /* refusals per reason since start */
	struct sts_joint_state j[STS_NJOINTS];
};

struct sts_claim {
	uint32_t heartbeat_ms; /* 0 = driver default (500). Range 20..5000. */
	uint32_t on_loss;      /* STS_LOSS_HOLD (default) or STS_LOSS_TORQUE_OFF */
};
#define STS_LOSS_HOLD 0       /* goal := present on every joint, torque stays on */
#define STS_LOSS_TORQUE_OFF 1 /* torque off on every joint (arm may fall!) */

struct sts_torque {
	uint32_t mask; /* joints affected */
	uint32_t on;   /* 1 = enable, 0 = disable */
};

struct sts_goals {
	uint32_t mask;              /* joints with a new goal */
	int32_t goal[STS_NJOINTS];  /* ticks, same frame as Present_Position */
};

struct sts_refusal {
	int32_t err;     /* errno that was returned */
	uint32_t reason; /* enum sts_reason */
	int32_t joint;   /* joint index, -1 if not joint specific */
	uint32_t count;  /* refusals seen on this fd so far */
	char text[160];  /* human readable, e.g. "joint 2 shoulder_lift: goal 228 outside [2045,3919]" */
};

struct sts_mask {
	uint32_t mask;
};

#define STS_DCMD_STATE __DIOF(_DCMD_MISC, 0x51, struct sts_state)
#define STS_DCMD_CLAIM __DIOT(_DCMD_MISC, 0x52, struct sts_claim)
#define STS_DCMD_RELEASE __DION(_DCMD_MISC, 0x53)
#define STS_DCMD_HEARTBEAT __DION(_DCMD_MISC, 0x54)
#define STS_DCMD_TORQUE __DIOT(_DCMD_MISC, 0x55, struct sts_torque)
#define STS_DCMD_GOALS __DIOT(_DCMD_MISC, 0x56, struct sts_goals)
#define STS_DCMD_LAST_REFUSAL __DIOF(_DCMD_MISC, 0x57, struct sts_refusal)
#define STS_DCMD_CLEAR_FAULT __DIOT(_DCMD_MISC, 0x58, struct sts_mask)

/* ---- thin client library (libsts3215client, src/client/sts_client.c) ---- */
#ifndef STS_NO_CLIENT_LIB
int sts_open(void);                         /* open STS_PATH_ARM read/write; -1 + errno */
int sts_close(int fd);
int sts_claim(int fd, uint32_t heartbeat_ms, uint32_t on_loss);
int sts_release(int fd);
int sts_heartbeat(int fd);
int sts_torque(int fd, uint32_t mask, int on);
int sts_goals(int fd, const struct sts_goals *g);
int sts_get_state(int fd, struct sts_state *out);
int sts_last_refusal(int fd, struct sts_refusal *out);
int sts_clear_fault(int fd, uint32_t mask);
const char *sts_reason_name(uint32_t reason);   /* "GOAL_TORQUE_OFF", ... */
const char *sts_joint_name(int joint);          /* "shoulder_lift", ... */
/* LeRobot-style degrees (use_degrees=True): 0 deg at the middle of [min,max]. */
double sts_ticks_to_deg(int32_t ticks, int32_t min, int32_t max);
int32_t sts_deg_to_ticks(double deg, int32_t min, int32_t max);
#endif

#endif /* STS3215_H */
