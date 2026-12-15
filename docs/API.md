# /dev/sts3215 client API

Owner: sts3215 thread. **Status: v1, implemented and running in QEMU (QNX 8.0 x86_64) against the bus simulator, 2026-12-15. Stable from here on**: fields are only appended, codes never change meaning. Change requests go in `shared/REQUESTS.md`.

Canonical header: `projects/sts3215/include/sts3215.h` (copy it, or add `-I../sts3215/include`). Client library: `projects/sts3215/src/client/sts_client.c` (one file, no deps; link it in).

## Model

- `sts3215` (the resource manager) is the **only** process that opens the servo serial port (`/dev/serusb1` on the Pi 5 via devc-serusb, `/dev/ser2` in QEMU). Other processes cannot open it (device mode 0600, the driver drops to uid 99 after opening it, clients run as other uids; verified in QEMU). secpol is not enabled, so a root client could still reach the bus.
- It registers two paths:
  - `/dev/sts3215/arm`: commands (devctl for C, line-based text for shell/Python) and status.
  - `/dev/sts3215/diag`: read-only text dump of every joint's registers, counters and recent refusals. Opening it for writing fails with `EACCES`, and so does any devctl on it other than `STS_DCMD_STATE`.
- **One controller at a time.** A client becomes the controller with `CLAIM`; anyone can read state. A second `CLAIM` gets `EBUSY` while the first holds it.
- **Controller loss is handled by the driver, not the client.** If the controller closes its fd, is killed (kernel closes its fds), or misses its heartbeat (e.g. SIGSTOP, hung policy), the driver applies `on_loss` (default HOLD: goal := present on every joint, torque stays on so the arm does not fall). Later commands from that fd get `ETIMEDOUT` until it `CLAIM`s again.
- **The stall guard runs inside the driver** on every poll, controller or not: if a joint's |Present_Load| stays above its stall threshold for its stall time, the driver backs that joint off by `backoff` ticks (default 23 ticks ≈ 2°) away from the push, holds it there, and flags it STALLED. Goals for that joint are refused (`EAGAIN`) until `CLEAR_FAULT`. (Credit: bluvtx09's `so101_follower_guarded` does this in the policy process; ours survives the client dying.)
- Units: positions are raw ticks in the servo's homed frame (what `Present_Position` returns, 4096 per turn). Helpers convert to LeRobot-style degrees (0° at the middle of [min,max]). Joint index i = servo ID i+1: 0 shoulder_pan, 1 shoulder_lift, 2 elbow_flex, 3 wrist_flex, 4 wrist_roll, 5 gripper.

## The three refusals (what clients will see)

| Rule | Source | Trigger | errno | reason |
|---|---|---|---|---|
| Torque-enable needs extended == present on every joint in the mask. The driver first tries to clear a hidden turn count itself (torque off, Lock=1, Operating_Mode velocity→position); refuses only if that fails. | lerobot #5324 | `TORQUE on` | `ESTALE` | `TURN_OFFSET` |
| No goal while the host intends torque OFF (the firmware would silently re-enable torque on the next PID tick). | lerobot #3585 | `GOALS` on a joint whose torque is off | `EPERM` | `GOAL_TORQUE_OFF` |
| No goal outside the calibrated [min,max] (the firmware would clamp it and drive to a target nobody asked for). | lerobot #3585 | `GOALS` | `ERANGE` | `GOAL_RANGE` |
| Torque-enable refused while the joint rests outside [min,max] (enabling would drive it to the clamped edge, #3585 Test A). Move it back by hand first. | lerobot #3585 | `TORQUE on` | `ERANGE` | `PRESENT_RANGE` |
| Stalled joint is backed off and held, even when the client is stopped or dead. | lerobot #5372 | load above threshold | `EAGAIN` on later goals | `JOINT_STALLED` |

Torque-on also re-reads each servo's Min/Max_Position_Limit. With `strict_limits=1` in the driver config, a mismatch with the calibration refuses torque-on (`ENXIO NOT_CALIBRATED`); otherwise the new limits are adopted and logged.

Other refusals: `EBUSY NOT_CONTROLLER`, `ERANGE GOAL_STEP` (|goal−present| > per-joint max_step, default 400 ticks ≈ 35°; set in the driver config), `ETIMEDOUT HEARTBEAT_LOST`, `EIO BUS_ERROR` (servo did not answer; also returned for a goal to a joint whose last poll failed, until it answers again), `ENXIO NOT_CALIBRATED`, `EINVAL BAD_ARG`, `EAGAIN NOT_READY`, `EIO OVERLOAD` (the servo dropped torque by itself, from overload or overheat protection or a power loss, while the host wanted it on: goals for that joint are refused and never sent, because a goal write would switch torque back on in firmware, until the host's next torque command on it; `torque on` retries). `EACCES FORBIDDEN` is reserved: v1 has no raw register access, so nothing returns it.

A refused `GOALS` call is all-or-nothing: if any joint in the mask is refused, no goal is written.

## C API (devctl)

```c
#include "sts3215.h"
int fd = sts_open();                              // open("/dev/sts3215/arm", O_RDWR)
sts_claim(fd, 200 /*heartbeat ms; 0 = default 500*/, STS_LOSS_HOLD);
if (sts_torque(fd, STS_ALL_JOINTS, 1) == -1) {   // -1 + errno on refusal
    struct sts_refusal r; sts_last_refusal(fd, &r);
    printf("refused: %s (%s)\n", sts_reason_name(r.reason), r.text);
}
struct sts_goals g = { .mask = 1u << STS_J_WRIST_FLEX };
g.goal[STS_J_WRIST_FLEX] = 2100;
sts_goals(fd, &g);
sts_heartbeat(fd);                                // at least every heartbeat_ms (any accepted command also counts)
struct sts_state s; sts_get_state(fd, &s);        // s.j[i].present / extended / load / flags
sts_release(fd); sts_close(fd);
```

| DCMD | Data | Who | Notes |
|---|---|---|---|
| `STS_DCMD_STATE` | out `struct sts_state` | anyone | snapshot from the driver's last poll |
| `STS_DCMD_CLAIM` | in `struct sts_claim {heartbeat_ms, on_loss}` | anyone | becomes controller or `EBUSY` |
| `STS_DCMD_RELEASE` | none | controller | applies `on_loss`; from a client that isn't the controller it does nothing |
| `STS_DCMD_HEARTBEAT` | none | controller | |
| `STS_DCMD_TORQUE` | in `struct sts_torque {mask, on}` | controller | no safety rule refuses torque-off (only the ownership checks and an empty mask); torque-off clears STALLED and OVERLOAD on those joints |
| `STS_DCMD_GOALS` | in `struct sts_goals {mask, goal[6]}` | controller | sync-write to the bus |
| `STS_DCMD_LAST_REFUSAL` | out `struct sts_refusal {err, reason, joint, count, text[160]}` | anyone | per fd |
| `STS_DCMD_CLEAR_FAULT` | in `struct sts_mask {mask}` | controller | clears STALLED (the joint keeps holding where the guard left it) |

The full structs, flags (`STS_JF_*`, `STS_BUS_*`) and reason enum are in the header.

A devctl must carry the whole struct: `nbytes` smaller than the struct (in or out) fails with `EINVAL`, and an
unknown dcmd fails with `ENOTTY` (the driver answers ENOSYS; `devctl()` reports it as ENOTTY). Pass `sizeof(struct ...)`, as `sts_client.c` does.

## Text API (shell, Python on QNX)

Each `write()` is one line; a refused line fails the `write()` with the errno above. One `open()` = one client.
An explicit claim (`claim ...` here, or `STS_DCMD_CLAIM`) ends when the fd closes, and its on_loss applies (HOLD by
default). A line written with no claim while nobody is controller is a **one-shot**: it takes control for that fd,
passes the same rules, and when the fd closes control is released *without* HOLD, so the move it asked for
finishes (the stall guard and torque checks keep running). Found in the hardware-checklist rehearsal: with HOLD,
`echo "goaldeg 1=5" > /dev/sts3215/arm` was cancelled by its own close.

```
claim [heartbeat_ms] [hold|off]     heartbeat 0 = off for text clients (shell one-shots)
release
hb
torque on|off [all|j1,j2,...]       joints are 1-based servo IDs or names
goal 2=2100 4=1980                  ticks; or shoulder_lift=2100
goaldeg 2=10.5                      LeRobot degrees
clear [all|j...]
```

Numbers must be whole tokens in range: ticks are integers within int32, degrees are plain decimals within
-360..360 (no hex, `inf` or `nan`), `heartbeat_ms` is 0 or 20..5000, and the claim's second word is `hold` or `off`.
A joint list must name at least one joint, and no command takes extra words. Anything else (`2=2100abc`,
`2=4294969396`, `goaldeg 1=1e9`, `goaldeg 1=0x10`, `torque on ,`, `claim 500 hold x`) is refused with
`EINVAL BAD_ARG`; nothing is sent, and a malformed line never takes control (the shell's implicit one-shot claim
happens only after the whole line has parsed). A line is at most 511 bytes;
a longer `write()` fails with `E2BIG` and none of it runs. These rules came out of fuzzing the parser
(`tests/c/fuzz_arm.c`).

`read()` on `/dev/sts3215/arm` returns one status block:

```
sts3215 api=1 ready=1 holding=0 simulated=1 controller=1234 seq=5812
j id name           present extended  goal   min   max  load torque host flags
1  1 shoulder_pan      2050     2050  2050   900  3200     0      0    0 -
...
last_refusal: EPERM GOAL_TORQUE_OFF joint 2 shoulder_lift: torque is off by host intent; goal 244 would re-enable it in firmware (lerobot #3585)
this_fd_refusal: ...            (only if this fd had a refusal)
```
The `j` column is 1-based (= servo ID). Columns may be appended at the end of a row; parse by position from the left.

Shell example: `echo "torque on all" > /dev/sts3215/arm` (one-shot; works only when no other client is controller).

## Guarantees and non-guarantees

- Guaranteed: every byte on the servo bus comes from the driver; every refusal is counted (`/dev/sts3215/diag`, `sts_state.refusals[]`); controller death or a stall never needs the client's cooperation.
- The driver runs as an unprivileged uid (99 in the QEMU image) after opening the bus and attaching its paths, and `slm` restarts it if it dies. A restarted driver adopts torque that is already on and holds position, so clients should expect `ETIMEDOUT HEARTBEAT_LOST` or `EBADF`-style errors on old fds after a restart and simply re-open and CLAIM.
- devctl clients always run with a heartbeat (`heartbeat_ms` 0 means the default 500 ms). Only text clients may turn it off with `claim 0`.
- The driver never sends a torque-off right after a goal write without re-sending it a few firmware ticks later. A goal write takes effect on the firmware's next PID tick, and that tick sets Torque_Enable=1 (#3585).
- Step limit: a goal may move at most `max_step` ticks (config) from present. For the gripper the step is measured
  from the previous goal instead (`step_ref=goal`): a gripper closing on an object stops on it while its goal goes
  on to "closed", so present lags by design (Sleeper Agent saw `ERANGE GOAL_STEP` on grasps). Squeeze force is
  bounded by the servo's torque limit, not by the step check.
- Not guaranteed: collision avoidance, workspace limits beyond per-joint [min,max], anything about timing (we publish no timing numbers). Rate: the driver accepts goals as fast as clients send them and writes the newest; it does not queue.
