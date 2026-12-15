# Cut B audit: what is real, what is simulated, what is changed

Keep this list complete. Every line goes into the upload text (`film/UPLOAD.md`), never into the film.

## Real
- The driver: QNX 8.0 resource manager `sts3215`, built with qcc, running in QNX 8.0 x86_64 under QEMU.
- The runs: `demo/run_qemu.py` (both modes, 3 trials per fault). Guest logs and summaries are in `results/`.
- Console text is copied from those guest logs. The UNSAFE/SAFE caption under each drawn arm is computed from the
  simulator trace by `demo/cutb_plot.py`, which stops if it disagrees with the run summary.
- Every count on the scoreboard comes from `results/qemu-latest.txt` (parsed by `demo/scoreboard.py`).

## Simulated
- **The narrator's night.** The voice speaks as an SO-101 owner ("I've just pushed a joint through by hand"). That is
  the situation #5324 describes, not something filmed. In the film the hand move is the simulator's `hand_move`.
- **The arm and servos.** They are an STS3215 bus simulator (`sim/sts3215_sim.py`), not hardware.
  - It is checked against the numbers in lerobot #5324 and #3585 (`sim/test_issue_replay.py`, `sim/REPLAY-REPORT.txt`), not against the driver.
- **The drawn arm.** It is a schematic side view, computed from the simulator's ground-truth trace (`results/trace-*.jsonl.gz`).
  - Link lengths and the rest pose are illustrative.
  - The drawing is mirrored when needed so the faulted joint swings away from the bench; servo direction depends on mounting.
  - Angles, loads and verdicts are the trace's own values.
- **The left side ("STOCK LEROBOT CALLS").** It is `sts_demo -m unguarded`, which replays LeRobot's call sequence on the raw bus: enable torque, sync read, sync write goals. It is not LeRobot itself.
- **The obstacle.** The block in #5372 is a simulated jam (`sts_world` `jam`). The policy process is a real QNX process, and `SIGSTOP` is really sent to it.

## Changed
- **Speed.** The #5324 and #3585 clips play at half speed; the real events take about 1.5 s. The #5372 clips play in real time.
- **Clip timing.** Each clip has a 1 s lead-in hold and a 3 s hold on the verdict.
- **Joined takes.** The two halves of each split screen are two separate runs of the same seed: unguarded and guarded. Same world set-up, checked by `demo/cutb_plot.py`, which refuses to draw a pair whose set-ups differ.

## AI and production
- Voice: AI text-to-speech (Azure OpenAI `gpt-4o-mini-tts`, voice "onyx"). The script is in `film/make_film.py` (`VO`).
  Checked by ear with speech-to-text (`gpt-4o-transcribe`): every line came back as written, after one rewording
  ("torque" was swallowed in one line).
- Music: none. Sound: the voice only.
- Console shots are the committed guest logs (`results/qemu-guarded.log`, `results/qemu-push-guarded.log`), replayed
  line by line by `demo/console_clip.py`. They are not a live screen recording. Lines are copied, never retyped;
  simulator RESULT/TRIAL JSON lines are left out.
- On-screen disclosure, as required: every frame header reads "simulated STS3215 bus · QNX 8.0 in QEMU", and the
  name card reads "QNX 8.0 · QEMU x86_64 + simulated STS3215 bus".

## Numbers and sources
- **#5324:** present 1971 vs extended 6067; load 56 → 508. Source: https://github.com/huggingface/lerobot/issues/5324
- **#3585:** Test A moved about 3244 ticks in Present space (across the encoder seam, about 75° of physical rotation) with torque "off". Source: https://github.com/huggingface/lerobot/issues/3585
- **#5372:**
  - A jammed wrist_roll sat above 90 % load for 13.4 of 30 s, measured by bluvtx09: https://github.com/huggingface/lerobot/issues/5372
  - The back-off idea comes from bluvtx09's `so101_follower_guarded`.
- **Not in the film:** QNX timing or performance numbers (licence §4.6(i)). Time axes have no tick labels.
