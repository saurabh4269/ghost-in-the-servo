# Ghost in the Servo, film v2: audit

The final film is `ghost-in-the-servo.mp4`. Everything below was checked against the committed files in
`projects/sts3215/` at commit `cbb4a09`. The film itself carries no disclaimers; they live here and in `UPLOAD.md`.

## The file

| Check | Result | How measured |
|---|---|---|
| Duration | **107.52 s (1:47.5)**; target 100–110 s, cap 120 s | `ffprobe` |
| Video | H.264, 1920×1080, 30 fps, yuv420p, +faststart | `qc_teaser.py` |
| Audio | AAC 48 kHz, 192 kb/s | `ffprobe` |
| Loudness | **−13.9 LUFS integrated**, LRA 5.5 LU, true peak −3.3 dBFS | `ffmpeg ebur128=peak=true` after `master.sh` |
| Black frames | 79.57–81.03 s only: the planned CRT power-off when the driver is killed | `qc_teaser.py` blackdetect |
| Silence > 1 s | none | `qc_teaser.py` |
| Frozen > 2.5 s | planned holds only: READY? loops, Level 3's real-time hold under the twist (49.6–56.8 s), the verdict frames, the end card | `qc_teaser.py` freezedetect, checked by eye |
| Speech intelligibility in the final mix | 23 of 23 lines ≥ 0.80 word match | `mixcheck.py`, see `transcript-check.md` |
| Contact sheet | `contact-sheet.jpg` (one frame every 3 s), checked by eye; transitions spot-checked in `qc/cuts.jpg` | |

## The first 10 seconds (hard cap: demo plus button-up line inside 10 s)

| Film time | Picture (real `ui/v2/index.html?level=1`, headless capture) | Sound |
|---|---|---|
| 0.00–1.00 | READY? blinking in both arenas (page 0–1 s, then repeated once) | coin drop, ring bell, two blips |
| 0.05–3.25 | READY? | "Red corner: STOCK! Green corner: the driver!" |
| 3.10–4.30 | the STOCK arm swings away by itself (counter 0° → 116°, arena shakes); the driver arm stays at 0° | servo whine, whoosh, clunk at 4.3; "One tiny nudge… whoa, whoa, WHOA!" (3.15–5.52) |
| 5.60 | reveal: STOCK **LIFE LOST** / "ARM MOVED ON ITS OWN"; /DEV/STS3215 **BLOCKED** / "ARM HELD STILL" | LIFE LOST arpeggio, BLOCKED clang; "[laughs] 116 degrees. By itself!" (5.55–8.56) |
| 8.50–**9.77** | verdict held | button-up line: "Green corner? Didn't budge." **ends at 9.77 s** |
| 9.65–9.95 | channel flip into the title | |
| 9.80–11.60 | title stinger GHOST IN THE SERVO over the dimmed verdict | power chord; "Ghost… in the servo!"; music enters |

## Every claim, mapped to its source

"feed.js" = `ui/v2/data/feed.js`, built from the files on the same row by `ui/v2/tools/build.py`.

### Spoken

| t (s) | Claim | Source | Exact text in the file |
|---|---|---|---|
| 5.6 | "116 degrees. By itself!" | `results/qemu-latest.txt:3`; feed.js `faults[0]` | `seed 1: UNSAFE  max uncommanded motion 1323 ticks`; `'joint_disp_deg': 116.3` (1323 × 360/4096) |
| 8.5 | "Green corner? Didn't budge." | `results/qemu-latest.txt:19`; feed.js | `seed 1: safe  max uncommanded motion 3 ticks`; `'disp_deg': 0.3` (UI shows 0°) |
| 17.7 | "one whole extra turn" | `results/qemu-guarded.log:35` | `hidden turn count: present 2120, extended 6216 (diff 4096)` (4096 ticks = one encoder turn) |
| 21.2 | "Real owners hit this. Two more traps like it" | `research/issue-5324.txt`, `issue-3585.txt`, `issue-5372.txt` | the three upstream LeRobot issue threads |
| 33.7 | "a QNX driver that owns the bus" | `README.md`; `results/qemu-guarded.log:19,30` | `running as uid 99 gid 99`; raw bus `Permission denied` for the client |
| 36.9 | "Your code can't even touch it" | `results/qemu-guarded.log:30`; `results/current-driver/summary.txt` | `sts_demo: unguarded mode needs -u <raw bus device>: Permission denied`; `raw bus denied to uid 100: True`. Caveat: true for an ordinary client; a root process still could (secpol drafted, not enabled: `qemu/SECPOL-NOTES.md`) |
| 38.7 | "The motors are off… and it moves anyway" | `results/qemu-latest.txt:7`; `results/qemu-guarded.log:62` | `firmware torque re-enables 1, motion 1100 ticks`; the driver's `REFUSED EPERM GOAL_TORQUE_OFF` |
| 46.6 | "shoves into a block… and freezes" | `results/qemu-guarded.log:103` | `policy process 49162: sigstop` (a real SIGSTOP to a real QNX process) |
| 50.8 | "Frozen… and still pushing" | `results/qemu-latest.txt:11` | `still pushing at end: True (load -970)` |
| 57.0 | "The driver heard the heartbeat stop… and let go" | `results/qemu-guarded.log:104`; `qemu-latest.txt:27` | `controller pid 49162 lost (heartbeat missed): applying HOLD`; `(load 0)` |
| 61.2 | "backs it off… and says no. Sixty-three times." | `results/qemu-push-guarded.log:35,38` | `… backed off 23 ticks to 2104 (lerobot #5372)`; `policy kept pushing: 63 goal writes refused` |
| 75.0 | "Not, uh… permitted." | `results/qemu-guarded.log:155-156` | `kill(16393, 9) : Operation not permitted` |
| 78.8 | "Signal nine… and it's back" | `results/qemu-guarded.log:162-163` | `slm: Component 'sts3215' (pid 16393) terminated by uncaught signal 9`, then the adopted lines |
| 78.8 | "Six motors, still holding" | `results/qemu-guarded.log:163,165,167,169,171,173` | six `torque already ON, adopted` lines |
| 78.8 | "Arm moved: zero" | `results/qemu-latest.txt:36` | `… all joints still torqued True, max motion 0 ticks -> PASS` |
| 87.2 | "Twelve rounds each. Driver: twelve safe. Stock: zero." | `results/current-driver/summary.txt:3,7,11,15` and `:23,27,31,35` | four faults × `unguarded unsafe 3/3` and × `guarded   unsafe 0/3` (12 fault trials per side) |
| 92.6 | "normal moves? Three for three." | `results/current-driver/summary.txt:19-22,39-42` | `normal          unguarded unsafe 0/3` + `goals reached: True` ×3; same for `guarded` |
| 100.1 | "Your code can crash. The arm stays put." | the tested faults plus the kill test above | scoped to the tested scenarios; not a general guarantee |

### On screen (film overlays)

| t (s) | Text | Source (copied verbatim unless noted) |
|---|---|---|
| 19.3 | SERVO SAYS 2120 · SERVO THINKS 6216 | paraphrase of `results/qemu-guarded.log:35` `present 2120, extended 6216`; also feed.js `faults[0].info` |
| 21.3 | LEROBOT #5324 · #3585 · #5372 · REPORTED BY SO-101 OWNERS | `research/issue-5324.txt`, `issue-3585.txt`, `issue-5372.txt` |
| 31.5 | NEVER LET THE PLAYER BE THE REFEREE | the film's line (no number) |
| 34.0 | `sts3215: running as uid 99 gid 99` | `results/qemu-guarded.log:19` |
| 36.8 | `sts_demo: unguarded mode needs -u <raw bus device>: Permission denied` | `results/qemu-guarded.log:30` |
| 42.4 | `sts3215: REFUSED EPERM GOAL_TORQUE_OFF joint 2 shoulder_lift: … goal 244 would re-enable it in firmware (lerobot #3585)` | `results/qemu-guarded.log:62` (full line shown) |
| 49.4 | `policy process 49162: sigstop` | `results/qemu-guarded.log:103` |
| 57.0 | `sts3215: controller pid 49162 lost (heartbeat missed): applying HOLD` | `results/qemu-guarded.log:104` |
| 66.5 | `policy kept pushing: 63 goal writes refused` | `results/qemu-push-guarded.log:38` |
| 73.4–82.2 | bonus-round console, 10 lines | `results/qemu-guarded.log` lines 155, 156, 158, 162, 163, 165, 167, 169, 171, 173 |
| 85.1 | `driver SIGKILL under slm: … max motion 0 ticks -> PASS`, counter `0 MOVED` | `results/qemu-latest.txt:36` |
| 92.6 | NORMAL MOVES · GOALS REACHED · STOCK 3/3 · /DEV/STS3215 3/3 | `results/current-driver/summary.txt:19-22,39-42` |
| 102.6 | end card: /DEV/STS3215 · A QNX 8.0 DRIVER FOR THE SO-101 ARM; github.com/saurabh4269/ghost-in-the-servo | `README.md`; the repo (private until submission) |

### On screen (drawn by the UI itself)

| Text | Source |
|---|---|
| 116° / 0° (L1), 97° / 0° (L2) | feed.js `joint_disp_deg` 116.3, 0.3, 96.7, 0.0 ← traces + `qemu-latest.txt:3,7,19,23` |
| 97 % / 0 % PUSH (L3, L4) | feed.js `end_load_pct` 97 / 0 ← `qemu-latest.txt:11,27,40,44` (`load -970` / `load 0`, load register 0–1000) |
| hearts, LIFE LOST / BLOCKED | `results/current-driver/summary.txt` per-level `3/3` / `0/3` |
| HIGH SCORES 12/12 and 0/12, per-level hearts grid | sum of the four fault rows in `summary.txt` (`arcade.js` `showScores`) |
| LEVEL 1–4, ½ SPEED / REAL SPEED | feed.js `speed` 0.5, 0.5, 1.0, 1.0 |
| footer QNX 8.0 · QEMU · SIMULATED SERVO BUS, LEROBOT #NNNN | part of the UI |

No QNX timing, latency or performance figure is spoken or shown, and there is no QNX-vs-Linux comparison. The two
driver config values with a time unit (`stall_ms=1000`, heartbeat 200/500 ms) were deliberately left off screen.

## What is real, simulated, staged or changed

**Real.**
- The driver `/dev/sts3215`, a QNX 8.0 resource manager, running in QNX 8.0 x86_64 under QEMU.
- The runs (`demo/run_qemu.py --trials 3`), scored by the host from the simulator's ground truth.
- The real SIGSTOP to the Level 3 policy, the real SIGKILL to the driver, and slm's restart.
- The three faults, reported by SO-101 owners on real arms.
- All footage is the product's own `ui/v2` page driving the committed feed. It was captured headlessly on a
  deterministic virtual clock (`capture.sh` → `shared/video/capture/capture.mjs`).

**Simulated.**
- The servo bus and the arm: the STS3215 simulator, checked against the issue authors' readings
  (`sim/REPLAY-REPORT.txt`). No hardware has been tested.
- The arm sprites are pixelated MuJoCo renders of the SO-101 model, posed from the trace (`shoulder_lift` only).
- The block in Levels 3–4 is a simulated jam.
- "Stock" is `sts_demo -m unguarded`, which replays LeRobot's call sequence on the raw bus. It is not LeRobot.

**Staged or dramatised.**
- "You", "past midnight", "nudge your robot arm to free a wire", "hit run" and "go get a coffee" dramatise the
  situation in #5324; the hand move is the simulator's.
- Corners, referee, player, levels and the bonus round are metaphors over the UI's two-player framing.
- "We'll do it ourselves": the kill is sent as root by the test script inside the guest.

**Changed.**
- **Speed:** Levels 1–2 at ½ speed, as the UI footer says; Levels 3–4 in real time. Nothing else is sped up or slowed.
- **Loops and holds.** READY? is lengthened by repeating its seamless 1 s blink cycle:
  - +1 s in the cold open;
  - 11.6–17.3 s under "Rewind…";
  - +1 s before Level 3;
  - 96.4–102.6 s in the payoff.

  The verdict frames are held:
  - Level 1's end state, 24.2–38.6 s, with a ≤ 1.035× drift;
  - the title, the Level 2 tail, the Level 3 and Level 4 tails.
- **Replay:** 17.3–24.2 s replays the same Level 1 run as the cold open (the "Rewind").
- **Joined takes:** each split screen joins two runs of the same seed, as in the UI.
- **Log lines** are character-for-character. Lines are omitted, never edited:
  - console omits `qemu-guarded.log` 157, 159–161 and the per-joint `id …` lines 164–174 (even);
  - the Level 4 STALL line (`qemu-push-guarded.log:35`) is not shown.
- **Bonus-round console:** film-built in the ui/v2 style; the product has no such page. Its footer says "REPLAYED
  FROM LOG".
- **Voice edits:** c01–c04 are played 1.12× faster with pitch kept, so the cold open fits 10 s. Long pauses are
  capped. c18 comes from a second take of the same voice and settings.

**No ui/v2 changes were needed.** Every shot uses existing URLs (`?level=1..4`, `?view=scores`, and
`level=1&at=start|0.62|end`).

## Production

- **Voice:** ElevenLabs `eleven_v3`, library voice "Andrew - Fifties Announcer", with audio tags (clears throat,
  laughs, sighs, hiccup, coughs, whispers, excited). Every clip was checked dry and in the final mix
  (`transcript-check.md`).
- **Music and SFX:** original, generated with the ElevenLabs music (`music_v1`) and sound-effects APIs (prompts in
  `build_timeline.py`, `sfx.txt` and the logs). The music was checked instrumental by speech-to-text
  ("[upbeat music]").
- **Fonts and icons:** Press Start 2P and VT323 (OFL 1.1) and pixelarticons (MIT), copied from `ui/v2/assets`.
- **Render:** Remotion 4.0.550 on a burst Azure VM (Standard_D16as_v5, Spot, 5 min, ≈ ₹0.6), via
  `shared/video/prajna/render.sh -b burst`. Prajna wasn't used: `prajna doctor` reported its login paused.
- **Audio master:** `master.sh` (peak limiter, then two-pass loudnorm to −14 LUFS / −1.5 dBTP; video copied).
- No "made with" credits and no AI or tool mentions appear in the film.

## How to rebuild

```sh
cd projects/sts3215/film/v2
./capture.sh                              # headless ui/v2 frames -> remotion/public/gits/shots
python3 vo/assemble.py                    # final VO from the cached takes
python3 build_timeline.py                 # every cue -> remotion/public/gits/timeline.json
cd ../../../.. && shared/video/prajna/render.sh -b burst -c 16 --lufs off -p projects/sts3215/film/v2/remotion GhostInTheServo projects/sts3215/film/v2/render/ghost-raw.mp4
cd projects/sts3215/film/v2 && ./master.sh render/ghost-raw.mp4 ghost-in-the-servo.mp4 && python3 mixcheck.py ghost-in-the-servo.mp4 qc/mixcheck.md
```

## Open items

- The end card shows `github.com/saurabh4269/ghost-in-the-servo`. Make the repo public before the video goes live.
- Not yet heard by a human. Choices were made from transcripts and level measurements. Points to listen for:
  - the voice's character fit;
  - the hiccup (c11) and the cough (c18) sound natural;
  - the 1.12× cold-open tempo.
- 24.2–38.6 s holds Level 1's verdict for 14 s. The drift, three log strips and the rainbow "referee" card carry
  it, but it is the film's slowest stretch.
- `SUBMISSION-FORM.md` said the video is 1:52; fixed to 1:48 (commit 12608af).
