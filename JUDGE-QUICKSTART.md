# Ghost in the Servo: judge quickstart (5 minutes)

**What this is:** `/dev/sts3215`, a QNX 8.0 resource manager that is the only process allowed to open an SO-101
arm's servo bus. It refuses three unsafe states that LeRobot users reported on real arms (#5324, #3585, #5372).
It runs on QNX 8.0 x86_64 in QEMU against a simulated STS3215 bus. It has **not** been run on a real arm.

## Minute 1: watch or read the claim

- Film (1:48): the video link in the submission. Every spoken and on-screen claim is mapped to its source file,
  with what is real, simulated, staged or changed, in `film/v2/AUDIT.md`. Captions: `film/v2/ghost-in-the-servo.srt`.
- One-page version: the table "The three faults" at the top of `README.md`.

## Minute 2: read the evidence that already exists (no build needed)

| Question | Where to look | What you should see |
|---|---|---|
| Does the driver stop the three faults in QNX? | `results/current-driver/summary.txt` | Unguarded: `unsafe 3/3` for hidden_turn, goal_torque_off, stall, stall_push. Guarded: `unsafe 0/3` on all five scenarios, and `normal` reaches its goals in both runs. |
| Who decides "unsafe"? | the same file, plus `demo/run_qemu.py` | The simulator's physics ground truth (`truth` world command), never the driver's own view. |
| Is the simulator faithful to the issues? | `sim/REPLAY-REPORT.txt`, `sim/test_issue_replay.py` | The issue authors' hardware readings next to the simulator's, e.g. #5324 `sim (2547, 6643)` vs `issue (2548, 6644)`. |
| Does it survive bad clients? | `results/current-driver/summary.txt` | `malformed client messages refused, driver still answering: True` and `8 clients racing for CLAIM, exactly one wins: True`. |
| QNX features doing real work? | the last lines of `summary.txt` | `raw bus denied to uid 100: True`, `driver runs as non-root: True`, `uid 100 client cannot kill it: True`, `driver SIGKILL under slm: ... -> PASS`. |
| Do the tests pass? | `results/tests-last-run.txt` | `73 passed` from a fresh clone. |
| Raw guest consoles | `results/current-driver/guarded.log`, `unguarded.log`; older runs in `results/*.log` | The driver's own lines: `hidden turn count: present 2120, extended 6216 (diff 4096)` then `turn count cleared` (#5324), refusals `EPERM GOAL_TORQUE_OFF` (#3585) and `EAGAIN JOINT_STALLED` (#5372). |

`results/current-driver/` is one `run_qemu.py --trials 3` run of the final driver from a fresh clone; its traces
(`trace-*.jsonl.gz`) are what the arcade UI (`ui/v2/`) replays.

## Minute 3: run it on any Mac or Linux box (no QNX needed)

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # Python 3.9+; a stock macOS python3 works
make test                                    # C unit tests + pytest (73 tests), under a few minutes
.venv/bin/python demo/harness.py --trials 1  # the same scenarios through the driver core, on the host
```

Expected end of `make test`: `codec`, `privdrop`, `bus` and `devctl` print `all passed`, then pytest prints `73 passed`.

Expected `demo/harness.py` output (the `host` rows are the driver core; `unguarded` is a client on the raw bus):

```
hidden_turn     unguarded unsafe 1/1  refusals 0
goal_torque_off unguarded unsafe 1/1  refusals 0
stall           unguarded unsafe 1/1  refusals 0
normal          unguarded unsafe 0/1  refusals 0
hidden_turn     host      unsafe 0/1  refusals 0
goal_torque_off host      unsafe 0/1  refusals 2
stall           host      unsafe 0/1  refusals 0
normal          host      unsafe 0/1  refusals 0
```

## Minute 4: run it in QNX (needs QNX SDP 8.0 and QEMU)

```sh
source ~/qnx800/qnxsdp-env.sh       # qcc and mkifs on PATH
make qnx                            # builds build/x86_64/ and build/aarch64le/
.venv/bin/python demo/run_qemu.py --trials 1 --scenario hidden_turn goal_torque_off stall_push normal
```

It boots QNX 8.0 x86_64 in QEMU twice (raw-bus client, then through `/dev/sts3215`) and prints the same table as
`summary.txt` with `1/1` and `0/1`, followed by the uid, malformed-message and slm lines. Without an SDP, `make qnx`
stops with `qcc not found: source qnxsdp-env.sh from QNX SDP 8.0 first`.

## Minute 5: look at the code that matters

| File | What it is |
|---|---|
| `src/common/arm.c` | The rules: hidden-turn clearing before torque-on, goal refusals, HOLD on heartbeat loss or close, stall guard, strict text parsing |
| `src/resmgr/main.c` | The QNX resource manager: dispatch loop, devctl size checks, `io_close_ocb` for client death, uid drop |
| `include/sts3215.h`, `docs/API.md` | The client API (devctl and text lines) and every refusal code |
| `qemu/` | The IFS build file and slm config used in QEMU |
| `tests/c/fuzz_arm.c` | The ASan/UBSan fuzzer (random and malformed-only modes) that found five parser bugs; review found a sixth, a short devctl. All six are regression tests |

## Further reading

- `WRITEUP.md`: the full write-up (what is real, what is simulated, what was found along the way).
- `docs/CODELAB.md`: a step-by-step build of the driver.
- `HARDWARE-BRINGUP.md`: the first session on a real Pi 5 + SO-101, with expected output per step
  (rehearsed against the simulator in QNX: `results/rehearsal.txt`).
- `ui/v2/index.html` (open from disk): the run replayed as an arcade screen; stills in `ui/v2/screenshots/`.
- `ui/screenshots/`: the split-screen plots and scoreboard used in the film.
