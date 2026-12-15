# Ghost in the Servo: how we built /dev/sts3215 (draft)

*A build diary for a QNX servo-bus driver, written with no robot on the desk. For the step-by-step version with
exercises, see [CODELAB.md](CODELAB.md). For what is simulated and what is untested on hardware, see the README's
"Known limitations" section.*

## The itch

People who build the SO-101 arm with LeRobot keep reporting the same kind of bug: the arm moves when nobody told
it to. Three of these reports have a clear firmware cause:

- **#5324:** turn a joint by hand past the encoder's wrap and the servo quietly counts a full turn. The next small
  goal sends it the long way round.
- **#3585:** with torque off, writing a goal position switches torque back on.
- **#5372:** a policy hangs mid-move and the servo keeps pushing into whatever it hit.

Every client library could fix these for itself. But a client that crashes fixes nothing, and the next client
someone writes will forget one of them. So we asked a different question: what if no client could reach the bus
at all, and one small process owned it and refused the three unsafe states for everyone?

On QNX that process is a resource manager, so the project became `/dev/sts3215`.

## Day plan: simulator first

We had no arm. So the first thing we wrote wasn't the driver. It was a **servo simulator** (`sim/`) that speaks
the Feetech v1 protocol on a TCP socket and models the three firmware behaviours from the issue threads: the
hidden turn count in RAM, torque switching on when a goal is written, and the joint pushing against an obstacle.
It also keeps ground truth (where each joint really is and whether it moved unasked), so a run can be **scored**
instead of eyeballed.

Then we wrote 22 issue-replay tests against it. Each one sends the raw bytes a LeRobot user would have sent and
checks that the simulator does the wrong thing those users saw. If the simulator couldn't reproduce the bug, a
driver that "fixes" it would prove nothing.

## The driver core, outside QNX

The rules live in `src/common/arm.c` and don't know about QNX. That let us build them on the Mac against the
simulator, in a host harness that runs each fault twice, once with no driver and once through the driver core:

- **Turn count:** at every torque-on, read the multi-turn view (the Phase bit 4 trick). If the turn count isn't
  zero, clear it before enabling torque, or refuse.
- **Goal re-enables torque:** a goal sent to a joint whose torque is off is refused, not forwarded.
- **Hung client:** a heartbeat. If the client that holds control goes quiet, every joint gets HOLD (goal = present
  position). If a joint keeps pushing above a load threshold, its torque is turned off.

The harness showed the bugs hitting the unguarded runs and not the guarded ones. Good enough to wrap it in QNX.

## Wrapping it in a resource manager

`src/resmgr/main.c` is a single-threaded iofunc/dispatch loop. A few QNX features did most of the work:

- **One path, every client.** `open("/dev/sts3215/arm")` plus `write()` of text lines for shell users, plus
  `devctl()` for programs (`include/sts3215.h`). Both end up in the same `arm.c` calls.
- **Client death is a message.** When a client is killed, its OCB is closed by the kernel and `close_ocb` runs.
  That is where control is released and HOLD goes out. No polling of PIDs.
- **A pulse timer on the same channel** drives the bus poll, so the poll and client requests never race. No locks.
- **Privilege drop.** The driver opens the serial port as root, attaches its paths, then drops to uid 99 (`-U`).
  The raw serial device stays root-only, so a client can't go around the driver.
- **slm restarts it.** If the driver itself dies, slm starts it again, and the new instance reads the servos'
  current torque state instead of assuming it.

## QEMU as the test bench

`demo/run_qemu.py` builds an x86_64 QNX image and boots it in QEMU. The guest's second serial port is the servo
bus, wired to the simulator over TCP. A third serial port carries the simulator's world view back for scoring.
Every run boots QNX, starts the driver under slm, plays the three faults with a misbehaving client, and checks the
simulator's ground truth at the end.

Getting there took some yak shaving:

- The image was missing shared libraries the tools needed (libm, libz, libslog2 and others). We added them one
  at a time from the loader errors.
- The world link read one byte at a time and overflowed; it now reads in chunks with a bigger buffer.
- The image uses toybox, whose `grep` doesn't support `\|`. The probe script uses a shell `case` instead.

## Bugs the tests found in our own driver

The useful part of the build was the driver bugs we caught in our own code:

1. **We caused #3585 ourselves.** Turning torque off right after a goal write could lose the race with the
   servo's next control tick, which switched torque back on. The driver now sends torque-off again shortly after
   any recent goal write.
2. **HOLD cancelled one-shot shell commands.** `echo "goal 1=2048" > /dev/sts3215/arm` closes the fd at once, and
   close meant HOLD, so the goal never happened. We found this while rehearsing the hardware bring-up checklist
   inside QNX. Now a one-shot write releases control without HOLD; explicit claims still get HOLD.
3. **Parser bugs from fuzzing.** A random-input fuzzer built with ASan and UBSan (`tests/c/fuzz_arm.c`) found:
   an unchecked cast that let `goal 2=4294969396` through as 2100, an undefined double-to-int conversion in
   `goaldeg`, and long lines being cut and the cut-off part executed. A devctl shorter than its struct was also
   decoded from stale bytes; it now gets EINVAL. A second, malformed-only mode (every line invalid, so the only right
   answer is EINVAL with nothing changed) found two more: `goaldeg 1=0x10` read as 16° because `strtod` takes hex,
   and a garbage line that took control of the arm before it was refused, locking everyone else out.
4. **Goals to a joint that stopped answering.** An edge-case test unplugged one joint mid-move. The driver still
   accepted goals for it. It now refuses goals to a joint whose last poll failed (`BUS_ERROR`), until it answers
   again.

## What we chose not to do

- **secpol.** We tried to run the driver under a QNX security policy and spent seven boots on it without getting
  a working policy. We parked it with notes (`qemu/SECPOL-NOTES.md`). Uid separation is in; secpol is not.
- **Timing claims.** We don't publish QNX timing measurements. The results only count events: unsafe moves,
  refusals, restarts.
- **Hardware claims.** Everything above ran against a simulator. [HARDWARE-BRINGUP.md](../HARDWARE-BRINGUP.md)
  is the checklist for the first real arm: the command, the expected output and a pass line for each step.

## If you build something like this

- Write the simulator and the bug reproductions before the fix. A fix you can't score is a guess.
- Keep the rules out of the OS glue. We tested `arm.c` on a laptop in seconds and only booted QNX to test what is
  QNX-specific.
- Let the kernel tell you about client death. `close_ocb` is the most useful callback in the driver.
- Rehearse the hardware checklist against the simulator. Ours found a real bug before any arm was plugged in.
