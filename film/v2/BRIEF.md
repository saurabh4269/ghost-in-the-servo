# Story brief: Ghost in the Servo (film v2)

Project in one line (checked against README.md, WRITEUP.md and `results/`): `/dev/sts3215` is a QNX 8.0 resource
manager that is the only process allowed to open an SO-101 arm's servo bus. It refuses three unsafe servo states that
LeRobot owners reported on real arms (#5324 hidden turn count, #3585 goal write re-enables torque, #5372 stalled
joint), and it does so for every client, including one that freezes, hangs or dies. Tested in QNX 8.0 on QEMU
against a bus simulator; not yet on hardware.

Earlier cut (`film/sts3215-cutb.mp4`, `film/CUTB-SCRIPT.md`) is background only. It had the right insight but read
like a lab report: first-person owner, flat TTS voice, no music. v2 keeps the insight and the frozen-policy example,
and moves the whole film into the ui/v2 arcade, called by the cabinet's own announcer.

## The six answers

1. **Whose moment?** You, past midnight, at a bench with a robot arm you built from a kit. You've just nudged a joint
   by hand to free a wire. You hit run, and you're watching the arm, not the terminal. The feeling: that small lurch
   of "wait, why is it doing that?"
2. **Why do today's options fail them?** Every program that drives the arm (policy, teleop, calibration) talks to the
   servos itself, so each one has to know every firmware trap, and when a program crashes or freezes, its safety
   checks go down with it. The servo, meanwhile, remembers things nobody asked about.
3. **The one reframing insight:** *"Never let the player be the referee."* Your code is the player; players crash.
   The rules belong in the one place every command must pass through: a driver that owns the bus.
4. **What makes it real?**
   - Three upstream LeRobot issues filed by real SO-101 owners (`research/issue-5324.txt`, `issue-3585.txt`,
     `issue-5372.txt`), named in the UI footer.
   - The run itself: QNX 8.0 in QEMU, 3 trials per fault, scored from the simulator's ground truth
     (`results/current-driver/summary.txt`: stock unsafe 12 of 12 fault trials, driver unsafe 0 of 12; normal moves
     3/3 both ways).
   - Every arm pose on screen is posed from the recorded trace (`results/trace-*.jsonl.gz`), and every console line
     is copied from the committed guest logs (`results/qemu-guarded.log`, `results/qemu-push-guarded.log`,
     `results/qemu-latest.txt`).
   - The cabinet's own sounds (READY?, LIFE LOST, BLOCKED) carry each level; the announcer only calls it.
5. **The one strong example, start to finish:** Level 3, FROZEN PUSH (#5372). Your code drives the shoulder into a
   block, then freezes (a real `SIGSTOP` to a real QNX process). Stock: the servo keeps pushing at 97 % load until the
   end of the trial. Driver: it notices the missed heartbeat, applies HOLD, load drops to 0 %. Played in real time, all
   the way to LIFE LOST / BLOCKED, with the two log lines that prove why.
6. **How does the person end?** You nudge the joint, hit run, and go get a coffee. Closing line: *"Your code can
   crash. The arm stays put."*

## The twist and where it lands

- **Twist:** the "ghost" the title promises isn't in the servo at all. It's your own program, frozen at the controls,
  and its last command is still pushing.
- **Placement:** 1:00.7–1:06.5 of 1:57.5 (52–57 % in, inside the middle third). The title and the first minute play it as a
  haunted-servo story (hidden turn, ghost torque), so the reveal reframes everything before it.
- **Topper (final third):** BONUS ROUND, "kill the referee". Your code can't kill the driver (`Operation not
  permitted`); we kill it ourselves with signal 9, `slm` brings it back, it adopts all six motors and the arm moves
  0 ticks. This answers the obvious viewer question ("what if the referee dies?") without stealing the twist.

## Choices (with one reason each)

- **Hook shape:** provocation + live demo. A boxing-ring intro over the real Level 1 (red corner STOCK, green corner
  the driver), the stock arm swings 116° on its own, LIFE LOST, the driver side BLOCKED. Reason: the UI is already a
  two-player fight; the fastest way to "get it" is to call the fight.
- **Register and music:** wit with a jolt of dread in the middle. Original 80s synthwave/chiptune bed, cut to dead
  silence for the freeze, back with a lift at BLOCKED; a faster "bonus stage" loop; victory jingle for HIGH SCORES.
- **Voice:** the cabinet's announcer: gravelly male, 40s–50s, American, ring-announcer cadence that can drop to a
  conspiratorial whisper. Reason: the film lives inside an arcade cabinet, so the cabinet talks. Distinct from the
  set's game-show host (Nobody Has To Die): no contestants, no quiz banter; he calls fights and wipeouts.
- **Narration share:** about 60 % of runtime has voice. Each level's own sounds (READY? blips, the swing, LIFE LOST,
  BLOCKED) play bare for at least half a second; the freeze gets a full second of silence.
- **Tech in the story?** Yes, lightly: this is a Low-level Software entry, and the insight is architectural. Named in
  the story: "a QNX driver that owns the servo bus", the heartbeat, signal 9 and QNX bringing the driver back. No API
  names, no register names spoken.
- **Nearest reference:** Aevy short (start inside the moment, one insight that changes how you see it, the tech is the
  reason the insight works). Borrowed from Maga: one example per need, proof as a number late (HIGH SCORES), end on
  the person, not the feature.
- **Real-world footage needed:** none. No hardware exists yet; the film never shows or implies a real arm beyond the
  UI's own "SIMULATED SERVO BUS" footer.
- **Length target:** 1:57.5 (117.5 s). Four levels + a bonus round + the scores need room; each level is held to the length its
  real playback takes.

## Beats → shots

| # | t | Beat | Line (spoken or caption) | Picture (real frame / capture) | Sound |
|---|---|------|--------------------------|--------------------------------|-------|
| 1 | 0:00 | Cold open (live demo) | "Red corner: Stock! Green corner: the driver! One tiny nudge, and — whoa, whoa, WHOA! A hundred sixteen degrees. By itself! Green corner? Didn't budge." | `?level=1` played live: READY? → stock arm swings, shake, 116°, LIFE LOST; driver 0°, BLOCKED | coin drop, ring bell, servo whine, LIFE LOST arpeggio, BLOCKED clang |
| 2 | 0:10 | Title | "GHOST… IN THE SERVO!" | title stinger over the held verdict frame | power chord |
| 3 | 0:12 | The moment | "Rewind. Past midnight…" | `?level=1&at=start`, slow push on STOCK | bench room tone, low synth |
| 4 | 0:19.5 | The secret | "The servo kept a secret: one whole extra turn…" | `?level=1&at=0.62` → `at=0.8`; strip "SAYS 2120 · THINKS 6216" | heartbeat-ish bass pulse |
| 5 | 0:28.5 | Why today fails | "Every program that drives the arm has to know every trap…" | `?level=1&at=end`, LIFE LOST held | pulse |
| 6 | 0:36.5 | Insight | "House rule: never let the player be the referee…" | `?level=1&at=end`; log strip: `running as uid 99`, `Permission denied`, `turn count cleared` | beat drops in |
| 7 | 0:49.5 | Level 2, fast | "Motors off… and it moves anyway! Spooky. Green corner: nope." | `?level=2` played live | swing, LIFE LOST, BLOCKED |
| 8 | 0:56 | **Strong example + twist** | "Your code shoves into a block… [whispers] and freezes." · silence · "Twist…" · "The driver heard the heartbeat stop, and let go." | `?level=3` played live, real speed; log strip `policy process 49162: sigstop`, `lost (heartbeat missed): applying HOLD` | music cuts to silence, left-side whine only, back at BLOCKED |
| 9 | 1:13.5 | Level 4 | "Code's alive — and shoving… sixty-three nopes." | `?level=4` played live; strip `backed off 23 ticks`, `63 goal writes refused` | |
| 10 | 1:23 | Bonus round | "Can your code kill the referee? Not permitted. Fine, we'll do it ourselves. Signal nine… and it's back." | film-built arcade CONSOLE replaying `results/qemu-guarded.log:155-174` + `results/qemu-latest.txt:36` | bonus loop, buzzer, CRT power-off/on |
| 11 | 1:37 | Proof at scale | "Twelve rounds each. Driver: twelve safe. Stock: zero. Game over, pal. Normal moves? Three for three." | `?view=scores` played live | row-slide blips, victory jingle, GAME OVER sting |
| 12 | 1:47.5 | Payoff + name | "So go on. Nudge the joint. Hit run. Go get a coffee. Your code can crash. The arm stays put. Ghost in the Servo." | `?level=1&at=start` then end card | music resolves, coin-drop button |

Full timing, capture commands and sources: `SCRIPT.md`. Look: `LOOK.md`. Voice: `VOICE.md`. Honesty: `AUDIT-PLAN.md`.

## Disclosures (go in the upload text and AUDIT, never in the film)

- **AI voice / music:** ElevenLabs `eleven_v3` voice; ElevenLabs-generated original music and SFX.
- **Scripted input, speed-ups, joined takes:** Levels 1–2 play at ½ speed (the UI footer already says "½ SPEED");
  Levels 3–4 real time. READY? holds are lengthened by looping its 1 s blink; verdict frames are held. Each split
  screen joins two runs of the same seed (stock, then driver). The scenarios are scripted by `demo/run_qemu.py`.
- **Staged or dramatised:** "you", the bench, midnight and the hand nudge are a dramatisation of the situation in
  #5324; the hand move is the simulator's. The arm is a MuJoCo render of the SO-101 model posed from the simulator
  trace, not a real arm. The bonus-round console is a replay of a committed guest log, not a live recording.
- **Sample or made-up data:** none. All numbers are from `results/` (see SCRIPT.md SOURCES).

## Stranger test (fill after the cut)
- Problem felt within ~10 s? (the swing must land by 0:05, LIFE LOST by 0:07)
- One repeatable line? "Never let the player be the referee."
- One example seen through to the payoff? Level 3, freeze → HOLD → BLOCKED.
- Twist still a surprise?
- Not yet listened to by a human: everything (no audio exists yet).
