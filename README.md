# Ghost in the Servo

`/dev/sts3215`: **a QNX 8.0 resource manager that owns an SO-101 robot arm's servo bus and refuses three unsafe states
that SO-101 owners have reported on real arms.**

**Runs on:** QNX 8.0 x86_64 in QEMU, built with `qcc`, against a simulated STS3215 servo bus.
**Also builds for:** aarch64le (Raspberry Pi 5 + SO-101); the hardware bring-up checklist is `HARDWARE-BRINGUP.md`,
not run on hardware yet. The bus simulator replays the documented LeRobot issues and matches the authors' own
readings (e.g. #5324: (2547, 6643) vs (2548, 6644); `sim/REPLAY-REPORT.txt`). Write-up: `WRITEUP.md`.
**Judging in 5 minutes:** `JUDGE-QUICKSTART.md` (what to run, what to expect, where the evidence is).

The SO-101 arm (LeRobot) uses six Feetech STS3215 servos on one half-duplex serial bus. Today every
program that opens that bus (policy runner, teleop, calibration script) talks to the servos directly. Each one
has to know every firmware trap, and its safety checks die with it. `/dev/sts3215` is the only process that
can open the bus. Every client goes through it, and it applies the checks for everyone, including clients that
hang or crash.

## The three faults

| Fault (upstream report) | What happens on a stock setup | What /dev/sts3215 does |
|---|---|---|
| **Hidden one-turn offset** ([lerobot #5324](https://github.com/huggingface/lerobot/issues/5324)) | A joint moved by hand through the encoder's 0/4095 wrap keeps a 4096-tick turn count in servo RAM. Present_Position looks normal, but the position loop uses the multi-turn value, so the first goal 4 ticks away makes the motor run away. | Before every torque-on it reads each joint in both views (Phase bit 4) and clears a hidden count itself (Operating_Mode velocity→position with Lock=1 and torque off; RESET 0x0A as fallback). If the count won't clear, torque-on is refused with `ESTALE TURN_OFFSET`. |
| **A goal write silently re-enables torque** ([lerobot #3585](https://github.com/huggingface/lerobot/issues/3585)) | After torque-off, writing Goal_Position makes the firmware set Torque_Enable=1 on its next control tick and drive to a target clamped into [min,max]. The joint moves although the host never enabled torque. | Goals are refused while the host wants torque off (`EPERM GOAL_TORQUE_OFF`) and when they fall outside the calibrated limits (`ERANGE GOAL_RANGE`). Torque-on is refused while a joint rests outside its limits (`ERANGE PRESENT_RANGE`). Any torque the host didn't ask for is turned off, and torque-off is re-sent after a recent goal write. |
| **Stalled joint after the policy hangs** ([lerobot #5372](https://github.com/huggingface/lerobot/issues/5372)) | A policy that runs action chunks open loop drives a joint into an obstacle and stops. A hardware run measured a jammed wrist_roll above 90 % load for 13.4 of 30 s. | Both protections live in the driver, not in the policy process. If the policy stops (SIGSTOP, hang, kill), the missed heartbeat or the closed fd puts the arm in HOLD (goal := present), so the push ends. If the policy stays alive and keeps pushing, the stall guard backs the joint off 23 ticks (~2°) once the load has stayed above `stall_load` for `stall_ms`, and refuses its goals (`EAGAIN JOINT_STALLED`) until `CLEAR_FAULT`. (Back-off idea: bluvtx09's `so101_follower_guarded`, which runs in the policy process.) |

The #5324 author has fixes on the way in rustypot and LeRobot. This driver does the same check one level
down, enforced by the OS, so it covers every client.

## Results

QNX 8.0 x86_64 in QEMU, against the STS3215 bus simulator, 3 trials per scenario (`demo/run_qemu.py --trials 3`).
Every trial is scored from the simulator's physics ground truth, never from the driver's own view.

```
scenario                    client owns the bus (today)    through /dev/sts3215
hidden turn count  #5324    unsafe 3/3                     unsafe 0/3
goal re-enables    #3585    unsafe 3/3                     unsafe 0/3
stalled joint      #5372    unsafe 3/3                     unsafe 0/3     (policy stopped, hung or killed)
policy still pushing #5372  unsafe 3/3                     unsafe 0/3     (policy alive, heartbeating)
normal moves                goals reached 3/3              goals reached 3/3
```
The final driver's run, from a fresh clone: `results/current-driver/` (same counts in every row as the earlier runs).
Also checked in the same image:
- an ordinary client (uid 100) gets `Permission denied` on the raw bus device
- the driver drops to uid 99 after start-up, and a uid-100 client cannot kill it
- killed with SIGKILL while the arm holds torque, the driver is restarted by `slm`, adopts the torque state, and the
  arm moves 0 ticks

Latest numbers and guest logs: `results/`. The simulator is checked against the issues themselves, not against
the driver (`sim/test_issue_replay.py`, 22 tests). Example: after the #5324 hand move it reads (2547, 6643) where
the issue author's hardware read (2548, 6644). Real hardware has not been tested yet; `HARDWARE-BRINGUP.md` is
the first-session plan, and its commands have been rehearsed in QNX against the simulator
(`results/rehearsal.txt`). The rehearsal caught two mistakes in the plan and one driver bug: a one-shot shell
`goal` was cancelled by its own close (fixed; see `docs/API.md`, text API).

To see a trial instead of a verdict, `demo/cutb_plot.py` draws both runs of one seed side by side from the
simulator's trace (`ui/screenshots/split-*.png`; the scoreboard frames come from `demo/overlay.py`).

### The run as an arcade screen

`ui/v2/index.html` replays the committed QEMU run as a two-player arcade game. Open it from disk; it needs no
server or build. Left is a client that owns the bus (stock), right is the same client through `/dev/sts3215`.
Each heart is one trial. Each arm sprite is a MuJoCo render of the SO-101 model, posed from the simulator's
recorded joint trace. Every number comes from `results/`, and the footer says what it is: QNX 8.0 in QEMU, a
simulated servo bus.

![Level 1, hidden turn count (#5324): the stock arm swings 116 degrees on its own and loses a life; through /dev/sts3215 it moves 0 degrees and the hit is blocked](ui/v2/screenshots/01c-level1-verdict.png)

![High scores: /dev/sts3215 safe in 12 of 12 trials, the stock client in 0 of 12](ui/v2/screenshots/05-high-scores.png)

The other levels (#3585 and both #5372 cases) are in `ui/v2/screenshots/`; `ui/v2/CAPTURE.md` rebuilds them.

## Known limitations

- **No real arm yet.** Every result above comes from QNX in QEMU against the bus simulator. Servo physics, PID
  gains and the firmware's protection tick rate are modelled (the tick rate is fitted to one #5372 measurement),
  so motion sizes are the simulator's. The register behaviour behind the three faults is checked against the issue
  authors' own numbers.
- **Untested on hardware:** `devc-serusb` with the SO-101 adapter at 1 Mbps (no CH34x module in QNX 8.0; the CDC-ACM
  path is expected to work), turn-count clearing on our servos, the stall thresholds (defaults, not tuned), and
  whether torque survives the host process dying. Each one has a step in `HARDWARE-BRINGUP.md`.
- **secpol not enabled.** Confinement is file mode plus uids: a root process could still open the bus or kill the
  driver (`qemu/SECPOL-NOTES.md`).
- **Scope:** one arm, servo IDs 1–6, one controller at a time; no collision or workspace checks beyond per-joint
  limits. No QNX timing figures are published.

Details: `WRITEUP.md`, "What is not done, plainly".

## Architecture

```
  policy runner    teleop    calibration    Sleeper Agent arbiter         (clients, any language)
        \             |            |             /
         open("/dev/sts3215/arm")  devctl() or text lines ("goal 2=2100")
                           |
              +------------v-------------+      /dev/sts3215/diag  (read-only text)
              |  sts3215 resource manager |
              |  - one controller (CLAIM) |      supervised by slm (restart -> adopts torque state)
              |    heartbeat, HOLD on loss|      runs as uid 99 after start-up
              |  - rules: #5324 #3585     |
              |    #5372 HOLD/stall guard |
              |  - poll: sync read 6 servos every 20 ms
              +------------+-------------+
                           |  the only open() of the bus (mode 0600, root)
                 /dev/serusb1 (Pi 5, devc-serusb)   |   /dev/ser2 (QEMU -> simulator TCP 5550)
                           |
             6 x Feetech STS3215, protocol v1, 1 Mbps half duplex
```
`src/common/` holds the portable core (protocol codec, bus transport, rules). The same files are used by the QNX
resource manager (`src/resmgr/main.c`, one dispatch loop, no locks) and by a host test harness.

## Quickstart

Requirements: QNX SDP 8.0 (qcc, gcc 12 toolchain; `mkifs`), QEMU 8+ (`qemu-system-x86_64`), Python 3.9+.

```sh
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt   # pytest, matplotlib; `python` below is the venv's
source ~/qnx800/qnxsdp-env.sh                                         # qcc and mkifs on PATH (for make qnx / run_qemu)
```

```sh
make test                                  # host build; codec, bus, -U uid-drop, simulator and driver edge-case tests
python demo/harness.py --trials 3          # host: raw-bus client vs the driver core
make qnx                                   # qcc -Vgcc_ntox86_64 (QEMU) and -Vgcc_ntoaarch64le (Raspberry Pi 5)
python demo/run_qemu.py --trials 3         # boots QNX 8.0 x86_64 in QEMU twice: unguarded, then guarded
python demo/cutb_plot.py --gif             # the video's split-screen arm plot, drawn from that run's traces
python demo/run_qemu.py --mode rehearse    # HARDWARE-BRINGUP.md's commands against the simulator, in QNX
```
`make test` builds the host binaries and runs:
- `test_codec` (packets quoted in #5324's bus log);
- `test_bus` (bad checksum, no answer, wrong id, line noise, adapter echo, a servo missing from a sync read);
- `test_privdrop` (the parser and the privilege drop behind the driver's `-U uid:gid`);
- `test_devctl` (the devctl size rules against an independent spec, every boundary plus 2 million random cases);
- `pytest sim` (the simulator against the issues' numbers);
- `pytest tests` (the driver core against the simulator: heartbeat loss and fd close apply HOLD, torque-off re-send
  after a goal, torque switched on behind the host's back, a servo that cuts its own torque, limits, step limit,
  hidden-turn clearing, an unplugged servo, the stall guard with another servo missing, the text API, and the
  ASan/UBSan fuzzer in its random and malformed-only modes).

Expected end of `make test`: `codec`, `privdrop`, `bus` and `devctl` print `all passed`, then pytest prints
`73 passed`. Expected `python demo/run_qemu.py --trials 3` (the run in `results/current-driver/summary.txt`):

```
hidden_turn     unguarded unsafe 3/3
goal_torque_off unguarded unsafe 3/3
stall           unguarded unsafe 3/3
stall_push      unguarded unsafe 3/3
normal          unguarded unsafe 0/3
hidden_turn     guarded   unsafe 0/3
goal_torque_off guarded   unsafe 0/3
stall           guarded   unsafe 0/3
stall_push      guarded   unsafe 0/3
normal          guarded   unsafe 0/3
raw bus denied to uid 100: True
malformed client messages refused, driver still answering: True
8 clients racing for CLAIM, exactly one wins: True
driver runs as non-root: True | uid 100 client cannot kill it: True
driver SIGKILL under slm: restarted True, torque adopted True, all joints still torqued True, max motion 0 ticks -> PASS
```
(each scenario line is followed by one `seed N:` line per trial).

The last run is recorded in `results/tests-last-run.txt`; a longer fuzz run (8 more seeds, 8000 iterations each) in
`tests/fuzz-extended.txt`.
In the hackathon workspace `make qnx` and `run_qemu.py` use `../../shared/qnx-env` (a Docker wrapper for the SDP and
a QEMU launcher). In a fresh clone they use what is installed: `qcc`/`mkifs` from the sourced SDP and
`qemu-system-x86_64` from PATH. `QNX_WRAPPER=<script>` overrides the SDP runner.

Using the arm from a QNX shell:
```sh
cat /dev/sts3215/arm                          # status: per-joint present/extended/goal/limits/load/flags
echo "torque on all" > /dev/sts3215/arm
echo "goaldeg 1=5" > /dev/sts3215/arm         # shoulder_pan to +5 deg (LeRobot degree convention)
echo "goal 2=99999" > /dev/sts3215/arm        # -> write fails: ERANGE GOAL_RANGE
```
From C: `include/sts3215.h` + `src/client/sts_client.c` (one file). API reference: `docs/API.md`, which is a
copy of the shared interface spec.

## Layout

| Path | What |
|---|---|
| `src/common/` | Feetech protocol v1 codec, bus transport, driver rules (`arm.c`), privilege drop (`privdrop.c`) |
| `src/resmgr/main.c` | QNX resource manager: `/dev/sts3215/arm`, `/dev/sts3215/diag` |
| `include/sts3215.h`, `src/client/` | client API and library |
| `src/tools/` | `ststool` (driver state; raw-bus bring-up commands), `sts_demo` (scenario runner), `sts_world` |
| `sim/` | STS3215 bus simulator (Python) and issue-replay tests |
| `tests/c/`, `tests/test_driver_edges.py` | C unit tests (codec, bus, privdrop) and driver-core edge cases against the simulator (`make test`) |
| `demo/` | host harness, QEMU runner, scoreboard and Cut B plot (both drawn from a real run's simulator traces) |
| `qemu/` | buildfile template, slm config, secpol draft (not enabled, see `qemu/SECPOL-NOTES.md`) |
| `config/so101.cfg` | per-joint config (limits, max step, stall thresholds) |
| `docs/` | codelab / write-up |
| `HARDWARE-BRINGUP.md` | first session on a Raspberry Pi 5 + SO-101 |
| `research/` | the three issues, LeRobot's Feetech control table, firmware behaviour notes |

No timing or performance figures are published for QNX.

## Credits
- lerobot #5324 author: the turn-count diagnosis, Phase bit 4 view and the velocity→position clear.
- lerobot #3585 reporters: the auto-enable Test A data. bluvtx09 (#5372): the stall measurements and the back-off-2° guard.
- The firmware behaviour notes are based on the MIT-licensed clean-room STS3215 firmware (0o8o0-blip/sts3215-firmware).
- UI v2 (`ui/v2/`): fonts Press Start 2P (CodeMan38) and VT323 (Peter Hull), SIL Open Font License 1.1, from Google
  Fonts (`ui/v2/assets/fonts/SOURCE.txt`); icons from pixelarticons 1.8.1 by Gerrit Halfmann, MIT
  (`ui/v2/assets/pixelicons/LICENSE`). The arm sprites are rendered with MuJoCo (Apache-2.0) from the SO-101 model
  in TheRobotStudio/SO-ARM100 (`Simulation/SO101`, Apache-2.0), vendored in the sibling sleeper-agent project; the
  rendered sprites are committed, the model is not. No AI-generated images.

## Licence

Apache-2.0 (`LICENSE`).
