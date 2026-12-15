# Ghost in the Servo, film v2: audit plan

What is real, simulated, staged or changed in the planned film. This list goes into `UPLOAD.md` and the final
`AUDIT.md`; none of it goes inside the film. Number sources are in `SCRIPT.md` › SOURCES.

## Real
- **The driver:** `/dev/sts3215`, a QNX 8.0 resource manager built with `qcc`, running in QNX 8.0 x86_64 under QEMU.
- **The runs:** `demo/run_qemu.py --trials 3`, both modes. The film's arm motion and per-level numbers come from the
  run in `results/` (`trace-*.jsonl.gz`, `qemu-*.log`, `qemu-latest.txt`); the HUD hearts and HIGH SCORES come from
  the re-run on the final driver, `results/current-driver/summary.txt` (same counts in every row; the README says so).
- **The verdicts:** scored by the host from the simulator's ground truth (`demo/harness.py`), never by the driver.
- **The freeze:** the Level 3 policy is a real QNX process and `SIGSTOP` is really sent to it
  (`results/qemu-guarded.log:103`).
- **The kill:** the bonus round's `kill(16393, 9) : Operation not permitted`, the `SIGKILL`, `slm`'s restart and the
  six "adopted" lines are copied from `results/qemu-guarded.log:155-173`; the PASS line from `results/qemu-latest.txt:36`.
- **The three faults:** each one was reported by SO-101 owners on real arms (`research/issue-5324.txt`,
  `issue-3585.txt`, `issue-5372.txt`).

## Simulated
- **The servo bus and the arm.** No hardware has been tested. The bus is the STS3215 simulator (`sim/sts3215_sim.py`),
  checked against the issue authors' numbers (`sim/REPLAY-REPORT.txt`), not against the driver. Motion sizes (116°,
  97°) and loads (97 %) are the simulator's, not a real arm's.
- **The arm picture.** Each sprite is a MuJoCo render of the SO-101 model (TheRobotStudio, Apache-2.0), posed from the
  simulator trace and pixelated; only `shoulder_lift` is posed from the trace (`ui/v2/CAPTURE.md` §1).
- **The block** in Levels 3–4 is a simulated jam (`sts_world`).
- **"Stock"** is `sts_demo -m unguarded`, which replays LeRobot's call sequence on the raw bus. It is not LeRobot.
- The UI footer says "QNX 8.0 · QEMU · SIMULATED SERVO BUS" in every UI shot; this is part of the product's UI, kept.

## Staged / dramatised
- **"You", past midnight, the kit arm, nudging a joint to free a wire, "hit run", "go get a coffee"**: a dramatisation
  of the situation in lerobot #5324. Nothing was filmed at a bench; the hand move is the simulator's `hand_move`.
- **"Referee" / "player" / corners / rounds / bonus round** are metaphors over the UI's own two-player framing.
- **"Same code, both corners":** both sides run the same `sts_demo` client logic on the same seed; the stock side
  talks to the raw bus, the other side goes through `/dev/sts3215`.
- **"Your code can't even touch it":** true for the test client (uid 100 gets `Permission denied`). A root process
  still could; secpol is drafted, not enabled (`qemu/SECPOL-NOTES.md`). The bonus round's own kill is done by root,
  which is consistent with this.
- **"Signal nine… we'll do it ourselves":** the kill is sent by the test script inside the guest, as root.
- **Closing line "The arm stays put":** refers to the tested faults and the kill test (max motion 0 ticks); it is not
  a general guarantee.

## Changed
- **Speed:** Levels 1 and 2 play at ½ speed (the UI says "½ SPEED"); Levels 3 and 4 play in real time ("REAL SPEED").
  Nothing else is sped up or slowed.
- **Held and looped frames:** READY? is lengthened in S01 (+2.0 s) and S10a (+1.0 s) by repeating its 1 s blink
  cycle; verdict frames are held (S03, S04, S09, S10c, S11). S05–S08 use stills (`?at=`), with ≤ 1.04× push-ins.
- **Joined takes:** each split screen is two separate runs of the same seed (unguarded, then guarded), as in the UI.
- **Log lines** are copied character-for-character. Omitted, never edited:
  - S12 omits `results/qemu-guarded.log` lines 157 (`KILL_BY_CLIENT_FAILED`), 159–160 (the kill test's own
    claim/HOLD), 161 (`slog2_api: cannot connect to slogger2 server…`), and the per-joint `id …` status lines
    164–174 (even). The console is a replay of the committed log, not a live recording; the footer says
    "REPLAYED FROM LOG".
  - The S06 data strip "SERVO SAYS 2120 · SERVO THINKS 6216" paraphrases `present 2120, extended 6216`
    (`qemu-guarded.log:35`); the trial set-up is the same for both sides (`feed.js` `faults[0].info`).
- **Bonus-round screen** is film-built in the ui/v2 style; there is no such page in the product (CAPTURE GAP in
  `SCRIPT.md` S12).

## AI and production
- Voice: ElevenLabs `eleven_v3` (character "The Cabinet"), with audio tags. Every take transcribed back and checked.
- Music and SFX: original, generated with the ElevenLabs music / sound-effects APIs; no licensed or copyrighted music.
- Fonts Press Start 2P and VT323 (OFL 1.1), pixelarticons (MIT), as in the UI.
- Render: Remotion on Prajna (fallback `burst`). No "made with" or tool credits in the film.

## Licence check (QNX §4.6(i))
- No QNX timing or performance figure is spoken or shown; no QNX-vs-Linux comparison. Everything is a count or our
  own software's behaviour.
- One caption contains a time unit: S11's `stall_ms=1000` (our driver's own stall threshold from
  `config/so101.cfg:16`, not a QNX measurement). Allowed under the organiser's ruling as own-software config, but if
  the team prefers zero time units on screen, swap that strip for `policy kept pushing: 63 goal writes refused` alone.
- The guest log's `heartbeat 200 ms` / `500 ms` claim lines are deliberately not shown.

## Open items to resolve before the cut
- `README.md` says `make test` ends with `73 passed`; `results/tests-last-run.txt:8` says `71 passed`. The film uses
  neither number; flag to the project thread.
- The end card shows `github.com/saurabh4269/ghost-in-the-servo`, which is private until submission; make it public
  before the film is uploaded, or drop the URL.
- `results/current-driver/summary.txt:45` reads `malformed client messages … False` (the check's own expectation,
  fixed and re-run in `badmsg-recheck.txt:5`). The film doesn't show this row.
