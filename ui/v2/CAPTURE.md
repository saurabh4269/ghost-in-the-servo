# Capturing the v2 UI (retro arcade)

Run everything from `projects/sts3215/`. The page is static: open `ui/v2/index.html` straight from disk (no server)
at any window size. It draws a fixed 1920×1080 screen and scales it to fit the window.

## 1. Rebuild the feed and sprites (only after a new run)

```sh
../sleeper-agent/.venv/bin/python ui/v2/tools/build.py   # -> ui/v2/data/feed.js, ui/v2/frames/{*.webp, px-*.png}
```

`build.py` reads the same files the current visual reads:
- `results/trace-*.jsonl.gz`: simulator ground truth.
- `results/current-driver/summary.txt`: per-level counts.
- `results/qemu-*guarded.log`: driver log lines.

Verdicts use the thresholds in `demo/harness.py`.

Each arm sprite is a MuJoCo render of the upstream SO-101 model (`../sleeper-agent/third_party/so101`), posed from
the trace's `shoulder_lift` position for that frame, seen side-on. It is downsampled to 448×336 (2 screen px per
sprite px). MuJoCo's segmentation gives each link its own two-tone ramp (warm tan and cool ivory, alternating), a
dark seam where parts meet and a 1-px outline round the arm. The loaded servo shows red. The build takes a few
seconds, so `burst` is not needed. `--seed N` picks another trial. The page itself needs none of this: the feed and
the sprites are committed, so it opens from a fresh clone (rebuilding them needs the sleeper-agent checkout next to
this one, for the SO-101 model and its venv).

## 2. Stills, one command per state (1920×1080 PNG, headless Chrome)

```sh
ui/v2/tools/shot.sh "level=1&at=start"   ui/v2/screenshots/01a-level1-ready.png
ui/v2/tools/shot.sh "level=1&at=0.62"    ui/v2/screenshots/01b-level1-running.png
ui/v2/tools/shot.sh "level=1&at=end"     ui/v2/screenshots/01c-level1-verdict.png
ui/v2/tools/shot.sh "level=2&at=0.5"     ui/v2/screenshots/02a-level2-running.png
ui/v2/tools/shot.sh "level=2&at=end"     ui/v2/screenshots/02b-level2-verdict.png
ui/v2/tools/shot.sh "level=3&at=4"       ui/v2/screenshots/03a-level3-running.png
ui/v2/tools/shot.sh "level=3&at=end"     ui/v2/screenshots/03b-level3-verdict.png
ui/v2/tools/shot.sh "level=4&at=end"     ui/v2/screenshots/04-level4-verdict.png
ui/v2/tools/shot.sh "view=scores&at=end" ui/v2/screenshots/05-high-scores.png
```

To shoot them all, run `ui/v2/tools/shoot_all.sh`. The value `at=<number>` is a time in the trial trace, in seconds of simulator time. It picks
the pose and never appears on screen.

## 3. Motion for the film (screen recording at 1920×1080)

Open one of these in Chrome full screen and record the screen:

| URL query | What plays |
|---|---|
| `?level=1` … `?level=4` | READY? → both runs from the trace side by side (the stock arena shakes while it runs away) → LIFE LOST / BLOCKED, the verdict, and the HUD hearts |
| `?view=scores` | HIGH SCORES: the two rows slide in, then the per-level hearts |
| `?tour=1` | levels 1–4, then the high scores (about 45 s) |

Example: `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --kiosk --window-size=1920,1080 "file://$PWD/ui/v2/index.html?tour=1"`

Keys: `→` / `←` go to the next or previous level, and `space` replays the current one.

Levels 1 and 2 play at ½ speed, and the footer says "½ SPEED". Levels 3 and 4 play in real time. Encoding the film
is the project thread's job, on `burst`.

## Where each number comes from

| On screen | Source |
|---|---|
| Big counter (116°, 97%) | The trace: `joint_disp_deg` or `end_load_pct`, recomputed by `build.py` |
| HUD hearts, LIFE LOST / BLOCKED | `summary.txt`: missed and caught trials per level, 3 tries each |
| HIGH SCORES 12/12 vs 0/12 | Sum of the per-level counts in `summary.txt` |
| Verdict words | Chosen by the trace's `unsafe` flag |

Fonts: Press Start 2P and VT323 (OFL). Icons: pixelarticons (MIT). Both are stored in `assets/`.
