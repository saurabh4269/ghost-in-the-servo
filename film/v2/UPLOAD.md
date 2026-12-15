# Ghost in the Servo: upload text

Film: `ghost-in-the-servo.mp4` (1:48, 1920×1080, 30 fps, H.264 + AAC, −14 LUFS). Captions: `ghost-in-the-servo.srt`.
Thumbnails: `shared/branding/ghost-in-the-servo/thumb-16x9.png` (YouTube, 1280×720) and `thumb-3x2.png` (Devpost,
1500×1000). Both have no text. The prompt is in `PROMPT.md` next to them.

Before the film goes live, make the repo `github.com/saurabh4269/ghost-in-the-servo` public: the end card shows that
URL.

---

## YouTube

**Title** (68 characters)

> Ghost in the Servo: the robot arm moved by itself. A QNX driver said no.

Shorter alternative: `Ghost in the Servo | a QNX 8.0 driver that keeps a robot arm from running away`

**Visibility:** Public (the hackathon needs a public YouTube video under 3 minutes). **Category:** Science & Technology.
**Made for kids:** No. **Captions:** upload `ghost-in-the-servo.srt` as English.
**Thumbnail:** `shared/branding/ghost-in-the-servo/thumb-16x9.png`.

**Description**

```
A hobby robot arm can move on its own. Owners of the SO-101 arm have reported three ways it happens: a hidden turn
count after you nudge a joint by hand, a goal write that quietly switches the motors back on, and a program that
freezes while pushing a joint into something.

Ghost in the Servo (/dev/sts3215) is a QNX 8.0 resource manager that is the only process allowed to talk to the arm's
servo bus. It refuses those three unsafe states for every program, including one that freezes, hangs or dies. Your
code can crash. The arm stays put.

What you see in the film
• The "arcade" is the project's own UI. Every arm pose is drawn from the recorded simulator trace, and every number
  comes from the committed results in the repo.
• Left side, STOCK: a client that replays LeRobot's calls straight on the raw bus. Right side: the same client going
  through /dev/sts3215. Same seed, two runs.
• Results: QNX 8.0 x86_64 in QEMU against a simulated STS3215 servo bus, 3 trials per fault. Unprotected: unsafe in
  12 of 12 fault trials. Through the driver: unsafe in 0 of 12. Normal moves reached their goals 3/3 both ways.
• Bonus round: an ordinary client can't kill the driver (Operation not permitted). We kill it as root with signal 9;
  QNX's slm restarts it, it adopts all six motors and the arm moves 0 ticks.

Honest notes
• Tested in QNX 8.0 on QEMU against a bus simulator that we checked against the issue authors' own readings. It has
  not been run on a real arm yet. The hardware bring-up checklist is in the repo.
• The arm pictures are pixelated MuJoCo renders of the SO-101 model, posed from the simulator trace.
• Levels 1 and 2 play at half speed (the UI says "½ SPEED"); Levels 3 and 4 play in real time. A few frames are held
  or looped (the READY? blink, the verdicts). Each split screen joins two runs of the same seed.
• "You", the bench and "past midnight" are a dramatisation of the situation in LeRobot issue #5324.
• The bonus-round console replays lines from the committed guest log; it is not a live recording.
• The narration voice is synthesized (ElevenLabs). The music and sound effects are original and were also generated
  with ElevenLabs. Fonts: Press Start 2P and VT323 (OFL). Icons: pixelarticons (MIT).
• No QNX timing or performance figures are shown; every number is a count or our own driver's behaviour.

Code (Apache-2.0), write-up and codelab: https://github.com/saurabh4269/ghost-in-the-servo
LeRobot issues: #5324 (hidden turn count), #3585 (goal write re-enables torque), #5372 (stalled joint)

Chapters
0:00 Red corner, green corner
0:11 The secret the servo kept
0:31 Never let the player be the referee (and Level 2)
0:46 Level 3: frozen push
1:01 Level 4: endless push
1:12 Bonus round: kill the referee
1:27 High scores
1:36 Go get a coffee
```

**Tags:** QNX, QNX 8.0, robotics, robot arm, SO-101, LeRobot, STS3215, Feetech servo, device driver, resource manager,
real-time OS, embedded, safety, hackathon, QEMU

---

## Devpost

**Project name:** Ghost in the Servo

**Tagline / elevator pitch** (≤ 200 characters; this one is 160):

> Your robot arm moved by itself. Ghost in the Servo is a QNX driver that owns the servo bus and says no, even when
> the program driving the arm freezes or dies.

Alternative (closer to `SUBMISSION-FORM.md`, 196 characters):

> A QNX driver that is the only way to reach a robot arm's servo bus, and refuses three unsafe states LeRobot users
> have documented, even when the program driving the arm hangs or dies.

**Category:** Low-level Software

**Video demo link:** `<YouTube URL>` (1:48)

**Thumbnail / gallery image:** `shared/branding/ghost-in-the-servo/thumb-3x2.png` (1500×1000, no text). Add the
ui/v2 stills from the repo's README as further gallery images (`ui/v2/screenshots/03b-level3-verdict.png`,
`05-high-scores.png`).

**Try it out:** `https://github.com/saurabh4269/ghost-in-the-servo`

**Built with:** QNX SDP 8.0, qcc, C, QNX resource manager framework, slm, mkifs, QEMU, Python, Feetech STS3215
protocol

**About the project:** paste the "About the project" sections from `projects/sts3215/SUBMISSION-FORM.md`
(Inspiration / What it does / How we built it / Results / Challenges / Accomplishments / What we learned / What's
next). Update its video length line from 1:52 to 1:48.

**Disclosure line for the Devpost story** (put at the end of "How we built it"):

> The demo film's narration voice is synthesized (ElevenLabs); its music and sound effects are original, generated
> for the film. The arm visuals are renders posed from the simulator trace; nothing was filmed on hardware.
