# /dev/sts3215: demo film brief and shot list

**The submitted film is Cut B:** `film/sts3215-cutb.mp4`, 1:52, QNX 8.0 in QEMU against the simulated STS3215 bus,
with an AI voice and no music. It is fully rendered from the committed runs. Cut A (real SO-101 footage) needs the
first hardware session (`HARDWARE-BRINGUP.md`); its plan is kept at the end for that day.

Method: story-first (six answers, then beats, then shots). Hard limit under 3:00. Visual style per
`shared/UI-STYLE.md`: lab bench, split screen "stock LeRobot" | "/dev/sts3215", monospace scoreboard, oscilloscope
green on black, no timing numbers on screen.

Project in one line (checked against the code): a QNX resource manager that is the only process allowed to open the
SO-101's servo bus. It refuses torque-on with a hidden turn count (#5324). It refuses goals while torque is meant to
be off, and goals outside limits (#3585). It ends a stalled joint's push in two cases (#5372): HOLD when the policy
stops or dies, and the stall guard (back off 2°) when the policy keeps pushing.

## The six answers (both cuts)

1. **Whose moment?** Someone at a bench late at night, running a learned policy on a cheap robot arm. They've just
   nudged the wrist by hand to free a cable. They press "run", and they're watching the arm, not the terminal.
2. **Why do today's options fail them?** Every program that talks to the servos (policy, teleop, calibration) has to
   know every firmware trap itself, and its safety checks die with it. The servo remembers things the program never
   asked about: a hidden turn, a torque re-enable, a push it keeps up when nobody is listening.
3. **The one reframing insight:** *"The safety check can't live inside the program that crashes."* Put it in the one
   place every command must pass through, the OS-level owner of the bus.
4. **What makes it real?** The three upstream reports and their own hardware numbers, quoted on screen with the issue
   number: #5324 (present 1971 while the real position is 6067; load climbing 56 → 508 until the author's harness
   cut it); #3585 (a joint turned ~75° with torque "off"); #5372 (a jammed wrist_roll above 90 % load for 13.4 of
   30 s, measured by bluvtx09). The scoreboard numbers come from real QNX runs (`demo/run_qemu.py`, results in `results/`). In Cut A the
   arm footage (★) is the real SO-101; in Cut B the arm is drawn from the simulator's ground truth.
5. **The one strong example, start to finish:** the hung policy (#5372). Both sides drive the wrist into a foam block,
   then the policy process is frozen (`kill -STOP`). Left: the servo keeps pushing, load bar pinned. Right: a moment
   later /dev/sts3215 notices the missed heartbeat and holds the joint where it is (goal = present): the push stops,
   load drops. (A policy that stays alive and keeps pushing is the stall guard's case: it backs the joint off 2°.)
   Then `kill -9` the policy: the right side doesn't twitch. Payoff: the hand reaches in and lifts the block out.
6. **How does the person end?** They leave the arm running and go to bed. Closing line: *"Now the arm's safety
   doesn't depend on my code staying alive."* Name card: `/dev/sts3215, on QNX`.

## Cut B, as rendered (the submission)

Every arm drawing, number and verdict comes from the simulator's ground-truth traces and the run summaries in
`results/`. Console shots replay the committed guest logs line by line. The narration text is in
`film/make_film.py` (`VO`); the segment list is `SEGMENTS`.

| # | Starts at | Segment (source) | Narration | What it shows |
|---|---|---|---|---|
| 1 | 0:00 | open still (first frame of the #5324 clip) | v1 "Midnight. I've just pushed a joint through by hand, to free a cable. Now I press run." | the split screen before anything moves |
| 2 | 0:08 | `clips/hidden_turn.mp4` (half speed) | v2 "The servo kept a turn it never mentioned. Asked to move four ticks, it goes the long way round." | left arm swings on its own (UNSAFE caption); right holds |
| 3 | 0:15 | end still of #5324 | v3 "Every program that talks to these servos has to know every trap. And when the program dies, its checks die with it." | the verdict held |
| 4 | 0:24 | `clips/cons-status.mp4` (guest log) | v4 "The safety check can't live inside the program that crashes. So it lives in the one place every command has to pass: a QNX driver that owns the servo bus. Nothing else can even open it." | driver start-up, `running as uid 99`, a uid-100 client gets `Permission denied` on the raw bus |
| 5 | 0:37 | `clips/cons-5324.mp4` | v5 "Before the motors are switched on, it reads both views of every joint, and clears the hidden turn itself." | `hidden turn count: present 2120, extended 6216` then the clear |
| 6 | 0:45 | `clips/goal_torque_off.mp4` (half speed) | v6 "Torque off. A goal goes out, and the servo quietly switches itself back on. Here, that goal never reaches the bus." | "firmware: torque ON" marker on the left; right stays limp |
| 7 | 0:56 | `clips/cons-3585.mp4` | — | `REFUSED EPERM GOAL_TORQUE_OFF ... (lerobot #3585)` |
| 8 | 1:00 | `clips/stall.mp4` (real time) | v7 "Now the hard one. The policy pushes the shoulder into a block." · v9 at +8 s "Then it freezes. ... the driver noticed the silence, and let go." | both push; the policy is SIGSTOPped; left load pinned red, right holds (HOLD) |
| 9 | 1:19 | `clips/cons-5372.mp4` | — | `controller pid N lost (heartbeat missed): applying HOLD` |
| 10 | 1:24 | `clips/stall_push.mp4` | v10 "And if the policy is still running, still pushing? The driver backs the joint off two degrees, and stops taking its orders." | left keeps pushing; right backs off |
| 11 | 1:35 | `clips/cons-push.mp4` | — | `STALL load ... backed off 23 ticks`, `REFUSED EAGAIN JOINT_STALLED`, `policy kept pushing: 63 goal writes refused` |
| 12 | 1:41 | `stills/scoreboard.png` (late reveal) | — | 4 rows, missed 3/3 vs caught 3/3 |
| 13 | 1:46 | `stills/name.png` | v12 "Now the arm's safety doesn't depend on my code staying alive." | `/dev/sts3215 · QNX 8.0 · QEMU x86_64 + simulated STS3215 bus` |

**Which driver build the film shows:** the committed runs in `results/` (`qemu-*.log`, traces), made before the
fuzzing fixes. The final driver was re-run the same way (`results/current-driver/summary.txt`) and gives the same
counts in every row, so the film was not re-rendered. The changes since (strict parsing, devctl size checks, the
gripper's step measured from the previous goal) don't touch anything on screen.

**On-screen disclosure** (required, the rules ask for the device it runs on): every arm shot's header reads
"simulated STS3215 bus · QNX 8.0 in QEMU", every console header reads "QNX 8.0 in QEMU x86_64 · simulated STS3215
bus", and the name card repeats it. The rest (AI voice, half speed, joined takes, narrator's framing) is in the
upload text and `film/AUDIT.md`.

**Render (offline, no API calls; only when asked):**
```sh
.venv/bin/python film/make_film.py --check    # every input present: narration cache film/vo/, logs + markers, traces
film/build.sh                                 # clips and stills from results/ -> out/film/
.venv/bin/python film/make_film.py            # -> out/film/sts3215-cutb.mp4; copy it to film/ when it changes
```
Inputs: `results/trace-*.jsonl.gz`, `results/qemu-*.log`, `results/qemu-latest.txt`, `film/vo/*.mp3` (AI narration,
cached per line by text hash; changing a line's text is the only thing that calls the TTS API again).

**Checks done on the current cut:** length 1:52; contact sheet read by eye (rows fill in late, red only on
refusals/faults, disclosure on every shot); the voice track transcribed back by speech-to-text matches the script
line for line. Not done: a viewing by someone who hasn't seen the project (stranger test below).

**Stranger test (for a human viewer):**
- Is the problem felt within about 10 s? (the left arm's swing lands by 0:15)
- Repeatable line: "The safety check can't live inside the program that crashes."
- Is the strong example (#5372) seen through to the end: frozen policy, then a policy that keeps pushing?
- Does the twist (the policy freezes and the right side simply holds) still surprise?

## Cut A (after the hardware session): the plan

Same story with real arm footage (★) once `HARDWARE-BRINGUP.md` has passed. Until then, nothing in Cut A is recorded.

### Choices (both cuts)
- **Hook:** a lived moment, then the **twist in the middle**: the client is killed and nothing bad happens. Don't
  hint at "even if it crashes" in the title or the first 30 s.
- **Register and music:** focused, slightly tense bench-at-night calm. Cut B has no music. For Cut A, any music must
  have a licence that allows it, credited in the upload text and AUDIT.md.
- **Voice:** calm, low, first-person maker voice, unhurried; an engineer talking to a friend at the bench. Not hype.
- **Narration share:** about 50 %. The servo whine, the load bar and the driver's own log lines ("controller lost
  (heartbeat missed): applying HOLD", "REFUSED EPERM GOAL_TORQUE_OFF") carry the middle; captions in monospace.
- **Tech in the story:** yes, because the insight is technical. Name exactly three pieces inside the story: a QNX
  resource manager (the one path every command takes), the kernel telling it a client died, and `slm` restarting it.
  Everything else goes in the write-up.
- **Nearest reference:** Aevy short (first-person cold open, one insight, end on a choice). Borrow the late reveal
  from Maga: show the scoreboard totals only near the end.
- **Footage to capture:** ★ real arm on the bench, side-lit, dark room; screen recordings of two QEMU consoles side by
  side; the scoreboard overlay. Film each ★ shot during the HARDWARE-BRINGUP step that produces it: beat 6 (right
  side) ↔ 2.6, beat 7 ↔ 3.3-3.4, beats 8-10 ↔ 4.2-4.4, beat 11 ↔ 6.5. The left-side #5324 lunge (beats 2 and 6)
  has no checklist step: 2.3 only reads the hidden turn. Driving into it unguarded is a separate decision on the
  day, at reduced torque (0.4). Record the console at the same time so the on-screen log lines are that take's own.

### Beats → shots (Cut A)

| # | t | Beat | Line (spoken / caption) | Picture | Sound |
|---|---|---|---|---|---|
| 1 | 0:00 | Moment | "Midnight. I've just freed a cable on the wrist, by hand. Now I press run." | ★ close-up: hand nudges the wrist through its travel, then a finger hits Enter on the policy terminal | room tone, keyboard |
| 2 | 0:08 | Failure 1 (#5324) | caption: `present 1971 · real 6067` / "The servo kept a turn I never saw." | ★ left half: the wrist lunges the long way round; overlay of the #5324 load trace 56 → 508 | servo whine, abrupt |
| 3 | 0:20 | Why it fails | "Every program that talks to these servos has to know every trap, and its checks die with it." | three terminals (policy, teleop, calibration) each with an arrow straight to one bus line | music in, low |
| 4 | 0:32 | Insight | "So I moved the checks to the one place every command has to pass." | the architecture diagram from the README animates: many clients → `/dev/sts3215` → bus | pulse |
| 5 | 0:45 | Split screen opens | captions: `stock LeRobot` · `/dev/sts3215` | ★ two arms, or one arm with A/B takes cut side by side; scoreboard strip at the bottom, empty | |
| 6 | 0:50 | #5324 replay | right console: `hidden turn count ... cleared` | ★ left lunges; right: torque on, joint holds still | left whine, right silence |
| 7 | 1:05 | #3585 | right console: `REFUSED EPERM GOAL_TORQUE_OFF ... (lerobot #3585)` | ★ torque off on both; a goal is written; left joint stiffens and swings; right stays limp | |
| 8 | 1:20 | Strong example starts (#5372) | "Now the hard one. The policy pushes the wrist into a block..." | ★ foam block; both wrists press into it; load bars climb to the ceiling of the reduced Torque_Limit (about 20 %, bench safety, HARDWARE-BRINGUP 4.1) | whine builds |
| 9 | 1:32 | **Twist**: client frozen | caption: `kill -STOP <policy>` | terminal: the command typed on both sides | music cuts to silence |
| 10 | 1:36 | Left keeps pushing / right lets go | right console: `controller ... lost (heartbeat missed): applying HOLD` | ★ left load bar pinned red, whine; right joint holds where it is, load bar falls | left whine only |
| 11 | 1:50 | Kill it outright | caption: `kill -9 <policy>` · "Dead process. The arm doesn't care." | ★ right side holds; hand lifts the block out | quiet |
| 12 | 2:00 | Proof at scale (late reveal) | scoreboard fills: `hidden turn   missed 3/3 · caught 3/3` etc. | scoreboard full frame, monospace green; footnote: "scoreboard: QEMU + STS3215 simulator, ground-truth scoring" | pulse back |
| 13 | 2:08 | Resolution | "Now the arm's safety doesn't depend on my code staying alive." | ★ lights off, the arm holding pose, a terminal still running | music resolves |
| 14 | 2:15 | Name | `/dev/sts3215 · QNX 8.0 · Raspberry Pi 5` (+ "scoreboard: QEMU + simulator") | name card over the held frame | end |

Scoreboard text (the counts come from the run you show, never typed by hand):
```
FAULT                    STOCK LEROBOT      /dev/sts3215
hidden turn    #5324     missed  N/N        caught  N/N
torque re-on   #3585     missed  N/N        caught  N/N
stalled joint  #5372     missed  N/N        caught  N/N
still pushing  #5372     missed  N/N        caught  N/N
```
Generate it with `.venv/bin/python demo/scoreboard.py results/qemu-latest.txt` (text) or `.venv/bin/python demo/overlay.py` (images in
`ui/screenshots/`), or from a hardware log in the same format. Use the same N in every row.

### Cut A disclosures (on screen and in the upload text)
- Header on every shot: the device it runs on (Raspberry Pi 5 + SO-101, or QEMU + simulator for the scoreboard).
- Voice and music: if AI or licensed, say so.
- A/B side-by-side arm shots are separate takes on the same arm, cut together.
- Reduced servo torque during the unguarded takes (bench safety).
- Credits: lerobot #5324 author, #3585 reporters, bluvtx09 (#5372 measurements and the back-off idea).
- No QNX timing or performance figures anywhere.
