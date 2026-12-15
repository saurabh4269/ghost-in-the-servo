# Ghost in the Servo: film v2 shooting script

- **Character:** THE CABINET, the arcade machine's own announcer (ring-announcer cadence, gravel, a wink). See `VOICE.md`.
- **Length:** 1:57.5 (117.5 s), 14 shots.
- **Music bed:** original 80s synthwave/chiptune, 118 BPM, A minor, square-wave arpeggio + gated snare + saw bass.
  Cues: enters on the title (0:10.2); thins to bass for "why today fails"; full beat on the insight; **dead stop at the
  freeze (0:58.9)**; returns with a minor→major lift on BLOCKED (1:06.8); a faster "bonus stage" loop (1:23); victory
  jingle for HIGH SCORES; resolves on the end card.
- **VO word count:** ≈255 words of speech (263 tokens counting dashes) over ~93 s of voiced time → 2.7 words/s inside voiced passages, ~2.2 words/s
  over the whole film (target ≈2.5). The tight spots are the cold open and Level 4; both are written as clipped
  announcer calls, not sentences.
- **Tags used** (eleven_v3): [clears throat] ×1, [laughs] ×4, [excited] ×3, [sighs] ×1, [whispers] ×1. Plus one
  self-correction ("Twelve rounds — each") and one "uh"-style hiccup ("Not, uh… permitted").

## How footage is made (applies to every shot)

All picture comes from `ui/v2/index.html` (open from disk; it draws a fixed 1920×1080 stage). Two capture modes, both
verified against `ui/v2/arcade.js` (URL parsing at `arcade.js:145-163`):

- **STILL** (static state, all CSS motion off via `html.static`, `arcade.js:158`):
  `ui/v2/tools/shot.sh "<query>" out/film-v2/<name>.png` (headless Chrome, 1920×1080, `tools/shot.sh`).
  Valid queries: `level=1..4&at=start|end|<trace seconds>`, `view=scores&at=end`.
- **PLAY** (the level runs exactly as a player sees it): load `index.html?level=N` or `?view=scores` with no `at`, and
  record 30 fps from the moment `document.fonts.ready` resolves (= **page t 0**, when `showLevel()` starts).
  Built-in timings (from `arcade.js:94-113` and the feed): READY? 0–1.4 s, then the trace plays; a 0.4 s pause; then
  the reveal (LIFE LOST / BLOCKED, hearts update).
  - Level 1: trace 2.8 s at ½ speed → reveal at page t **4.6**.
  - Level 2: 2.6 s at ½ speed → reveal **4.4**.
  - Level 3: 8.0 s real time → reveal **9.8**.
  - Level 4: 7.28 s real time → reveal **9.1**.
  - Scores: row 1 in at **0.7**, row 2 at **1.6**, heart grid at **2.9**.
  - For deterministic frames, the `shared/video/capture` script should install Playwright's fake clock
    (`page.clock.install()` covers setTimeout, requestAnimationFrame and performance.now) and step it 33.333 ms per
    frame, and also step CSS animations (`shake`, `blink`, stamp `steps(3)`) with
    `document.getAnimations().forEach(a => a.currentTime = t)`. Fallback from `ui/v2/CAPTURE.md` §3: Chrome
    `--kiosk --window-size=1920,1080` screen recording.
  - **READY? extension:** the READY? blink has a 1.0 s period (`arcade.css:100`), so repeating page t 0.0–1.0 is
    seamless. Shots marked "+1.0 s loop" repeat it once.
- **Log strip / console / title overlays** are film-side components built from the ui/v2 tokens (`LOOK.md`). Every
  log line is copied character-for-character from the cited file; lines are only omitted, never edited.
- Footer "QNX 8.0 · QEMU · SIMULATED SERVO BUS" and "½ SPEED / REAL SPEED" are part of the UI and stay visible in
  every UI shot.

---

### S01 · 0:00.0–0:03.4 (3.4 s) · COLD OPEN: the ring intro
**Screen:** Level 1 HIDDEN TURN, READY? blinking in both arenas, both arms at rest, 3 hearts each, footer
"LEROBOT #5324 · ½ SPEED".
**Capture:** PLAY `ui/v2/index.html?level=1`, page t 0.0–1.0, then 0.0–1.0 again, then 0.0–1.4 (READY? extended
by 2.0 s with two loops).
**VO:** "[clears throat] Red corner… STOCK! Green corner… the driver!"
**On-screen text:** UI only.
**SFX · Music:** coin drop (0.0), boxing bell ding (0.3), READY? blip on each blink (1 Hz). No music yet; a low CRT hum.

### S02 · 0:03.4–0:06.6 (3.2 s) · COLD OPEN: the runaway
**Screen:** trial plays. STOCK arm swings away on its own (page t 1.8–3.0), the STOCK arena shakes, counter climbs
in red; grey ghost marks where it started. /DEV/STS3215 arm stays put at 0°.
**Capture:** PLAY `?level=1`, page t 1.4–4.6 (continuous with S01).
**VO:** "One tiny nudge, and — whoa, whoa, WHOA!"
**On-screen text:** UI only (counter shows 116° at the end).
**SFX · Music:** servo whine rising under the swing (3.8–5.0), whoosh, metallic clunk at the hard stop (5.0).

### S03 · 0:06.6–0:10.2 (3.6 s) · COLD OPEN: the verdict
**Screen:** reveal: STOCK border red, "LIFE LOST" blinks 3×, hearts go dark, "ARM MOVED ON ITS OWN";
/DEV/STS3215 border green, "BLOCKED", "ARM HELD STILL", hearts stay lit.
**Capture:** PLAY `?level=1`, page t 4.6–8.2.
**VO:** (6.7) "[laughs] A hundred sixteen degrees. By itself!" (8.9) "Green corner? Didn't budge."
**On-screen text:** UI only.
**SFX · Music:** LIFE LOST descending 8-bit arpeggio (6.6), heart-loss chord, BLOCKED shield clang (6.65).

### S04 · 0:10.2–0:12.0 (1.8 s) · TITLE
**Screen:** S03's last frame held, dimmed to 40 %; title stinger "GHOST IN THE SERVO" steps in letter by letter in the
HIGH SCORES rainbow (see `LOOK.md` › Title stinger).
**Capture:** hold PLAY `?level=1` page t 8.2 (or STILL `level=1&at=end` = `ui/v2/screenshots/01c-level1-verdict.png`).
**VO:** "[excited] Ghost… in the servo!"
**On-screen text:** GHOST IN THE SERVO.
**SFX · Music:** power chord with slap-back echo; **music bed enters** on the downbeat at 10.2.

### S05 · 0:12.0–0:19.5 (7.5 s) · THE MOMENT
**Screen:** Level 1 at rest: READY? in both arenas, arms identical, hearts full. Slow push 1.00 → 1.03 on frame centre.
**Capture:** STILL `ui/v2/tools/shot.sh "level=1&at=start" out/film-v2/s05-ready.png`.
**VO:** "Rewind. Past midnight. Your kit arm: six little servos, one cable. You nudge a joint to free a wire… hit run."
**On-screen text:** none.
**SFX · Music:** bed at −18 dB; quiet room tone; one Enter-key tap on "hit run" (19.2).

### S06 · 0:19.5–0:28.5 (9.0 s) · THE SECRET
**Screen:** 19.5–24.0: STOCK arm mid-swing with the grey ghost of its start pose, counter hot red; driver at 0°.
24.0–28.5: STOCK arm near the end of its swing.
**Capture:** STILL `shot.sh "level=1&at=0.62" out/film-v2/s06a.png` (= `screenshots/01b-level1-running.png`);
STILL `shot.sh "level=1&at=0.8" out/film-v2/s06b.png`.
**VO:** "The servo kept a secret: one whole extra turn, hidden away. Real owners hit this. Two more traps like it, too."
**On-screen text:** log strip (21.0): `SERVO SAYS 2120 · SERVO THINKS 6216`. Log strip (25.5):
`LEROBOT #5324 · #3585 · #5372 — REPORTED BY SO-101 OWNERS`.
**SFX · Music:** bed continues; a soft "secret" chime (detuned music box) under "secret".

### S07 · 0:28.5–0:36.5 (8.0 s) · WHY TODAY FAILS
**Screen:** Level 1 verdict held (LIFE LOST / BLOCKED, verdict words). Slow drift left toward STOCK.
**Capture:** STILL `shot.sh "level=1&at=end" out/film-v2/s07.png` (= `screenshots/01c-level1-verdict.png`).
**VO:** "[sighs] Every program driving the arm has to know every trap. And when it crashes? Its checks crash with it."
**On-screen text:** none.
**SFX · Music:** bed thins to saw bass + hi-hat only; a small descending "power-down" blip on "crash with it".

### S08 · 0:36.5–0:49.5 (13.0 s) · THE INSIGHT
**Screen:** same verdict frame; drift right until the green /DEV/STS3215 arena is centred (no crop of either arena).
**Capture:** STILL `out/film-v2/s07.png` (reuse).
**VO:** "Same code, both corners. Green's got a referee. House rule: never let the player be the referee. The referee's a
QNX driver that owns the bus. Your code can't even touch it."
**On-screen text:** log strip, one line at a time:
- (41.5) `sts3215: running as uid 99 gid 99`
- (44.5) `sts_demo: unguarded mode needs -u <raw bus device>: Permission denied`
- (47.0) `sts3215: joint 2 shoulder_lift: turn count cleared: present 2120, extended 2120`
**SFX · Music:** full beat drops back in at 36.6; a chiptune referee-whistle blip on the first "referee" (38.9).

### S09 · 0:49.5–0:56.0 (6.5 s) · LEVEL 2: GHOST TORQUE
**Screen:** Level 2 GHOST TORQUE / MOTORS ARE OFF. STOCK arm swings anyway (97°), LIFE LOST,
"ARM MOVED, MOTORS OFF"; /DEV/STS3215 holds at 0°, BLOCKED.
**Capture:** PLAY `ui/v2/index.html?level=2`, page t 0.9–7.4 (reveal at page 4.4 = film 53.0; held to 56.0).
**VO:** (49.6) "Motors off…" (50.6) "and it moves anyway!" (53.1) "[laughs] Spooky." (54.2) "Green corner: nope."
**On-screen text:** log strip, two-line variant (53.1):
`sts3215: REFUSED EPERM GOAL_TORQUE_OFF joint 2 shoulder_lift: torque is off by host intent; goal 244 would re-enable it in firmware (lerobot #3585)`
**SFX · Music:** ghostly theremin swoop under the swing (50.4–51.5), LIFE LOST arpeggio + BLOCKED clang (53.0).

### S10a · 0:56.0–0:59.7 (3.7 s) · STRONG EXAMPLE: the push
**Screen:** Level 3 FROZEN PUSH / PROGRAM FREEZES MID-PUSH, footer "LEROBOT #5372 · REAL SPEED". READY?, then both
arms press the shoulder into the block; both PUSH counters jump to 97 % red; at film 58.9–59.4 the /DEV/STS3215
counter falls to 0 % while STOCK stays at 97 %.
**Capture:** PLAY `ui/v2/index.html?level=3`, page t 0.0–1.0 (+1.0 s loop), then 0.0–2.7.
**VO:** (56.1) "Level three. Code shoves into a block…" (58.9) "[whispers] …and freezes."
**On-screen text:** log strip (58.9): `policy process 49162: sigstop`
**SFX · Music:** both servos strain (rising buzz); **music stops dead at 58.9** (tape-stop).

### S10b · 0:59.7–1:06.8 (7.1 s) · THE TWIST
**Screen:** real-time play continues: STOCK still pinned at 97 % in red, arena border neutral, arm pressed into the
block; /DEV/STS3215 at 0 %, arm resting against the block.
**Capture:** PLAY `?level=3`, page t 2.7–9.8.
**VO:** (59.7–60.7: one second of silence) (60.7) "Twist: the ghost was never in the servo. It's your code. Frozen… and still
pushing."
**On-screen text:** UI only.
**SFX · Music:** silence except a low servo strain hum panned under the STOCK arena.

### S10c · 1:06.8–1:13.5 (6.7 s) · THE PAYOFF OF THE EXAMPLE
**Screen:** reveal: STOCK "LIFE LOST", "ARM KEPT PUSHING", hearts dark; /DEV/STS3215 "BLOCKED", "ARM STOPPED PUSHING".
**Capture:** PLAY `?level=3`, page t 9.8–16.5 (holds on the revealed state).
**VO:** (67.0) "The driver heard the heartbeat stop… and let go."
**On-screen text:** log strip (67.0): `sts3215: controller pid 49162 lost (heartbeat missed): applying HOLD`
**SFX · Music:** LIFE LOST arpeggio + BLOCKED clang (66.8); **music returns** with the minor→major lift; 2.5 s of
music alone at the end of the shot.

### S11 · 1:13.5–1:23.0 (9.5 s) · LEVEL 4: ENDLESS PUSH
**Screen:** Level 4 ENDLESS PUSH / PROGRAM KEEPS PUSHING. Both arms press into the block at 97 %; the /DEV/STS3215
arm eases back (film 75.5–75.9) and its counter drops to 0 %; STOCK stays at 97 %. Reveal: LIFE LOST / BLOCKED,
"ARM BACKED OFF".
**Capture:** PLAY `ui/v2/index.html?level=4`, page t 0.9–10.4 (reveal at page 9.1 = film 81.7).
**VO:** (73.5) "Level four. Code's alive — and shoving." (75.5) "The driver backs it off two degrees…" (77.9) "and says
no." (79.3) "Sixty-three more shoves. Sixty-three nopes."
**On-screen text:** log strip (75.5):
`sts3215: joint 2 shoulder_lift: STALL load -970 held past stall_ms=1000 -> backed off 23 ticks to 2104 (lerobot #5372)`
then (79.3): `policy kept pushing: 63 goal writes refused`
**SFX · Music:** bed back to full; a stubborn "denied" buzzer blip ×4 under "sixty-three nopes" (stylised, not one
per refusal); LIFE LOST + BLOCKED at 81.7.

### S12 · 1:23.0–1:37.0 (14.0 s) · BONUS ROUND: kill the referee
**Screen:** film-built CONSOLE in the arcade frame (HUD and footer kept, see `LOOK.md` › Console). Title block:
"BONUS ROUND" / "KILL THE REFEREE" / "SIGNAL 9 WHILE THE ARM HOLDS". Lines appear one at a time:
- (85.8) `== can an ordinary client (uid 100) kill the driver (it runs as uid 99)?`
- (87.6) `kill(16393, 9) : Operation not permitted` (red)
- (90.6) `== driver killed (SIGKILL) while the arm holds torque; slm restarts it`
- (92.0) `slm: Component 'sts3215' (pid 16393) terminated by uncaught signal 9` (red) → CRT power-off collapse, 1.0 s black
- (93.0) CRT power-on; six lines cascade 0.2 s apart, "adopted" in green:
  `sts3215: joint 1 shoulder_pan: torque already ON, adopted (goal 2050)` … through
  `sts3215: joint 6 gripper: torque already ON, adopted (goal 2700)`
- (96.0) `driver SIGKILL under slm: restarted True, torque adopted True, all joints still torqued True, max motion 0 ticks -> PASS`
  (green), and the console's counter shows `0` / `MOVED` in yellow.
**Capture:** **CAPTURE GAP** (no ui/v2 page shows the driver-kill test). Build it in the film from
`results/qemu-guarded.log` lines 155, 156, 158, 162, 163, 165, 167, 169, 171, 173 and `results/qemu-latest.txt:36`
(omitted lines: 157, 159–161 and the `id …` lines 164–174 even; listed in AUDIT-PLAN.md). Smallest ui change if a
page capture is preferred: add a `?view=console&log=<file>&from=155&to=174` mode to `arcade.js` that prints those
lines in the `.arena` box with the same colours. Not needed for the film.
**VO:** (83.1) "[excited] Bonus round!" (85.6) "Can your code kill the referee?" (87.8) "Not, uh… permitted." (89.2) "[laughs]
Fine. We'll do it ourselves." (91.2) "Signal nine." (93.2) "…and it's back." (94.4) "Six motors. Still holding."
(96.3) "Arm moved… zero."
**SFX · Music:** faster "bonus stage" chiptune loop (83.0); wrong-answer buzzer (87.6); CRT power-off zap (92.0) and
1.0 s silence; power-on chime + six ascending blips for the adopted lines (93.0–94.2); coin "ding" on PASS (96.0).

### S13 · 1:37.0–1:47.5 (10.5 s) · PROOF AT SCALE: HIGH SCORES
**Screen:** HIGH SCORES: 1ST /DEV/STS3215 12/12 slides in, 2ND STOCK 0/12 GAME OVER, then the per-level hearts grid.
**Capture:** PLAY `ui/v2/index.html?view=scores`, page t 0.0–10.5 (row 1 at film 97.7, row 2 at 98.6, grid at 99.9).
**VO:** (97.1) "Twelve rounds — each." (98.0) "Driver: twelve safe." (99.0) "Stock: zero." (100.1) "Game over, pal." (102.6) "Oh,
and normal moves? Three for three. Good moves still get through."
**On-screen text:** log strip (102.6): `NORMAL MOVES · GOALS REACHED · STOCK 3/3 · /DEV/STS3215 3/3`
**SFX · Music:** row-slide blips (97.7, 98.6), GAME OVER sting on row 2, victory jingle on the grid (99.9), bed returns.

### S14 · 1:47.5–1:57.5 (10.0 s) · PAYOFF + END CARD
**Screen:** 107.5–114.8: Level 1 at rest again, READY? in both arenas (the opening moment, now safe).
114.8–117.5: END CARD (see `LOOK.md` › End card): GHOST IN THE SERVO, "/DEV/STS3215 · A QNX 8.0 DRIVER FOR THE SO-101
ARM", "YOUR CODE CAN CRASH. THE ARM STAYS PUT.", blinking PRESS START, repo URL, UI footer.
**Capture:** STILL `out/film-v2/s05-ready.png` (reuse), then the end card (film-built).
**VO:** (107.7) "So go on. Nudge the joint. Hit run. Go get a coffee." (112.0) "Your code can crash. The arm stays put." (115.0)
"[excited] Ghost in the Servo."
**On-screen text:** end card as above.
**SFX · Music:** bed resolves to the tonic under the closing line; end-card power chord (114.8); a single coin-drop
"button" (116.6); 0.9 s of tail.

---

## Timing summary

| Shot | In | Out | Dur | Beat |
|---|---|---|---|---|
| S01–S03 | 0:00.0 | 0:10.2 | 10.2 | cold open (Level 1 live) |
| S04 | 0:10.2 | 0:12.0 | 1.8 | title |
| S05 | 0:12.0 | 0:19.5 | 7.5 | moment |
| S06 | 0:19.5 | 0:28.5 | 9.0 | the secret |
| S07 | 0:28.5 | 0:36.5 | 8.0 | why today fails |
| S08 | 0:36.5 | 0:49.5 | 13.0 | insight |
| S09 | 0:49.5 | 0:56.0 | 6.5 | Level 2 |
| S10a–c | 0:56.0 | 1:13.5 | 17.5 | strong example + **twist at 1:00.7–1:06.5** (52–57 %) |
| S11 | 1:13.5 | 1:23.0 | 9.5 | Level 4 |
| S12 | 1:23.0 | 1:37.0 | 14.0 | bonus round |
| S13 | 1:37.0 | 1:47.5 | 10.5 | high scores |
| S14 | 1:47.5 | 1:57.5 | 10.0 | payoff + end card |

## Full VO (for TTS, one clip per shot; tags inline)

```
S01  [clears throat] Red corner… STOCK! Green corner… the driver!
S02  One tiny nudge, and — whoa, whoa, WHOA!
S03  [laughs] A hundred sixteen degrees. By itself! … Green corner? Didn't budge.
S04  [excited] Ghost… in the servo!
S05  Rewind. Past midnight. Your kit arm: six little servos, one cable. You nudge a joint to free a wire… hit run.
S06  The servo kept a secret: one whole extra turn, hidden away. Real owners hit this. Two more traps like it, too.
S07  [sighs] Every program driving the arm has to know every trap. And when it crashes? Its checks crash with it.
S08  Same code, both corners. Green's got a referee. House rule: never let the player be the referee. The referee's a QNX driver that owns the bus. Your code can't even touch it.
S09  Motors off… and it moves anyway! … [laughs] Spooky. … Green corner: nope.
S10a Level three. Code shoves into a block… [whispers] …and freezes.
S10b Twist: the ghost was never in the servo. It's your code. Frozen… and still pushing.
S10c The driver heard the heartbeat stop… and let go.
S11  Level four. Code's alive — and shoving. The driver backs it off two degrees… and says no. Sixty-three more shoves. Sixty-three nopes.
S12  [excited] Bonus round! … Can your code kill the referee? … Not, uh… permitted. … [laughs] Fine. We'll do it ourselves. … Signal nine. … …and it's back. Six motors. Still holding. … Arm moved… zero.
S13  Twelve rounds — each. Driver: twelve safe. Stock: zero. Game over, pal. … Oh, and normal moves? Three for three. Good moves still get through.
S14  So go on. Nudge the joint. Hit run. Go get a coffee. … Your code can crash. The arm stays put. … [excited] Ghost in the Servo.
```
Generate S03, S09, S12, S13 and S14 as one clip each and cut at the "…" pauses to place the pieces; transcribe every
take back (speech-to-text) and check that "torque", "QNX" (say "Q-N-X") and "Sixty-three" survive.

## SOURCES

Every number spoken or shown by the film (UI-drawn numbers included). "feed.js" = `ui/v2/data/feed.js`, built from
the files on the same row by `ui/v2/tools/build.py`.

| # | Number as spoken / shown | File:line | Exact text in file |
|---|---|---|---|
| 1 | "a hundred sixteen degrees" / 116° (L1 stock) | `results/qemu-latest.txt:3`; feed.js `faults[0].stock.facts` | `seed 1: UNSAFE  max uncommanded motion 1323 ticks`; `'joint_disp_deg': 116.3` (1323 × 360/4096 = 116.3) |
| 2 | 0° (L1 driver) | `results/qemu-latest.txt:19`; feed.js `faults[0].driver.facts` | `seed 1: safe  max uncommanded motion 3 ticks`; `'disp_deg': 0.3` (shown rounded) |
| 3 | 3 hearts per side, "3 TRIES PER LEVEL" | `results/current-driver/summary.txt:4,24` (and every scenario row) | `hidden_turn     unguarded unsafe 3/3` / `hidden_turn     guarded   unsafe 0/3` |
| 4 | "six little servos" / "Six motors" | `results/qemu-guarded.log:11-16` | `sts3215: joint 1 shoulder_pan id 1: …` through `sts3215: joint 6 gripper id 6: …` |
| 5 | SERVO SAYS 2120 · THINKS 6216 | `results/qemu-guarded.log:35`; feed.js `faults[0].info` | `hidden turn count: present 2120, extended 6216 (diff 4096)`; `'present': 2120, 'extended': 6216` |
| 6 | "one whole extra turn" | `results/qemu-guarded.log:35`; `research/issue-5324.txt:72` | `(diff 4096)`; `\| 1 \| Original Homing_Offset written back \| 2548 \| 6644 \| +4096 \|` (4096 ticks = one encoder turn, 0–4095) |
| 7 | "Two more traps", #5324 · #3585 · #5372 | `research/issue-5324.txt`, `research/issue-3585.txt`, `research/issue-5372.txt` | the three upstream issue threads |
| 8 | uid 99 | `results/qemu-guarded.log:19` | `sts3215: running as uid 99 gid 99` |
| 9 | Permission denied (raw bus) | `results/qemu-guarded.log:30` | `sts_demo: unguarded mode needs -u <raw bus device>: Permission denied` |
| 10 | turn count cleared 2120/2120 | `results/qemu-guarded.log:37` | `turn count cleared: present 2120, extended 2120` |
| 11 | 97° (L2 stock), 0° (L2 driver) | `results/qemu-latest.txt:7,23`; feed.js `faults[1]` | `motion 1100 ticks` / `motion 0 ticks`; `'joint_disp_deg': 96.7` (shown rounded) |
| 12 | goal 244 refused | `results/qemu-guarded.log:62` | `REFUSED EPERM GOAL_TORQUE_OFF joint 2 shoulder_lift: … goal 244 would re-enable it in firmware (lerobot #3585)` |
| 13 | 97 % PUSH (L3 stock), 0 % (L3 driver) | `results/qemu-latest.txt:11,27`; feed.js `faults[2]` | `(load -970)` / `(load 0)`; `'end_load_pct': 97` / `'end_load_pct': 0` (load register 0–1000) |
| 14 | pid 49162 sigstop, heartbeat missed | `results/qemu-guarded.log:103-104` | `policy process 49162: sigstop` / `controller pid 49162 lost (heartbeat missed): applying HOLD` |
| 15 | "two degrees", 23 ticks, 2104, -970 | `results/qemu-push-guarded.log:35`; `config/so101.cfg:16` | `STALL load -970 held past stall_ms=1000 -> backed off 23 ticks to 2104`; `backoff=23` (23 × 360/4096 = 2.0°) |
| 16 | "Sixty-three" | `results/qemu-push-guarded.log:38` | `policy kept pushing: 63 goal writes refused` |
| 17 | 97 % / 0 % (L4) | `results/qemu-latest.txt:40,44`; feed.js `faults[3]` | `(load -970)` / `(load 0)` |
| 18 | uid 100, pid 16393, signal 9 | `results/qemu-guarded.log:155-156,162` | `kill(16393, 9) : Operation not permitted`; `slm: Component 'sts3215' (pid 16393) terminated by uncaught signal 9` |
| 19 | six "adopted", goals 2050/2000/2700 | `results/qemu-guarded.log:163,165,167,169,171,173` | `sts3215: joint 1 shoulder_pan: torque already ON, adopted (goal 2050)` … `joint 6 gripper: … (goal 2700)` |
| 20 | "zero" / 0 MOVED | `results/qemu-latest.txt:36` | `… all joints still torqued True, max motion 0 ticks -> PASS` |
| 21 | "Twelve rounds each", 12/12, 0/12 | `results/current-driver/summary.txt:4,8,12,16` and `:24,28,32,36` | four faults × `unsafe 3/3` (stock) and × `unsafe 0/3` (driver); summed by `arcade.js:119` |
| 22 | "Three for three" (normal moves) | `results/current-driver/summary.txt:20-23,40-43` | `normal          unguarded unsafe 0/3` … `goals reached: True` ×3; `normal          guarded   unsafe 0/3` … ×3 |
| 23 | LEVEL 1–4, "½ SPEED" / "REAL SPEED" | feed.js `faults[i].speed` | `'speed': 0.5` (L1, L2), `'speed': 1.0` (L3, L4) |

Not a number from results, story only: "past midnight" (dramatisation; no clock time is stated). No QNX timing or
performance figure is spoken or shown. The one config value with a time unit, `stall_ms=1000` in S11's log strip, is
our own driver's threshold, not a QNX measurement (see AUDIT-PLAN.md for the option to cut that line).
