#!/usr/bin/env python3
"""Lab-bench overlay for the demo film: the per-fault scoreboard as images, drawn from a run summary.

  demo/overlay.py [--summary results/qemu-latest.txt] [--cutb out/cutb] [--out ui/screenshots]

Writes
  scoreboard.png        full frame (1920x1080), the late-reveal beat
  scoreboard-strip.png  1920x240, transparent, for the bottom of the split screen
  split-<scenario>.png  each Cut B frame from demo/cutb_plot.py with the strip under it (if --cutb has them)

Every count comes from demo/scoreboard.load() on the summary of a real run; nothing is typed by hand.
No timing or latency numbers (shared/UI-STYLE.md, QNX licence): only states and counts.
"""
import argparse, os, sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.image as mpimg  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from scoreboard import load  # noqa: E402

BG, FG, DIM, RED = "#050805", "#3dff7a", "#1d6b38", "#ff4b3a"
MONO = "monospace"
SCENARIOS = ["hidden_turn", "goal_torque_off", "stall", "stall_push"]


def table(fig, rows, x0, y0, w, h, size, hi=None):
    """Draw the scoreboard into figure coordinates [x0, x0+w] x [y0, y0+h]. hi: index of the row to light; the
    others are dimmed (film frames: the fault on screen stands out)."""
    cols = [x0, x0 + 0.44 * w, x0 + 0.74 * w]
    step = h / (len(rows) + 1)
    y = y0 + h - step * 0.6
    for x, t in zip(cols, ["FAULT", "STOCK LEROBOT", "/dev/sts3215"]):
        fig.text(x, y, t, color=DIM, fontsize=size * 0.62, family=MONO, weight="bold", va="center")
    out = []
    for i, (label, missed, nu, caught, ng) in enumerate(rows):
        y -= step
        al = 1.0 if hi is None or hi == i else 0.3
        out.append([fig.text(cols[0], y, label, color=FG, fontsize=size, family=MONO, va="center", alpha=al),
                    fig.text(cols[1], y, f"missed {missed}/{nu}", color=RED if missed else FG, fontsize=size,
                             family=MONO, va="center", weight="bold", alpha=al),
                    fig.text(cols[2], y, f"caught {caught}/{ng}", color=FG if caught == ng else RED,
                             fontsize=size, family=MONO, va="center", weight="bold", alpha=al)])
    return out  # per row: [label, stock count, driver count]


def full_frame(rows, path):
    fig = plt.figure(figsize=(19.2, 10.8), dpi=100, facecolor=BG)
    fig.text(0.06, 0.86, "SAME FAULTS, SAME SIMULATED ARM", color=FG, fontsize=40, family=MONO, weight="bold")
    fig.text(0.06, 0.80, "missed = the unsafe state happened     caught = the driver kept it safe", color=DIM,
             fontsize=20, family=MONO)
    table(fig, rows, 0.06, 0.22, 0.9, 0.52, 34)
    fig.savefig(path, facecolor=BG)
    plt.close(fig)


def strip(rows, path):
    fig = plt.figure(figsize=(19.2, 2.4), dpi=100)
    fig.patch.set_alpha(0.0)
    bg = fig.add_axes([0, 0, 1, 1])
    bg.set_facecolor(BG)
    bg.patch.set_alpha(0.88)
    bg.set_xticks([])
    bg.set_yticks([])
    for s in bg.spines.values():
        s.set_color(DIM)
    table(fig, rows, 0.03, 0.04, 0.94, 0.92, 24)
    fig.savefig(path, transparent=True)
    plt.close(fig)


def split(cutb_png, strip_png, path):
    a, b = mpimg.imread(cutb_png), mpimg.imread(strip_png)
    h = a.shape[0] + b.shape[0] * a.shape[1] / b.shape[1]
    fig = plt.figure(figsize=(a.shape[1] / 100, h / 100), dpi=100, facecolor=BG)
    top = a.shape[0] / h
    fig.add_axes([0, 1 - top, 1, top]).imshow(a)
    fig.add_axes([0, 0, 1, 1 - top]).imshow(b)
    for ax in fig.axes:
        ax.axis("off")
    fig.savefig(path, facecolor=BG)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--summary", default=os.path.join(ROOT, "results", "qemu-latest.txt"))
    ap.add_argument("--cutb", default=os.path.join(ROOT, "out", "cutb"))
    ap.add_argument("--out", default=os.path.join(ROOT, "ui", "screenshots"))
    a = ap.parse_args()
    rows = load(a.summary)
    os.makedirs(a.out, exist_ok=True)
    made = [os.path.join(a.out, "scoreboard.png"), os.path.join(a.out, "scoreboard-strip.png")]
    full_frame(rows, made[0])
    strip(rows, made[1])
    for scn in SCENARIOS:
        src = os.path.join(a.cutb, f"{scn}.png")
        if os.path.exists(src):
            made.append(os.path.join(a.out, f"split-{scn}.png"))
            split(src, made[1], made[-1])
    print("\n".join(made))


if __name__ == "__main__":
    main()
