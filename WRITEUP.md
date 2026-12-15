# Ghost in the Servo: /dev/sts3215, a QNX driver that refuses unsafe servo states

**Category:** Low-level Software · **Target:** QNX 8.0, x86_64, running in QEMU, built with `qcc`
(`-Vgcc_ntox86_64`) · **Also builds for:** aarch64le (`-Vgcc_ntoaarch64le`), for a Raspberry Pi 5 + SO-101 arm.
The hardware bring-up checklist is ready; it has not been run on hardware yet.
**Licence:** Apache-2.0.

## The problem
The SO-101 robot arm (LeRobot) has six Feetech STS3215 servos on one half-duplex serial bus. Every program that
uses the arm (policy runner, teleop, calibration) opens that bus itself. So each one has to know every firmware
trap, and its safety checks die with it. LeRobot users have documented three ways the servos move when nobody
asked them to:

| Issue | What happens |
|---|---|
| [lerobot #5324](https://github.com/huggingface/lerobot/issues/5324) | Move a joint by hand through the encoder's 0/4095 wrap, and the servo keeps a hidden 4096-tick turn count. Present_Position reads 1971 while the position loop works on 6067. A goal 4 ticks away makes the motor run the long way round. |
| [lerobot #3585](https://github.com/huggingface/lerobot/issues/3585) | With torque off, writing Goal_Position makes the firmware switch torque back on and drive to a clamped target. In Test A the joint moved about 75° with torque "off". |
| [lerobot #5372](https://github.com/huggingface/lerobot/issues/5372) | A policy running open-loop action chunks pushes a joint into an obstacle. bluvtx09 measured a jammed wrist_roll above 90 % load for 13.4 of 30 s. A guard inside the policy process dies with that process. |

## What we built
`/dev/sts3215` is a QNX resource manager and the only process that may open the servo bus. Clients use
`/dev/sts3215/arm` (`devctl()` or text lines) and never touch the bus. In the driver:
- **#5324:** before any torque-on, it reads each joint in both views (Phase bit 4) and clears a hidden turn count
  itself (operating-mode round trip with Lock=1; RESET 0x0A as a fallback). If the count won't clear, torque-on is
  refused (`ESTALE TURN_OFFSET`).
- **#3585:** it refuses goals while the host wants torque off (`EPERM GOAL_TORQUE_OFF`), goals outside the
  calibrated limits (`ERANGE GOAL_RANGE`), and torque-on while a joint rests outside its limits
  (`ERANGE PRESENT_RANGE`). Any torque the host didn't ask for is turned off again.
- **#5372:**
  - If the controlling client stops, hangs or dies, the missed heartbeat or the closed fd puts the arm in HOLD
    (goal := present).
  - If the client stays alive and keeps pushing, the stall guard backs the joint off 23 ticks (about 2°) and
    refuses that client's goals (`EAGAIN JOINT_STALLED`) until `CLEAR_FAULT`.
  - Neither of these depends on the client.
- **Bus privacy and supervision:**
  - The bus device is root-only (mode 0600). The driver opens it, attaches its paths, then drops to uid 99.
  - Clients run as uid 100, so they can neither open the bus nor signal the driver.
  - `slm` restarts the driver if it dies. On restart the driver reads the servos' torque state and keeps torque on
    (holding the current position) instead of dropping the arm.

The rules live in portable C (`src/common/arm.c`). The QNX resource manager (`src/resmgr/main.c`) is a single
dispatch loop with a timer pulse for the bus poll. The client API (`include/sts3215.h`,
`shared/interfaces/sts3215-api.md`) is also used by our Sleeper Agent project, whose arbiter is the arm's only
controller.

## How it was tested without hardware
- **A bus simulator, checked against the issues, not against the driver.** `sim/sts3215_sim.py` speaks Feetech
  protocol v1 over TCP; QEMU's second serial port connects to it, so inside QNX the bus is just `/dev/ser2`.
  It models the multi-turn tracker, the Phase bit 4 view, RESET, the mode round trip, the goal-write torque
  re-enable, limit clamping, load and stall, and Register 48 resetting on power loss.
  `sim/test_issue_replay.py` (22 tests) replays the exact sequences from the issues. Simulator next to the
  issue authors' hardware readings (`sim/REPLAY-REPORT.txt`):

  | Reading | Simulator | Issue author's hardware |
  |---|---|---|
  | #5324 after the hand move (present, extended) | (2547, 6643) | (2548, 6644) |
  | #5324 Present_Position in velocity mode | 775 | 776 |
  | #5324 first goal 4 ticks away | load climbs 0 → 502, present 2547 → 2388 | load climbs 56 → 508 |
  | #3585 Test A | present 228 → 3420, moved 903 ticks (~79°) | present 228 → ~3472, ~75° |
- **Driver edge cases on the host.** `make test` also runs the unchanged driver core against the simulator
  (`tests/test_driver_edges.py`): heartbeat loss and fd close apply HOLD, torque-off is re-sent after a goal,
  torque switched on behind the host's back is switched off, an unplugged servo is flagged without blinding the
  others, and the stall guard keeps working with a servo missing. `tests/c/test_bus.c` covers bad checksums,
  silent servos, wrong ids, line noise and adapter echo. Last run from a fresh clone: `codec`, `privdrop`, `bus` and
  `devctl` all passed, then `73 passed` (`results/tests-last-run.txt`).
- **Fuzzed input paths.** `tests/c/fuzz_arm.c` (ASan + UBSan) throws random, oversized and truncated text lines
  and arbitrary devctl structs at the driver core and checks the safety invariants after every call. It found three
  parser bugs, now fixed: an unchecked cast let `goal 2=4294969396` through as 2100, `goaldeg 1=1e9` was undefined
  behaviour, and long lines were cut to 255 bytes and the cut-off command run. Review then found a fourth: a devctl
  shorter than its struct was decoded from stale buffer bytes. It is now refused, and every guarded QEMU run checks
  it (`sts_demo -m badmsg`); the size rules are also tested on the host (`tests/c/test_devctl.c`). A later
  malformed-only fuzz mode (every line invalid, so the only right answer is `EINVAL BAD_ARG` with nothing changed)
  found two more: `goaldeg 1=0x10` was read as 16° (`strtod` takes hex), and a garbage line took the shell's
  one-shot claim before failing, locking other clients out. Both fixed (`results/strict-parser/`).
- **Scored from ground truth.** Each trial runs inside QNX 8.0 in QEMU. The guest prints the simulator's ground truth,
  and the host scores it with one verdict function. The driver never grades itself.
- **Same seed, both ways.** "Unguarded" is a client that replays LeRobot's calls (enable torque, sync read, sync
  write) straight on the raw bus. "Guarded" is the same client through `/dev/sts3215`.

## Results (QEMU, QNX 8.0 x86_64, 3 trials per scenario; `results/`)
| Scenario | Client owns the bus | Through /dev/sts3215 |
|---|---|---|
| hidden turn count (#5324) | unsafe 3/3 | unsafe 0/3 |
| goal re-enables torque (#3585) | unsafe 3/3 | unsafe 0/3 |
| stalled joint, policy stopped / hung / killed (#5372) | unsafe 3/3 | unsafe 0/3 |
| stalled joint, policy still pushing (#5372) | unsafe 3/3 | unsafe 0/3 |
| normal moves | goals reached 3/3 | goals reached 3/3 |

The film and the table above use the run in `results/` (`qemu-*.log`, traces). After the fuzzing fixes, the final
driver was run again the same way (`results/current-driver/`): the same counts in every row.

Also checked in the same image:
- A uid-100 client gets `Permission denied` on the raw bus, and can't kill the driver, which runs as uid 99.
- Malformed client messages (truncated devctls, an unknown command, an oversized write, random lines and devctls)
  are refused and the driver keeps answering (`sts_demo -m badmsg`, `results/current-driver/summary.txt`).
- SIGKILL the driver while the arm holds torque: `slm` restarts it, it adopts the torque state, and the arm moves
  0 ticks.

`demo/run_qemu.py --mode rehearse` runs the hardware checklist's own commands inside QNX against the simulator
(`results/rehearsal.txt`). That rehearsal found a driver bug, now fixed: a one-shot shell `goal` was cancelled by
HOLD when its own fd closed. It also found two wrong pass criteria in the checklist.

## What is not done, plainly
- **No real arm yet.** Everything above is QEMU + the simulator. `HARDWARE-BRINGUP.md` is the plan for the first
  session on a Pi 5 (devc-serusb at 1 Mbps, each fault on the real servos at reduced torque, then the driver).
- **secpol is drafted, not enabled.** `qemu/secpol.txt` compiles. Seven boots haven't brought it up; each failure
  is logged in `qemu/SECPOL-NOTES.md`. Without it, a root client could still open the bus. Confinement today is
  file mode plus uids, and every guarded run verifies it.
- **No timing figures.** No QNX timing or performance numbers are published, per the SDP licence.

**Simulated, so it may differ on a real arm** (each has a bring-up step):
- *Servo physics.* Motor speed, PID behaviour, inertia and the hard stops in `sim/sts3215_sim.py` are modelled,
  not measured. Its firmware protection tick rate (149 ticks/s) is fitted to one hardware measurement in #5372.
  The register behaviour behind the three faults comes from the issues and the clean-room firmware notes, and the
  replay tests check it against the issue authors' numbers. The motion magnitudes in our results are the
  simulator's, not an arm's.
- *Clearing the hidden turn.* The velocity→position round trip is what the #5324 author measured twice on real
  servos. Our driver sends the same sequence, but we haven't run it on our own servos, and the RESET 0x0A fallback
  has only run against the simulator (bring-up 2.4–2.6).
- *Stall thresholds.* 90 % load for 1 s, back-off 23 ticks (≈2°): defaults from `config/so101.cfg`, not tuned on a
  real arm (bring-up 4.4).

**Hardware facts we assume but haven't checked** (bring-up steps a–e):
- The SO-101 USB adapter works with QNX's `devc-serusb` at 1 Mbps. QNX 8.0 has no CH34x module; we expect the
  generic CDC-ACM path to work (bring-up 1.x, with fallbacks).
- Torque stays on after the host process dies (4.3), and Register 48 resets on a servo power cycle (5.3).
- The adapter doesn't echo transmitted bytes. If it does, `bus.discard_echo` handles it (1.5).

**Scope:** one arm, six servos with IDs 1–6, one controller at a time. No collision or workspace checks beyond
per-joint limits.

## Run it
```sh
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
make test                                  # host: codec, bus, uid-drop, simulator and driver edge cases
make qnx                                   # qcc: x86_64 and aarch64le
python demo/run_qemu.py --trials 3         # QNX 8.0 in QEMU vs the simulator, both ways
python demo/run_qemu.py --trials 3 --scenario stall_push
```
The demo film (1:48) is the `ui/v2` arcade replaying the committed QEMU run, captured headlessly and assembled with
Remotion (`film/v2/`). What is real, simulated, staged or changed in it, claim by claim: `film/v2/AUDIT.md`.

## Credits
- The #5324 author, for the measurements and the turn-count clearing method.
- The #3585 reporters.
- bluvtx09, for the #5372 measurements and the back-off idea (`so101_follower_guarded`).
- LeRobot's Feetech control table, for register addresses.
- The clean-room STS firmware reference (MIT), for firmware behaviour (`research/FIRMWARE-SPEC.md`).
