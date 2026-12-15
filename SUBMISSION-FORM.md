# Devpost submission form: draft text for Ghost in the Servo

Paste-ready text for each field. Every number here is in `results/` or `sim/REPLAY-REPORT.txt`. No QNX timing or
performance figures (SDP licence §4.6(i)). Fill in `<repo URL>` and `<YouTube URL>` when they exist.

## Project name
Ghost in the Servo

## Elevator pitch (max 200 characters)
A QNX driver that is the only way to reach a robot arm's servo bus, and refuses three unsafe states LeRobot users
have documented, even when the program driving the arm hangs or dies.

## Category
Low-level Software

## Built with
QNX SDP 8.0 · qcc · C · QNX resource manager framework (iofunc, dispatch, devctl) · slm · mkifs · QEMU x86_64 ·
Python (bus simulator, scoring, film) · Feetech STS3215 protocol v1

## Platform (QNX version, target, toolchain)
QNX SDP 8.0. Target: x86_64 in QEMU (the submitted target). Toolchain: qcc (`-Vgcc_ntox86_64`).
Also builds for aarch64le (`-Vgcc_ntoaarch64le`) for a Raspberry Pi 5 driving an SO-101 arm. The hardware
bring-up checklist (`HARDWARE-BRINGUP.md`) is written but has not been run.

## Links
- Repo: `<repo URL>` (Apache-2.0)
- Video: `<YouTube URL>` (1:48)
- Codelab: `docs/CODELAB.md` in the repo

## About the project

### Inspiration
The SO-101 is the arm many people start robot learning with. It has six Feetech STS3215 servos on one serial bus.
Today every program that moves it (a policy runner, teleop, calibration) opens that bus itself. So each program
has to know every firmware trap, and when it crashes, its safety checks crash with it. LeRobot users have
documented three such traps, with measurements:
- **#5324:** a joint pushed by hand through the encoder wrap keeps a hidden turn count, so a goal 4 ticks away
  runs the long way round.
- **#3585:** with torque off, writing a goal silently switches torque back on.
- **#5372:** an open-loop policy pushes a joint into an obstacle and keeps it there (a jammed wrist above 90 % load
  for 13.4 of 30 s).

### What it does
`/dev/sts3215` is a QNX resource manager that owns the servo bus. Programs talk to `/dev/sts3215/arm` (devctl or
plain text lines) and can't open the bus themselves. The driver:
- reads both views of every joint before torque-on and clears a hidden turn count itself (#5324);
- refuses goals while the host wants torque off, and goals outside the calibrated limits (#3585);
- puts the arm in HOLD when the controlling program stops sending heartbeats or its fd closes, and backs a stalled
  joint off about 2° if the program stays alive and keeps pushing (#5372).

Every refusal comes back as an errno plus a reason code and readable text. The driver runs as an unprivileged
user, and `slm` restarts it if it dies; on restart it adopts the servos' torque state instead of dropping the arm.

### How we built it
- **The driver:** portable C rules (`src/common/arm.c`) inside a single-threaded QNX resource manager. Client
  messages and the bus poll (a timer pulse) are handled by one dispatch loop, so the rules always see one
  consistent state.
- **Death detection:** a killed client's fd is closed by the kernel, and `close_ocb` applies HOLD. A stopped or hung
  client is caught by its missed heartbeat.
- **Privileges:** the bus device is root-only. The driver opens it, attaches its paths, then drops to uid 99.
- **Testing without the arm:**
  - We wrote a Feetech STS3215 bus simulator and checked it against the issue authors' own hardware readings.
    For example, after the #5324 hand move it reads (2547, 6643); the issue reported (2548, 6644).
  - QEMU's second serial port connects QNX to the simulator, so inside QNX the bus is an ordinary serial device.
  - Each fault runs twice from the same seed: once with a client that replays LeRobot's calls on the raw bus, once
    through the driver.
  - The host scores both runs from the simulator's ground truth, so the driver never grades itself.

### Results (QNX 8.0 x86_64 in QEMU, 3 trials per scenario)

| Scenario | Client owns the bus | Through /dev/sts3215 |
|---|---|---|
| hidden turn count #5324 | unsafe 3/3 | unsafe 0/3 |
| goal re-enables torque #3585 | unsafe 3/3 | unsafe 0/3 |
| stalled joint, policy stopped #5372 | unsafe 3/3 | unsafe 0/3 |
| stalled joint, policy still pushing #5372 | unsafe 3/3 | unsafe 0/3 |
| normal moves | goals reached 3/3 | goals reached 3/3 |

In the same image:
- an ordinary client (uid 100) is denied the raw bus and can't kill the driver;
- SIGKILLing the driver under slm restarts it with the arm still held (0 ticks of motion).

### Challenges we ran into
- **Our own HOLD re-enabled torque.** A goal write takes effect on the firmware's next control tick, and that tick
  sets torque on: the #3585 mechanism, self-inflicted. The driver now re-sends torque-off after a recent goal.
- **A one-shot `echo goal … > /dev/sts3215/arm` was cancelled by HOLD when its own fd closed.** Running the hardware
  checklist's commands inside QNX against the simulator found this. One-shot lines now release without HOLD.
- **A claim that no run backed.** We first credited the stall guard for catching a frozen policy, but the runs
  showed HOLD fires first. We added a scenario where the policy stays alive and keeps pushing, which is the case
  the stall guard actually handles.
- **Fuzzing found what review missed.** A sanitizer-built fuzzer turned up three parser bugs: `goal 2=4294969396`
  accepted as 2100, undefined behaviour on huge angles, and long lines cut short and then executed. Review then found
  a devctl shorter than its struct being decoded from stale buffer bytes. A malformed-only fuzz mode then found two
  more: hex degrees accepted, and a garbage line taking control before being refused. All six are fixed and tested.
- **secpol.** The policy compiles, but seven boots didn't bring it up enforcing; each one is logged. It is not
  claimed.

### Accomplishments that we're proud of
- The simulator is tuned to the issue authors' measurements, not to our driver.
- Every result in the film and the README comes from a committed run that anyone can replay.

### What we learned
In QNX, a driver is just a process that owns a path. That makes "only one process may touch the bus, and it
outlives its clients" a short, ordinary program instead of a kernel module.

### What's next
- Run `HARDWARE-BRINGUP.md` on a Pi 5 with a real SO-101.
- Get secpol enforcing, so root clients are confined too.
- Offer the driver as the safety layer under LeRobot's Feetech backend.

## What is real and what is simulated (put this in the description and keep it)
- **Real:** the driver, built with qcc and running in QNX 8.0 x86_64 under QEMU. The QNX image (mkifs), slm
  supervision, the uid drop and the permission checks. Every guest log in `results/`.
- **Simulated:** the arm and its six servos, by `sim/sts3215_sim.py`, which speaks the real protocol over QEMU's
  serial port. In QEMU the bus runs at 115200 baud; the real SO-101 bus is 1 Mbps. Obstacles and hand moves are
  injected into the simulator over a third serial port.
- **Not LeRobot itself:** the "stock" side replays LeRobot's call sequence (enable torque, sync read, sync write) on
  the raw bus.
- **Film:**
  - All footage is the project's own `ui/v2` arcade page replaying the committed QEMU run, captured headlessly.
  - The arm sprites are pixelated MuJoCo renders of the SO-101 model, posed from the simulator's ground-truth traces.
  - Console lines are copied character for character from the committed guest logs; lines are omitted, never edited.
  - Levels 1–2 play at half speed (the footer says so); Levels 3–4 play in real time. Some frames are held or looped.
  - "You at the bench" is a dramatisation of the situation in LeRobot #5324.
  - Voice: AI text-to-speech (ElevenLabs). Music and sound effects: generated with ElevenLabs.
  - Every frame's footer says "QNX 8.0 · QEMU · SIMULATED SERVO BUS".
  - Full list, claim by claim with sources: `film/v2/AUDIT.md`.

## QNX features used
- Resource manager framework: `resmgr_attach` for `/dev/sts3215/arm` and `/dev/sts3215/diag`, `iofunc_*`
  defaults, a custom OCB per open, and `io_close_ocb` for client-death detection.
- `devctl()` command set with structured replies (`include/sts3215.h`), plus a text interface on the same path.
- Dispatch loop with `pulse_attach` and `timer_create` (`SIGEV_PULSE`) for the bus poll; no locks needed.
- `slm` (System Launch and Monitor) for supervision and restart.
- `devc-ser8250` serial drivers in QEMU; on the Pi, `devc-serusb` (CDC-ACM) is the plan (not yet run on hardware).
- An mkifs boot image (`qemu/image.build.in`).
- Permissions and uids: the bus is mode 0600, and the driver drops to uid 99 after start-up.
- secpol is drafted (`qemu/secpol.txt`) but not enabled.
