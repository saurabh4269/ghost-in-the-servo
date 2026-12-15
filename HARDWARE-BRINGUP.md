# Ghost in the Servo (/dev/sts3215): first hardware session (Raspberry Pi 5 + SO-101)

Status: **not run on hardware yet.** Every command below has been run inside QNX 8.0 in QEMU against the STS3215
simulator (`python demo/run_qemu.py --mode rehearse`, transcript in `results/rehearsal.txt`). The "Expected output"
column quotes that transcript, except where a step only exists on hardware (marked *hw only*). Steps 6.8 and 6.9
were added after the rehearsal: 6.8 quotes the host harness (`tests/test_driver_edges.py`, same driver core) and 6.9
quotes the guarded QEMU run (`results/current-driver/summary.txt`). Work top to bottom.
For each step, paste the actual output and PASS/FAIL into `STATUS.md`.

## First 10 minutes on the bench (one page)

Goal: in ten minutes, know whether this Pi can talk to all six servos and whether the driver comes up, with no
torque on and nothing unguarded. Each line points at the full step below. If a line fails, stop, write it in
`STATUS.md` and use that step's "If FAIL" column. Don't start sections 2-5 until all ten lines pass.
Abort at any time (servo PSU off) on movement nobody asked for, a hot servo or a smell.

| min | Do | Command | PASS if |
|---|---|---|---|
| 0 | Make it safe (D.7) | arm clamped, gripper empty, **servo PSU off**, one named person on the switch | everyone present can name who says "stop" |
| 1 | Binaries are there (0.2) | `ls -l /tmp/sts3215 /tmp/ststool /tmp/sts_demo /tmp/so101.cfg` | 4 files listed, the 3 programs with `x` |
| 1 | USB stack (0.3) | `pidin ar \| grep io-usb-otg` | exactly one `io-usb-otg` line |
| 2 | Adapter seen (1.1) | plug it in, then `usb -vv` | a device with the adapter's VID:PID (write it down) |
| 3 | Serial port (1.2, 1.3) | `devc-serusb -E -F -b1000000 -d vid=0x<vid>,did=0x<pid> &`, then `waitfor /dev/serusb1 5`, then `stty -a < /dev/serusb1` | `/dev/serusb1` exists and the `stty` line contains `baud=1000000` |
| 4 | Servos answer (1.4) | servo PSU on (first check its voltage matches the label on the servos: the 7.4 V and 12 V STS3215 versions need different supplies), then `R="ststool raw -d /dev/serusb1"; $R scan` | `id 1 answers` ... `id 6 answers`, all six. Fewer: PSU, jumper, then 1.6 |
| 5 | Replies are clean (1.5) | `$R dump 1` | 16 lines, every line has a value, `Model (reg 3) 777` |
| 6 | Hidden turn already there? (2.1, read only) | `for i in 1 2 3 4 5 6; do $R pos $i; done` | six lines; each ends `-> OK` or `HIDDEN TURN COUNT`. For the latter: note the joint, never enable torque on it with `ststool` |
| 7 | Driver starts (6.1) | `/tmp/sts3215 -d /dev/serusb1 -c /tmp/so101.cfg &`, then `waitfor /dev/sts3215/arm 15` | 6 joint lines with `model 777`, then `sts3215: bus ready` |
| 8 | Driver's view (6.2) | `cat /dev/sts3215/arm` | `ready=1` and `simulated=0`; torque `0` on all 6 rows; present == extended, except a joint min 6 flagged, which shows `TURN_OFFSET` (the driver clears it at its first torque-on, 2.6) |
| 9 | Hand the bus back | `slay sts3215`, then `$R ping 1` | `slay` returns, and `ping 1` answers: only now may the unguarded sections start (lower torque first, 0.4) |

Never run `ststool raw` while `sts3215` is running (minute 9 exists for that reason).

**Safety for the whole session**
- Clamp the arm to the bench. Keep the gripper empty and the arm clear of people and cables. One person keeps a
  hand on the servo PSU switch; "stop" means switch it off.
- Before any "unguarded" step (sections 2-5), lower the torque of the joint you're testing (step 0.4). Torque_Limit
  is a RAM register, so a servo power cycle sets it back to the maximum. Re-apply it after every power cycle.
- "Unguarded" means `ststool raw` talking to the bus with no driver running. Never run `ststool raw` while
  `sts3215` is running: two bus owners corrupt each other's packets. That is the whole point of the project.

Shorthand used below: `R="ststool raw -d /dev/serusb1"` (add `-b 500000` only if step 1.6 moved the bus).

## Dry run (before the hardware day, no hardware needed)

| # | Step | Command | Expected output | PASS if |
|---|---|---|---|---|
| D.1 | Tests | `make test` | `codec: all passed`, `privdrop: all passed`, `bus: all passed`, `devctl: all passed ...`, then `73 passed` | no `FAILED` and no `failed` anywhere in the output |
| D.2 | Both targets build | `make qnx`, then `ls build/x86_64 build/aarch64le` | each lists `sts3215 sts_demo sts_world ststool` | all 4 files in both directories, no compiler warnings |
| D.3 | The fault scenarios in QNX | `python demo/run_qemu.py --trials 3` (in the venv: `. .venv/bin/activate`) | per scenario a line such as `hidden_turn  unguarded  unsafe 3/3`; then `raw bus denied to uid 100: True`, `malformed client messages refused, driver still answering: True`, `driver runs as non-root: True \| uid 100 client cannot kill it: True`, and a SIGKILL line ending `-> PASS` | unguarded: hidden_turn, goal_torque_off, stall, stall_push `unsafe 3/3`; guarded: `unsafe 0/3` on all five; every `True`/`PASS` line as shown |
| D.4 | This checklist's commands | `python demo/run_qemu.py --mode rehearse` | one `== STEP x.y` block per step below, matching the Expected output column (simulator stand-ins: `/dev/ser2` for `/dev/serusb1`, 115200 for 1 Mbps, `sts_world` for the hand and the block) | every block matches |
| D.5 | Config | `grep -E "^(joint\|strict)" config/so101.cfg` | 6 `joint` lines with `min=-1 max=-1`, and `strict_limits=0` | ids 1-6 match the arm's servo ids (LeRobot default: 1-6 base to gripper) |
| D.6 | Carry the binaries | copy `build/aarch64le/{sts3215,ststool,sts_demo}` and `config/so101.cfg` to a USB stick | `ls` on the stick shows the 4 files | the files are on both the stick and the laptop |
| D.7 | Know the stop | say out loud who holds the servo PSU switch | (spoken) | everyone present agrees before any unguarded step |

The dry run can't cover USB enumeration and the devc-serusb module (1.1-1.3), adapter echo (1.5), real load values,
or real firmware differences (2-5). Those are the reason for the session.

**Bring:**
- Raspberry Pi 5 with the QNX 8.0 image (io-usb-otg running), its PSU, and HDMI plus keyboard or a serial console.
- SO-101 follower arm and a bench clamp.
- The servo PSU, with a switch someone can reach.
- The servo bus adapter and its USB cable, plus a spare FTDI FT232R/H or CP2102N adapter (step 1.6).
- A foam block (step 4).
- The USB stick from D.6.
- The laptop with this repo, to rebuild if step 1.5 needs `discard_echo`.

## 0. Prepare

| # | Step | Command | Expected output | PASS if |
|---|---|---|---|---|
| 0.1 | Build | Mac: `make qnx` | (no output on success) | `ls build/aarch64le` lists `sts3215 ststool sts_demo` |
| 0.2 | Copy to the Pi | `scp build/aarch64le/{sts3215,ststool,sts_demo} config/so101.cfg qnxuser@<pi>:/tmp/`, then on the Pi `chmod +x /tmp/sts3215 /tmp/ststool /tmp/sts_demo` | *hw only* | `ls -l /tmp/sts3215 /tmp/ststool /tmp/sts_demo` shows all three executable |
| 0.3 | USB stack up | `pidin ar \| grep io-usb-otg` | *hw only*: one `io-usb-otg ...` line | the line is there |
| 0.4 | Lower torque on the joint under test (after section 1 passes) | `$R write16 <id> 48 200; $R read16 <id> 48` | `ok` then `200` | exactly `ok`, `200` |

## 1. (a) The Pi sees the servo adapter at 1 Mbps

devc-serusb in QNX 8.0 (checked with `strings` on the SDP binary) has modules for FTDI, CP210x, Prolific,
MCS7720/7840 and generic CDC-ACM. It has no CH34x module. The usual SO-101 adapters enumerate as `/dev/ttyACM*` on
Linux, so they are CDC-ACM devices, and devc-serusb should handle them as "unrecognized ... Using CDC-ACM Class".

| # | Step | Command | Expected output | PASS if | If FAIL |
|---|---|---|---|---|---|
| 1.1 | Find the adapter | `usb -vv` | *hw only*: a device with the adapter's VID:PID (CH343 `1a86:55d3`, CH340 `1a86:7523`) | the VID:PID is listed | try another port and cable; note the VID:PID |
| 1.2 | Start the serial driver | `devc-serusb -E -F -b1000000 -d vid=0x<vid>,did=0x<pid> &` then `waitfor /dev/serusb1 5; ls /dev/serusb1` | *hw only*: `/dev/serusb1`; `sloginfo -w` shows "Using CDC ACM" or a named module | `/dev/serusb1` exists | try `-d module=generic`, then `-d module=cdc`; record which worked |
| 1.3 | Baud set | `stty -a < /dev/serusb1` | *hw only*: a line containing `baud=1000000` | `baud=1000000` | `stty baud=1000000 < /dev/serusb1`; on "Failed to set baud rate" in sloginfo go to 1.6 |
| 1.4 | Servos answer | `$R scan` | `id 1 answers` ... `id 6 answers` | all 6 ids | servo PSU on? adapter jumper on the servo-bus side? |
| 1.5 | Echo check | `$R dump 1` | 16 lines, e.g. `Model (reg 3) 777`, `Present_Position (reg 56) <n>` | every line has a value and Model is `777` | "no answer" on some lines means the adapter may echo TX bytes: set `bus.discard_echo=1` (src/common/bus.c), rebuild |
| 1.6 | Fallback if 1 Mbps fails | (1) an FTDI FT232R/H or CP2102N adapter; (2) last resort, 500 kbps: per servo `$R write <id> 55 0; $R write <id> 6 1; $R write <id> 55 1`, power cycle, then add `-b 500000` everywhere | `ok, error byte 0x00` per write; after the cycle `$R scan` lists 6 ids | 1.4 passes at the new speed | LeRobot on Linux expects 1 Mbps: undo with `write <id> 6 0` before going back |

## 2. (b) Reproduce and clear the hidden turn count (lerobot #5324)

Use the joint whose travel crosses raw 0/4095 (the rehearsal used id 5; examples below say `<j>`).

| # | Step | Command | Expected output | PASS if |
|---|---|---|---|---|
| 2.1 | Baseline | `$R write <j> 40 0; $R pos <j>` | `ok, error byte 0x00`, then `id <j> phase 12 present P extended P -> OK` | ends with `-> OK` |
| 2.2 | Make the turn | `off=$($R read16 <j> 31); echo "offset raw $off"; $R write <j> 55 0; $R write16 <j> 31 0`; move the joint by hand through the raw wrap; `$R read16 <j> 56 15; $R write16 <j> 31 $off; $R write <j> 55 1` | `offset raw <n>`, `ok, error byte 0x00`, `ok`, a position near 0 or near 4095 on the far side of the wrap, `ok`, `ok, error byte 0x00` | every write says `ok`; the position read is on the other side of 0/4095 from 2.1 |
| 2.3 | See it | `$R pos <j>` | `id <j> phase 12 present P extended P±4096 -> HIDDEN TURN COUNT (lerobot #5324)` (issue: present 1971, extended 6067) | the fault is real if the line ends `HIDDEN TURN COUNT` |
| 2.4 | Clear (velocity→position) | `$R write <j> 40 0; $R write <j> 55 1; $R write <j> 33 1; sleep 1; $R write <j> 33 0; $R pos <j>` | 4 × `ok, error byte 0x00`, then `... present P extended P -> OK` | ends with `-> OK` |
| 2.5 | Clear (fallback) | redo 2.2 and 2.3, then `$R reset <j>; $R pos <j>; $R read16 <j> 31; $R read16 <j> 48` | `ok`, `... -> OK`, the offset, the torque limit | ends with `-> OK`; offset and reg 48 unchanged by RESET (compare with 2.2 and 0.4) |
| 2.6 | The driver does it | redo 2.2 and 2.3, start the driver (6.1), `echo "torque on <j>" > /dev/sts3215/arm` | driver log `joint <j> <name>: hidden turn count: present P, extended E (diff ±4096)` then `clearing hidden turn count with Operating_Mode velocity->position, Lock=1 (sent)`; the echo succeeds | both log lines; the joint does not move (`cat /dev/sts3215/arm` present unchanged ±5) |

## 3. (c) A goal write re-enables torque (lerobot #3585)

| # | Step | Command | Expected output | PASS if |
|---|---|---|---|---|
| 3.1 | Torque off | `$R write 2 40 0; $R read 2 40 1` | `ok, error byte 0x00`, `00` | `00` |
| 3.2 | Goal = present | `p=$($R read16 2 56 15); echo "present $p"; $R write16 2 42 $p` | `present <n>`, `ok` | `ok` |
| 3.3 | Look | `sleep 1; $R read 2 40 1`; try to move the joint by hand; then `$R write 2 40 0` | `01`; the joint resists | the fault is real if it reads `01` |
| 3.4 | Through the driver | driver running: `echo "torque off all" > /dev/sts3215/arm; echo "goal 2=2048" > /dev/sts3215/arm; grep last_refusal /dev/sts3215/arm` | the second echo fails with `Operation not permitted`; `last_refusal: EPERM GOAL_TORQUE_OFF ...` | refused, and `cat /dev/sts3215/arm` shows torque 0 on joint 2 |

## 4. (d) Jam a joint, end the host process: does torque stay on?

| # | Step | Command | Expected output | PASS if |
|---|---|---|---|---|
| 4.1 | Lower torque | `$R write16 5 48 200; $R read16 5 48` | `ok`, `200` | `200` |
| 4.2 | Command into a block | `$R write 5 40 1`; put the foam block next to the joint; `p=$($R read16 5 56 15); $R write16 5 42 $((p + 300))` | `ok, error byte 0x00`, `ok`; the joint presses on the block; ststool has exited (host process gone) | the joint is against the block |
| 4.3 | Read load | `for i in 1 2 3 4 5 6 7 8 9 10; do sleep 1; echo "load $($R read16 5 60 10) torque $($R read 5 40 1)"; done` | 10 lines like `load -200 torque 01` (load at the Torque_Limit ceiling, about ±200 after 4.1) | the fault is real if `torque 01` on every line. Also record whether status reg 65 sets an overload bit and the servo drops torque by itself (Protection_Time) |
| 4.4 | Driver version | set joint 5 `stall_load=180` in `/tmp/so101.cfg` (at Torque_Limit 200 the load can't reach 900); start the driver; client: `(exec 3>/dev/sts3215/arm; echo "claim 200" >&3; echo "torque on 5" >&3; echo "goal 5=<present+300>" >&3; sleep 30) & sleep 2; kill -STOP $!` | driver log `controller pid N lost (heartbeat missed): applying HOLD`; if the load stays high: `joint 5 wrist_roll: STALL load L held past stall_ms=1000 -> backed off 23 ticks to T (lerobot #5372)` | the HOLD line appears; `$R` is not used here (driver owns the bus); `cat /dev/sts3215/arm` shows joint 5 load below 180 afterwards. Then `kill -9` the client and set `stall_load` back to 900 |
| 4.5 | Release | `$R write 5 40 0` (driver stopped); remove the block | `ok, error byte 0x00` | the joint moves freely by hand |

## 5. (e) Servo power cycle resets Register 48

| # | Step | Command | Expected output | PASS if |
|---|---|---|---|---|
| 5.1 | Set | `$R write16 1 48 200; $R read16 1 48` | `ok`, `200` | `200` |
| 5.2 | Max | `$R read16 1 16` | `1000` (factory Max_Torque_Limit) | record the value |
| 5.3 | Power cycle the servo PSU only (USB stays in) | switch off, wait 2 s, switch on; `$R read16 1 48` | the value from 5.2 (`1000`), not 200 | reg 48 == reg 16. Then unplug and replug only USB: `$R read16 1 48` should still read the same |

## 6. The driver on hardware

| # | Step | Command | Expected output | PASS if |
|---|---|---|---|---|
| 6.1 | Start | `/tmp/sts3215 -d /dev/serusb1 -c /tmp/so101.cfg &` then `waitfor /dev/sts3215/arm 15` | 6 lines `sts3215: joint N <name> id N: model 777 limits [lo,hi] present P extended P torque 0`, then `sts3215: bus ready` | 6 joints, model 777, the limits LeRobot calibration wrote, `bus ready` |
| 6.2 | Status | `cat /dev/sts3215/arm; cat /dev/sts3215/diag` | header `sts3215 api=1 ready=1 holding=0 simulated=0 controller=0 ...`, 6 joint rows, `last_refusal: none`; diag adds counters | `simulated=0`; present == extended on every row; torque 0 |
| 6.3 | Small move | `echo "torque on all" > /dev/sts3215/arm; echo "goaldeg 1=5" > /dev/sts3215/arm; sleep 1; /tmp/ststool state` | log `one-shot client pid N done: control released, its goals stand` twice; shoulder_pan present ≈ start + 57 ticks | joint 1 moved about 5° and holds; other joints unchanged ±5 |
| 6.4 | Range refusal | `echo "goal 1=99999" > /dev/sts3215/arm \|\| echo "REFUSED as expected"; grep last_refusal /dev/sts3215/arm` | `REFUSED as expected`; `last_refusal: ERANGE GOAL_RANGE joint 1 shoulder_pan: goal 99999 outside [lo,hi] (lerobot #3585)` | both lines; nothing moved |
| 6.5 | Controller death | `(exec 3>/dev/sts3215/arm; echo "claim 200" >&3; echo "torque on all" >&3; sleep 30) & sleep 2; kill -9 $!; sleep 1; cat /dev/sts3215/arm` | log `controller pid N lost (...): applying HOLD`; status `holding=1` | the arm holds its pose: no drop, no jump (watch it), torque 1 on all rows |
| 6.6 | Only the driver reaches the bus | as root `chmod 600 /dev/serusb1`, then `on -u 100:100 /tmp/ststool raw -d /dev/serusb1 ping 1` | `/dev/serusb1: Permission denied` | exactly that. (Confinement is file mode plus uids; secpol isn't enabled, see STATUS) |
| 6.7 | Copy calibration | copy min/max from 6.2 into `/tmp/so101.cfg`, set `strict_limits=1`, restart the driver; `echo "torque on all" > /dev/sts3215/arm`; then stop the driver, change one limit with `$R write16 1 9 <lo+10>`, restart, try torque on again | first torque on succeeds; the second fails with `NOT_CALIBRATED` in `last_refusal` | both; restore the limit afterwards (`write16 1 9 <lo>`) |
| 6.8 | Gripper closing on an object (`step_ref=goal`) | before starting the driver, `$R write16 6 48 200` (0.4); foam block in the jaw; P = joint 6's present from `cat /dev/sts3215/arm`; use `+` if larger ticks close the jaw, else `-`: `echo "torque on 6" > /dev/sts3215/arm; echo "goal 6=$((P+300))" > /dev/sts3215/arm; sleep 1; cat /dev/sts3215/arm; echo "goal 6=$((P+600))" > /dev/sts3215/arm; echo "goal 6=$P" > /dev/sts3215/arm \|\| echo "REFUSED as expected"; grep last_refusal /dev/sts3215/arm` | host harness: the jaw stops on the block (present 2700 -> 2710 for a +300 goal); the +600 goal is accepted (300 from the previous goal, though 590 from present); then `REFUSED as expected` and `last_refusal: ERANGE GOAL_STEP joint 6 gripper: step 600 > max_step 400 (from previous goal)` | the jaw grips the block, the +600 goal is accepted, the jump back is refused with `(from previous goal)`. Then `echo "goal 6=$((P+200))"` twice to open in steps |
| 6.9 | Malformed client messages (its random lines go through a second fd that never holds control, so they are refused) | `echo "torque off all" > /dev/sts3215/arm; on -u 100:100 /tmp/sts_demo -m badmsg` | QEMU: `BADMSG_OK` | `BADMSG_OK`, and `cat /dev/sts3215/arm` still answers with `ready=1` |

## Record for the write-up (no timing numbers; QNX benchmarks may not be published)
- the adapter's VID:PID and the devc-serusb module used; 1 Mbps OK or the fallback used
- the 2.3 present/extended pair, and the 2.4 and 2.5 clear results
- 3.3 Torque_Enable after a goal write with torque off
- 4.3 whether torque survived and whether the servo's own protection tripped
- 5.3 reg 48 after a PSU power cycle and after a USB-only replug
- 6.8 how far present lags the goal when the gripper holds the block
