#!/usr/bin/env python3
"""Film clip of the QNX guest console, replayed from a committed guest log (no retyping: lines are copied).

  demo/console_clip.py LOG --start REGEX [--stop REGEX] [--max N] [--grep REGEX] --out clip.mp4 [--hold S]

Lines from the first match of --start up to (not including) --stop appear one by one (0.3 s apart), green on black,
1920x1080, with a header naming where they come from. RESULT lines (simulator ground-truth JSON) and long TRIAL JSON
are dropped; consecutive identical lines are folded. No timing numbers are added.
"""
import argparse, re, subprocess, sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import animation  # noqa: E402

BG, FG, DIM, RED = "#050805", "#3dff7a", "#1d6b38", "#ff4b3a"


def pick(log, start, stop, grep, maxn):
    lines = open(log, errors="replace").read().splitlines()
    out, on = [], False
    for ln in lines:
        if not on and re.search(start, ln):
            on = True
        elif on and stop and re.search(stop, ln):
            break
        if ln.startswith("TRIAL "):
            ln = "== " + ln.split(":", 1)[0][len("TRIAL "):]
        if not on or ln.startswith("RESULT ") or not ln.strip():
            continue
        if grep and not re.search(grep, ln):
            continue
        ln = ln[:118] + ("…" if len(ln) > 118 else "")
        if out and out[-1] == ln:
            continue
        out.append(ln)
        if len(out) >= maxn:
            break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--start", required=True)
    ap.add_argument("--stop")
    ap.add_argument("--grep")
    ap.add_argument("--max", type=int, default=22)
    ap.add_argument("--out", required=True)
    ap.add_argument("--hold", type=float, default=3.0)
    ap.add_argument("--title", default="/dev/sts3215 guest console")
    a = ap.parse_args()
    lines = pick(a.log, a.start, a.stop, a.grep, a.max)
    if not lines:
        sys.exit(f"nothing matched {a.start!r} in {a.log}")
    fig = plt.figure(figsize=(16, 9), dpi=120, facecolor=BG)
    fig.text(0.03, 0.95, a.title, color=FG, fontsize=20, family="monospace", weight="bold")
    fig.text(0.97, 0.955, "QNX 8.0 in QEMU x86_64 · simulated STS3215 bus", color=DIM, fontsize=11,
             family="monospace", ha="right")
    fig.add_artist(plt.Line2D([0.03, 0.97], [0.925, 0.925], color=DIM, lw=1, transform=fig.transFigure))
    arts = []
    for i, ln in enumerate(lines):
        col = RED if re.search(r"REFUSED|STALL|heartbeat missed|hidden turn count:|sigstop|Permission denied", ln) else FG
        if ln.startswith("== "):
            col = DIM
        arts.append(fig.text(0.03, 0.88 - i * 0.038, ln, color=col, fontsize=12.5, family="monospace", va="top",
                             visible=False))
    per = 8  # frames per line at 25 fps (0.32 s)
    frames = len(lines) * per + int(a.hold * 25)

    def draw(f):
        k = f // per + 1
        for i, t in enumerate(arts):
            t.set_visible(i < k)
        return arts
    anim = animation.FuncAnimation(fig, draw, frames=frames, blit=False)
    anim.save(a.out, writer=animation.FFMpegWriter(fps=25, codec="libx264", bitrate=4000,
                                                   extra_args=["-pix_fmt", "yuv420p"]), dpi=120)
    print(a.out, len(lines), "lines")


if __name__ == "__main__":
    main()
