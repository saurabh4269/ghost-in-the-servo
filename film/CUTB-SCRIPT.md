# /dev/sts3215, Cut B: script, narration and shot list (simulation only, no arm footage)

Same story as `DEMO-SHOTLIST.md` (six answers, register, voice, the twist in the middle). Cut B replaces every ★
arm shot with the drawn arm from `film/build.sh`, which is generated from the simulator's ground-truth traces of the
committed QEMU runs (`results/`). The film never says "my arm" and never shows or implies hardware.
Production: `hackathon-demo-video` (narrated screen film). Target 1:50, hard limit 3:00.

## What is on screen, and where it comes from
| Asset | File (after `film/build.sh`) | Source |
|---|---|---|
| A: opening hold on the drawn arm | `out/film/clips/0-open.mp4` | first frame of the #5324 clip |
| B: #5324 split screen, half speed | `out/film/clips/hidden_turn.mp4` | trace seed 1, `results/trace-*.jsonl.gz` |
| C: #3585 split screen, half speed | `out/film/clips/goal_torque_off.mp4` | trace seed 1 |
| D: hung policy (SIGSTOP), real time | `out/film/clips/stall.mp4` | trace seed 1 |
| E: policy still pushing, real time | `out/film/clips/stall_push.mp4` | `results/trace-push-*.jsonl.gz` seed 1 |
| F: full-frame scoreboard (late reveal) | `out/film/stills/scoreboard.png` | `results/qemu-latest.txt` |
| G: two QEMU consoles side by side | record: `python demo/run_qemu.py --mode unguarded -v` and `--mode guarded -v` in two terminals, green on black | live run |
| H: rough silent assembly A-B-C-D-E-F | `out/film/cutb-rough.mp4` | for timing only |

The scoreboard strip under clips B-E fills in as the film goes: only faults already shown are listed, and the
current fault's counts appear with its verdict. Counts are never typed by hand.

## Beats → shots
The final narration text and segment timing are in `film/make_film.py` (`VO`, `SEGMENTS`); it wins over the
wording below. The finished cut is `out/film/sts3215-cutb.mp4` (1:52).

Captions are monospace, under the picture, copied from the committed guest logs (`results/qemu-guarded.log`,
`results/qemu-push-guarded.log`). No timing numbers anywhere on screen.

| # | t | Beat | Voice (V) / caption (C) | Picture | Sound |
|---|---|---|---|---|---|
| 1 | 0:00 | Moment | V: "Midnight. I've just pushed a joint through by hand to free a cable. Now I press run." | A: the drawn arm at rest, both halves identical | room tone, one key press |
| 2 | 0:07 | Failure 1 (#5324) | C: `present 2120 · real 6216` · V: "The servo kept a turn it never mentioned. Asked to move four ticks, it goes the long way round." | B, left half: the arm swings 116° on its own, load pinned | low synth pulse in |
| 3 | 0:19 | Why it fails | V: "Every program that talks to these servos has to know every trap. And when the program dies, its checks die with it." | B held on its last frame | pulse |
| 4 | 0:29 | Insight | V: "The safety check can't live inside the program that crashes. So it lives in the one place every command has to pass: the driver that owns the bus." | G: guarded console, `cat /dev/sts3215/arm` status table | pulse |
| 5 | 0:41 | #5324, right side | C: `hidden turn count: present 2120, extended 6216` → `turn count cleared` · V: "Before the motors are switched on, it reads both views of every joint, and clears the hidden turn itself." | B again, right half: the arm holds | right side silent |
| 6 | 0:51 | #3585 | C: `REFUSED EPERM GOAL_TORQUE_OFF ... goal 244 would re-enable it in firmware` · V: "Torque off. A goal goes out, and the servo quietly switches itself back on. Here, that goal never reaches the bus." | C: left swings 97° into its stop after "firmware: torque ON"; right stays limp | |
| 7 | 1:04 | Strong example starts (#5372) | V: "Now the hard one. The policy pushes the shoulder into a block..." | D from the start: both arms press, load bars climb | whine builds |
| 8 | 1:10 | **Twist**: policy frozen | C: `kill -STOP <policy>` | D: the subtitle "then is frozen (SIGSTOP)" is on screen | music cuts to silence |
| 9 | 1:13 | Left keeps pushing, right lets go | C: `controller ... lost (heartbeat missed): applying HOLD` · V (after a beat of silence): "Frozen process. Nobody is listening. On the left, the servo pushes anyway." | D: left load pinned red; right load falls to 0, joint holds | left whine only |
| 10 | 1:24 | And if it's still alive? | C: `STALL load ... held past stall_ms=1000 -> backed off 23 ticks` · `REFUSED EAGAIN JOINT_STALLED` · V: "And if the policy is still running, still pushing? The driver backs the joint off two degrees and stops taking its goals." | E: same block, right arm eases back, load drops | |
| 11 | 1:36 | Proof at scale (late reveal) | (no voice) | F: the full scoreboard, four rows | pulse back |
| 12 | 1:42 | Resolution | V: "Now the arm's safety doesn't depend on my code staying alive." | D, right half, held last frame | music resolves |
| 13 | 1:48 | Name | C: `/dev/sts3215 · QNX 8.0` | name card over the held frame | end |

Pacing: clips B and C play at half speed (the real events take about 1.5 s); D and E play in real time. Freeze a
clip's last frame (`tpad=stop_mode=clone`) wherever the voice runs longer than the picture; never cut to a word card.

## Exact caption strings (seed 1, committed logs)
Re-copy after any new run: `grep -n "seed 1" -A12 results/qemu-guarded.log results/qemu-push-guarded.log`.
- #5324: `sts3215: joint 2 shoulder_lift: hidden turn count: present 2120, extended 6216 (diff 4096)` /
  `turn count cleared: present 2120, extended 2120`
- #3585: `sts3215: REFUSED EPERM GOAL_TORQUE_OFF joint 2 shoulder_lift: torque is off by host intent; goal 244 would re-enable it in firmware (lerobot #3585)`
- #5372 stopped: `policy process <pid>: sigstop` then `sts3215: controller pid <pid> lost (heartbeat missed): applying HOLD`
- #5372 alive: `sts3215: joint 2 shoulder_lift: STALL load -970 held past stall_ms=1000 -> backed off 23 ticks to <n> (lerobot #5372)`

## Stranger test (fill in after the cut)
- Problem felt within ~10 s? (the #5324 swing must land by 0:12)
- Repeatable line: "The safety check can't live inside the program that crashes."
- One example seen through to the payoff: the frozen policy, right side lets go, then holds.
- Twist (kill -STOP, nothing bad on the right) still a surprise?
- Not yet listened to by a human: everything. No voice has been recorded.
