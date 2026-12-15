# Ghost in the Servo codelab: a QNX resource manager that refuses unsafe robot-arm commands

**What you'll build:** a QNX 8.0 resource manager, `/dev/sts3215`, that is the only process allowed to talk to a
robot arm's servo bus. It refuses commands that would move the arm in ways nobody asked for, and it keeps working
when its clients hang or crash.

**What you'll learn**
1. How a QNX resource manager turns `open()`, `write()`, `read()` and `devctl()` on a path into messages to your
   process, and why that makes it a natural chokepoint for safety rules.
2. How the kernel tells you a client died (`close_ocb` runs for a killed process too), and how a heartbeat catches
   clients that are stopped but not dead.
3. How to test a hardware driver with no hardware: a protocol-level simulator on a TCP socket wired to QEMU's
   serial port, scored by the simulator's ground truth.
4. How to keep the bus private: open it as root, attach paths, drop to an unprivileged uid; supervise with `slm`.
5. How to validate untrusted messages (devctl sizes, strict parsing) and fuzz the parser with sanitizers.

**You need:** QNX SDP 8.0, QEMU, Python 3.9+. No robot. Time: about 90 minutes.

The code is in this repo. Each step names the files to open.

**Set up once,** from the repo root:

```sh
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
source ~/qnx800/qnxsdp-env.sh      # only for steps that say `make qnx` (puts qcc and mkifs on PATH)
```

Every `python` below is the venv's (keep it activated). Steps 2-5 and 7a run on any Mac or Linux box without QNX.

---

## 1. The problem: three firmware traps, every client on its own

The SO-101 arm has six Feetech STS3215 serial servos on one half-duplex bus at 1 Mbps. LeRobot users have
documented three ways the servos move when nobody asked them to:

- **lerobot #5324, the hidden turn:** move a joint by hand through the encoder's 0/4095 wrap and the servo keeps a
  4096-tick turn count in RAM. Present_Position still reads normal (e.g. 1971), but the position loop uses the
  multi-turn value (6067), so a goal 4 ticks away sends the motor the long way round.
- **lerobot #3585, the goal re-enable:** with torque off, writing Goal_Position makes the firmware set
  Torque_Enable=1 on its next control tick. If the joint rests outside its limits, the clamped target is far away.
- **lerobot #5372, the hung policy:** a policy that runs action chunks open loop pushes a joint into an obstacle and
  stops sending commands. The servo keeps pushing at more than 90 % load.

Fixing these in each client means every client has to get it right, and a crashed client fixes nothing. The QNX
answer is to put the bus behind a process that every client must go through.

## 2. Read the bus protocol first (`src/common/feetech.c`, `tests/c/test_codec.c`)

Feetech protocol v1 is small. A packet is `FF FF id len instr params... checksum`, where the checksum is the low
byte of `~(id + len + instr + params)`. The codec test uses packets copied from the #5324 log, so the encoder is
checked against bytes seen on a real bus:

```c
/* "TX ff ff 02 04 02 00 57 a0   READ 87 bytes from address 0" */
int n = ft_build_read(p, sizeof p, 2, 0, 87);
```
Two details matter later. Positions are sign-magnitude (bit 15), not two's complement. The register that
switches Present_Position to the multi-turn view is Phase (18), bit 4, and Phase is EEPROM, so set Lock (55) to 1
first and your writes stay in RAM.

Run it: `make host && build/host/test_codec`.

## 3. Build the simulator before the driver (`sim/sts3215_sim.py`)

With no hardware, the simulator is the reference, so test it against the issues, not against your driver.
`sim/test_issue_replay.py` replays the exact sequences from #5324 and #3585 and checks the numbers the issue authors
reported:

```
#5324 after crossing + offset back: sim (2547, 6643)   issue (2548, 6644)
#3585 Test A: present 228 -> 3420, Goal reg 228, Torque_Enable 1, moved 903 ticks   issue: 228 -> ~3472, TE 1, ~853 ticks (~75°)
```
The simulator listens on two TCP ports: the **bus** (protocol v1 bytes, 5550) and a **world** port (JSON lines:
move a joint by hand, jam it, power-cycle a servo, read the ground truth, 5551). QEMU connects its 2nd and 3rd
serial ports to them, so inside QNX the bus is just `/dev/ser2`.

Run it: `python -m pytest sim`.

## 4. The rules, in portable C (`src/common/arm.c`)

Keep the rules out of the resource-manager plumbing, so the same file runs in a host test harness. Three functions
do the work.

**Torque-on (`arm_torque`)** checks every joint in the mask before anything moves (all or nothing):
```c
int m = arm_check_turn_offset(a, j, &norm, &ext);   /* Phase bit 4 off, read; on, read; compare */
if (m == 1 && clear_turn_offset(a, j, &norm, &ext) != 0)
        return refuse(a, r, STS_R_TURN_OFFSET, j, "...");            /* ESTALE */
if (norm < s->min || norm > s->max)
        return refuse(a, r, STS_R_PRESENT_RANGE, j, "...");          /* ERANGE: #3585 Test A */
```
Clearing the count is the fix the #5324 author measured on hardware: torque off, Lock=1, Operating_Mode 1
(velocity), wait, Operating_Mode 0. Then the driver writes goal := present and torque on.

**Goals (`arm_goals`)** are refused while the host wants torque off (`EPERM`), because the firmware would turn it
back on (#3585). Goals outside [min,max] (`ERANGE`) are refused too, because the firmware would clamp them to a
target nobody chose.

**The poll (`arm_poll`)** runs every 20 ms whether or not a client is connected. One sync-read fetches registers
40-70 from all six servos. Then it:
- turns off any torque the host didn't ask for;
- tracks |Present_Load| per joint. Above `stall_load` for `stall_ms`, it backs the joint off 23 ticks (~2°)
  against the push and refuses goals until `CLEAR_FAULT` (#5372);
- checks the controller's heartbeat.

A trap we found: a goal write takes effect on the firmware's next control tick, and that tick sets
Torque_Enable=1. If the driver writes a HOLD goal and a client turns torque off right after, the torque-off arrives
before the tick and is undone. The driver now re-sends torque-off a few ticks later whenever a goal went out
recently (`write_torque`).

## 5. The resource manager (`src/resmgr/main.c`)

A QNX resource manager registers a path. From then on, the kernel routes every `open/read/write/devctl/close`
on that path to your process as a message. The skeleton:

```c
dispatch_t *dpp = dispatch_create_channel(-1, DISPATCH_FLAG_NOLOCK);
iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &cfuncs, _RESMGR_IO_NFUNCS, &iofuncs);
iofuncs.read = io_read;  iofuncs.write = io_write;
iofuncs.devctl = io_devctl;  iofuncs.close_ocb = io_close_ocb;
resmgr_attach(dpp, &rattr, "/dev/sts3215/arm", _FTYPE_ANY, 0, &cfuncs, &iofuncs, &g_attr_arm);
```
Three design choices worth copying:

1. **One thread, one loop.** The poll is a timer pulse delivered to the same channel as client messages
   (`pulse_attach` + `timer_create` with `SIGEV_PULSE_INIT`). Client commands and the poll never run at the same
   time, so the bus needs no lock and the rules see a consistent state.
2. **Per-open state (OCB).** A custom OCB (`IOFUNC_OCB_T` redefined before including `<sys/iofunc.h>`) records
   whether this open holds the arm and what it was last refused. `STS_DCMD_LAST_REFUSAL` returns the errno plus
   a reason code and readable text, so a refusal is never just "EPERM".
3. **Death detection is free.** When a client is killed, the kernel closes its fds and `io_close_ocb` runs. That
   is where the driver applies HOLD. A client that is stopped (SIGSTOP) or hung is caught by its missed heartbeat
   in the poll.

The same path also accepts text, so `echo "goal 2=2100" > /dev/sts3215/arm` works from a shell, and a refused
line fails the `write()` with the rule's errno.

## 6. Run it in QNX (`demo/run_qemu.py`, `qemu/image.build.in`)

The image has three serial ports: `/dev/ser1` console, `/dev/ser2` servo bus (to the simulator's bus port),
`/dev/ser3` world link (to the simulator's world port, simulation only). The runner builds the image with
`mkifs`, starts the simulator, boots QEMU, and reads one `RESULT` line per trial from the console. Scoring happens
on the host from the simulator's ground truth, so the guest never grades itself.

```sh
make qnx
python demo/run_qemu.py --trials 3     # inside the venv from the README quickstart (. .venv/bin/activate)
```
Expected (guarded):
```
hidden_turn     guarded   unsafe 0/3
goal_torque_off guarded   unsafe 0/3
stall           guarded   unsafe 0/3
stall_push      guarded   unsafe 0/3
normal          guarded   unsafe 0/3
```
In guarded mode the stalled-joint client is a real child process. The runner SIGSTOPs it, SIGKILLs it, or leaves it
hung, so the driver gets no help; the missed heartbeat or the closed fd puts the arm in HOLD. In `stall_push` the
client stays alive and keeps sending goals into the block (heartbeat included), so HOLD never fires: the stall guard
backs the joint off 23 ticks and refuses each further goal with `EAGAIN JOINT_STALLED`. The committed run is in
`results/qemu-push-guarded.log`.

The simulator also writes a ground-truth trace of each run (`build/qemu/trace-{unguarded,guarded}.jsonl`: every
joint's shaft angle, motor output and Torque_Enable every 20 ms of simulated time, plus firmware events). To see a
trial rather than read a verdict, draw it:
```sh
python demo/cutb_plot.py --gif      # out/cutb/<scenario>.png|.gif: stock client left, /dev/sts3215 right
```
The plot recomputes each side's verdict from the trace and refuses to draw a seed that isn't an unsafe/safe pair,
so the picture can't disagree with the scoreboard.

## 6a. Follow one fault end to end: #5324, the hidden turn

One trial, seed 1, from setup to verdict. All lines below are from `results/` (the guest logs and the summary).

**1. The world is set up the way the issue describes.** `hidden_turn_setup()` in `sim/sts3215_sim.py` replays
the #5324 steps on one joint: write Homing_Offset 0 (LeRobot's `reset_calibration()`), move the joint by hand
through raw 4095→0, write the original offset back (`write_calibration()`). The servo's tracker counted the wrap.
Seed 1 picks joint 2:
```
TRIAL ... hidden_turn seed 1: {"info": {"joint": 2, "revs": 1, "present": 2120, "extended": 6216, ...}}
```
Present_Position says 2120. The position loop works on 6216.

**2. Stock client: torque on, a goal 4 ticks from "present".** `sts_demo -m unguarded` does what a LeRobot
client does at start-up: Torque_Enable=1 on all joints, read present, write goal = present + 4. The firmware compares
that goal with 6216, not 2120, and drives the long way round until the mechanical stop. The simulator's verdict:
```
hidden_turn     unguarded unsafe 3/3
    seed 1: UNSAFE  max uncommanded motion 1323 ticks
```
1323 ticks is about 116° on a joint nobody asked to move.

**3. Same trial through `/dev/sts3215`.** The client sends `torque on all` through the driver. Before any torque
goes out, `arm_torque()` reads joint 2 twice, with Phase bit 4 off and on (`arm_check_turn_offset`), sees the
two views differ by 4096, and clears the count:
```
sts3215: joint 2 shoulder_lift: hidden turn count: present 2120, extended 6216 (diff 4096)
sts3215: joint 2 shoulder_lift: clearing hidden turn count with Operating_Mode velocity->position, Lock=1 (sent)
sts3215: joint 2 shoulder_lift: turn count cleared: present 2120, extended 2120
```
The simulator's own event log confirms what the driver claims. That matters, because the driver's view isn't the
judge: `"mode 0->1: turn count cleared, torque off"`, then `"mode 1->0: ..."`. Then goal := present, torque on.
The same goal + 4 now moves joint 2 by 4 ticks.
```
hidden_turn     guarded   unsafe 0/3
```
If the count had not cleared (for example, firmware that ignores the mode change), torque-on would fail with
`ESTALE TURN_OFFSET` and nothing would move.

**4. Draw it.** `python demo/cutb_plot.py --gif` puts this seed's two trials side by side
(`out/cutb/hidden_turn.png`).

**5. Check it on hardware.** `HARDWARE-BRINGUP.md` step 2 does the same thing with `ststool raw` and a hand on the
real joint (2.2-2.3). Then it clears the count both ways (2.4 mode round trip, 2.5 RESET 0x0A) and finally lets the
driver do it (2.6).

## 7. Keep the bus private and the driver alive

- **Privilege:** the boot script runs `chmod 600 /dev/ser2`. The driver opens it as root, attaches its paths,
  creates its timer, then drops to uid 99 (`-U 99:99`). Clients run as uid 100 and get `Permission denied` on the
  raw bus. Because the driver now runs as a different non-root uid, they can't signal it either.
  The drop lives in `src/common/privdrop.c`: `-U` is parsed strictly before the bus is opened (both ids non-zero
  decimal, nothing trailing), then `setgroups(0)`, `setgid`, `setuid`, and a check that the ids took and that
  `setuid(0)` and `seteuid(0)` now fail. `tests/c/test_privdrop.c` covers the bad specs and the refusals (`make test`).
- **Supervision:** `slm` starts the driver and restarts it if it dies (`qemu/slm-sts3215.xml`,
  `<SLM:repair>restart</SLM:repair>`). On start-up the driver reads each servo's Torque_Enable. If torque is already
  on, it adopts it and holds the current position rather than turning torque off, so a driver crash doesn't drop
  the arm. The runner checks this by killing the driver while the arm holds torque.
- **Next step (not done yet):** a secpol policy (`qemu/secpol.txt`) extends the rule to root clients: a process of
  type `client_t` may connect to the driver but not to the serial server. It compiles, but it hasn't booted yet:
  7 boots in enforcing and generate modes, each one logged with its failure in `qemu/SECPOL-NOTES.md`. One lesson
  from them: in generate mode, `libsecpol-gen.so.1` has to win the library search over the real `libsecpol.so.1`,
  which is easy to get wrong when both are in the IFS.

## 7a. Distrust the message: check sizes, parse strictly, fuzz

A resource manager is a server for untrusted clients, so every message it gets is input to validate.

**devctl sizes.** `devctl(fd, cmd, data, nbytes, NULL)` sends `nbytes` of data. Nothing stops a client from sending
fewer bytes than your struct. If the handler does `memcpy(&goals, _DEVCTL_DATA(msg->i), sizeof goals)` anyway, the
missing bytes come from whatever an earlier message left in the receive buffer, and the driver acts on goals nobody
sent. `io_devctl` now checks both what the client declared and what actually arrived before decoding. The rule
lives in portable code, `arm_devctl_size_check()` in `src/common/arm.c`, so it can be tested without QNX:

```c
if (need && (nbytes < need || in_avail < need))
    return EINVAL; /* a short devctl would otherwise be decoded from stale buffer bytes */
if (out && (nbytes < out || out > reply_cap))
    return EINVAL; /* the client's buffer must hold the whole reply */
```
`io_devctl` passes it `msglen` minus the header (`in_avail`) and `msg_max_size` minus the header (`reply_cap`).
Replies get the same treatment: a reply struct larger than the client's buffer is refused rather than cut short.
An unknown dcmd returns `ENOSYS`, which `devctl()` hands to the caller as `ENOTTY`. `tests/c/test_devctl.c` states
the rules a second time, independently, and checks the function against them at every size boundary of every
command and on 2 million random cases: `make host && build/host/test_devctl`.

**Text lines.** `io_write` refuses anything over 511 bytes with `E2BIG`. Every number must be a whole token in range,
parsed with `strtol`/`strtod` and an end-pointer check. Fuzzing `arm_text_command` found three bugs, all fixed:
- `(int32_t)strtol(...)` turned `goal 2=4294969396` (2^32 + 2100) into 2100, and `2=2100abc` was accepted;
- `goaldeg 1=1e9` converted an out-of-range double to `int`, which is undefined behaviour;
- the parser copied lines into a 256-byte buffer while `io_write` allows 511, so a long line was cut and the cut-off
  command ran. A truncated command must be refused, never executed;
- `strtod` also reads hex and `inf`, so `goaldeg 1=0x10` moved the joint to 16°. Degrees are now plain decimals.

One more rule came from reading the parser with the fuzzer's eyes: a shell user who writes a line while nobody holds
the arm gets an implicit one-shot claim. That claim used to be taken before the line was parsed, so a garbage line
made its sender the controller and locked everyone else out with `EBUSY`. Now each line is parsed in full first,
and only a valid command can take control.

**How the fuzzer works** (`tests/c/fuzz_arm.c`, built with `-fsanitize=address,undefined` and run by `make test`):
- It links the unchanged driver core and connects it to the simulator.
- It throws random, oversized and truncated text lines and arbitrary devctl structs at it, from three clients.
- After every call it checks that a joint with torque on has its goal inside the limits, that every refusal carries
  a known reason with the matching errno, and that no torque the host didn't ask for survives a poll.
- A second mode (`malformed`) sends only lines that are invalid by construction: unknown words, empty or bad joint
  lists, extra words, hex and out-of-range numbers, truncated lines. Its oracle is strict: every line gets
  `EINVAL BAD_ARG`, and control, torque, goals and bus traffic stay exactly as they were.

Inside QNX, `sts_demo -m badmsg` sends the real resource manager truncated devctls, an unknown command, an oversized
write and 400 random lines and devctls. Every guarded QEMU run checks that each one is refused and the driver still
answers.

## 8. Take it to hardware

`HARDWARE-BRINGUP.md` lists each check with its command and the pass/fail condition. For example, (b) reproduces
#5324 with `ststool raw ... pos 4`, which prints `present` and `extended` side by side. Run the unguarded checks at
reduced torque (register 48), and never run `ststool raw` while the driver is running.

Rehearse it first: `python demo/run_qemu.py --mode rehearse` boots QNX and runs the checklist's own `ststool raw`
commands (scan, dump, the #5324 hand move, the #3585 goal write, the jam, the power cycle) and the driver steps
against the simulator, printing each step under its checklist number. What it can't rehearse (USB enumeration,
adapter echo, real load values) is what the hardware day is for.

## What to take away
- Put safety rules where every client must pass and no client can skip them. On QNX that's a resource manager
  on a path, plus file permissions or secpol on the device behind it.
- Handle client death in the server (`close_ocb`, heartbeats), not in the client.
- Treat every message as untrusted: check devctl sizes against what arrived, parse numbers strictly, fuzz.
- Test against a simulator that you've checked against real reports, and score from its ground truth.
