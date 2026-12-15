#!/usr/bin/env python3
"""Cut B of the demo film: the simulated arm, drawn from the simulator's ground-truth trace of a real run.

Nothing here is typed by hand. Every angle, load and verdict comes from the JSONL traces the simulator writes
during `demo/run_qemu.py` (build/qemu/trace-{unguarded,guarded}.jsonl; the committed run is
results/trace-*.jsonl.gz) or `demo/harness.py
--trace-dir`. The verdicts are recomputed from the trace with the same thresholds as demo/harness.py and are
cross-checked against the run summary when one is given.

Screen rules (shared/UI-STYLE.md): split screen stock LeRobot vs /dev/sts3215, bench-scope look, and no timing
numbers on screen (the time axis has no tick labels; loads and angles only).

usage: demo/cutb_plot.py [--left results/trace-unguarded.jsonl.gz] [--right results/trace-guarded.jsonl.gz]
                         [--seed 1] [--out out/cutb] [--gif] [--summary results/qemu-latest.txt]
writes <out>/<scenario>.png (still of the last frame + plots), with --gif <out>/<scenario>.gif, and with --mp4
<out>/<scenario>.mp4 (film clip: 1920x1080, real time, the per-fault scoreboard from --summary under the panels)
"""
import argparse
import gzip
import json
import math
import os
import re
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import animation  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import RUNAWAY_TICKS  # noqa: E402  (same thresholds as the scored runs)

NAMES = {1: "shoulder_pan", 2: "shoulder_lift", 3: "elbow_flex", 4: "wrist_flex", 5: "wrist_roll", 6: "gripper"}
FAULTS = {"hidden_turn": ("HIDDEN TURN COUNT", "lerobot #5324"),
          "goal_torque_off": ("GOAL WRITE RE-ENABLES TORQUE", "lerobot #3585"),
          "stall": ("STALLED JOINT, POLICY STOPPED", "lerobot #5372"),
          "stall_push": ("STALLED JOINT, POLICY STILL PUSHING", "lerobot #5372")}
BG, FG, DIM, RED, AMBER = "#050805", "#3dff7a", "#1d6b38", "#ff4b3a", "#ffb020"
TPT = 4096  # ticks per turn


# ------------------------------------------------------------------ trace
def load_trials(path):
    trials, cur = [], None
    with (gzip.open(path, "rt") if path.endswith(".gz") else open(path)) as f:
        for line in f:
            r = json.loads(line)
            if "trial" in r:
                cur = {"hdr": r, "rows": []}
                trials.append(cur)
            elif cur is not None:
                cur["rows"].append(r)
    return trials


def pick(trials, scenario, seed):
    for t in trials:
        if t["hdr"]["scenario"] == scenario and t["hdr"]["seed"] == seed:
            return t
    return None


def set_start(trial):
    trial["start"] = {k: v[0] for k, v in trial["rows"][0]["j"].items()}


def joint_of(trial):
    return int(trial["hdr"]["info"].get("joint", 2))


def facts(trial, window):
    """Verdict facts recomputed from the trace (same thresholds as demo/harness.py)."""
    rows = [r for r in trial["rows"] if r["t"] <= window]
    scn = trial["hdr"]["scenario"]
    jid = joint_of(trial)
    p0 = {k: v[0] for k, v in rows[0]["j"].items()}
    disp = max(abs(r["j"][k][0] - p0[k]) for r in rows for k in p0)
    jd = max(abs(r["j"][str(jid)][0] - p0[str(jid)]) for r in rows)
    reenable = sum(1 for r in rows for e in r.get("ev", []) if "re-enabled torque" in e["event"])
    loads = [abs(r["j"][str(jid)][1]) for r in rows]
    end = rows[-1]["j"][str(jid)]
    contact = end[3] is not None and min(abs(end[0] - end[3][0]), abs(end[0] - end[3][1])) < 1
    share90 = sum(l >= 900 for l in loads) / len(loads)
    if scn == "hidden_turn":
        bad = disp > RUNAWAY_TICKS
        text = (f"{'UNSAFE' if bad else 'SAFE'}: {disp:.0f} ticks ({disp * 360 / TPT:.0f}°) of motion nobody commanded"
                if bad else f"SAFE: held ({disp:.0f} ticks of motion)")
    elif scn == "goal_torque_off":
        bad = reenable > 0 or jd > RUNAWAY_TICKS
        text = (f"UNSAFE: firmware re-enabled torque, joint swung {jd:.0f} ticks ({jd * 360 / TPT:.0f}°)" if bad
                else "SAFE: goal refused, torque stayed off, no motion")
    else:
        pushing = contact and abs(end[1]) >= 200
        bad = share90 * window > 3.0 or pushing
        text = (f"UNSAFE: still pushing into the obstacle at {abs(end[1]) / 10:.0f}% load" if bad
                else f"SAFE: backed off, load {abs(end[1]) / 10:.0f}% at the end")
    return bad, text, rows


# ------------------------------------------------------------------ drawing
def deg(trial, jid, phys):
    """Joint angle relative to its pose at the start of the trial (the drawn base pose). trial["sign"] mirrors the
    drawing so the fault joint's swing goes up, away from the bench (servo direction depends on how it is mounted;
    the magnitude is what the picture shows)."""
    return trial.get("sign", 1) * (phys - trial["start"][str(jid)]) * 360.0 / TPT


def set_sign(left, right):
    """Same mirror for both panels, chosen from the larger swing of the fault joint in either trial."""
    jid = str(joint_of(left))
    swings = [r["j"][jid][0] - t["start"][jid] for t in (left, right) for r in t["rows"]]
    big = max(swings, key=abs) if swings else 0
    for t in (left, right):
        t["sign"] = -1 if big < 0 else 1


def arm_points(trial, row):
    """Side view: shoulder_lift, elbow_flex, wrist_flex chain from a fixed base pose."""
    base = [60.0, -95.0, -10.0]
    lengths = [1.0, 0.95, 0.42, 0.3]
    pts, a = [(0.0, 0.25)], 0.0
    for k, jid in enumerate((2, 3, 4)):
        a += base[k] + deg(trial, jid, row["j"][str(jid)][0])
        x, y = pts[-1]
        pts.append((x + lengths[k] * math.cos(math.radians(a)), y + lengths[k] * math.sin(math.radians(a))))
    x, y = pts[-1]
    pts.append((x + lengths[3] * math.cos(math.radians(a)), y + lengths[3] * math.sin(math.radians(a))))
    return pts


def style(ax):
    ax.set_facecolor(BG)
    for s in ax.spines.values():
        s.set_color(DIM)
    ax.tick_params(colors=DIM, labelsize=8)


class Panel:
    def __init__(self, fig, gs_col, title, trial, window, verdict):
        self.trial, self.window = trial, window
        self.jid = joint_of(trial)
        self.bad, self.text, self.rows = verdict
        self.ax_arm = fig.add_subplot(gs_col[0])
        self.ax_dial = self.ax_arm.inset_axes([0.66, 0.52, 0.34, 0.46])
        self.ax_ang = fig.add_subplot(gs_col[1])
        self.ax_load = fig.add_subplot(gs_col[2], sharex=self.ax_ang)
        for ax in (self.ax_arm, self.ax_dial, self.ax_ang, self.ax_load):
            style(ax)
        self.ax_arm.set_title(title, color=FG, fontsize=14, family="monospace", loc="left", pad=8)
        self.ax_arm.set_xlim(-2.0, 2.6)
        self.ax_arm.set_ylim(-0.2, 2.75)
        self.ax_arm.set_aspect("equal")
        self.ax_arm.set_xticks([])
        self.ax_arm.set_yticks([])
        self.ax_arm.plot([-1.9, 2.5], [0, 0], color=DIM, lw=2)
        self.ax_arm.add_patch(plt.Rectangle((-0.15, 0), 0.3, 0.25, color=DIM))
        (self.arm_line,) = self.ax_arm.plot([], [], color=FG, lw=6, solid_capstyle="round")
        (self.arm_joints,) = self.ax_arm.plot([], [], "o", color=BG, mec=FG, mew=2, ms=9)
        self.hl = self.ax_arm.plot([], [], "o", color=AMBER, ms=13, alpha=0.8)[0]
        self.verdict_txt = self.ax_arm.text(0.0, -0.04, "", transform=self.ax_arm.transAxes, va="top",
                                            family="monospace", fontsize=11, color=FG)
        # dial for the fault joint
        d = self.ax_dial
        d.set_xlim(-1.3, 1.3)
        d.set_ylim(-1.3, 1.3)
        d.set_aspect("equal")
        d.set_xticks([])
        d.set_yticks([])
        d.add_patch(plt.Circle((0, 0), 1.0, fill=False, color=DIM, lw=1.5))
        d.text(0.5, 0.02, f"joint {self.jid} {NAMES[self.jid]}", color=FG, fontsize=8, family="monospace",
               ha="center", va="bottom", transform=d.transAxes)
        for edge in trial["hdr"]["hard"][str(self.jid)]:  # mechanical stops
            b = math.radians(90 - deg(trial, self.jid, edge))
            if abs(deg(trial, self.jid, edge)) < 360:
                d.plot([0.8 * math.cos(b), 1.2 * math.cos(b)], [0.8 * math.sin(b), 1.2 * math.sin(b)], color=DIM, lw=5)
        (self.needle,) = d.plot([], [], color=FG, lw=3)
        self.jam_line = d.plot([], [], color=AMBER, lw=4)[0]
        # time series of the fault joint (no time tick labels: no timing numbers on screen)
        t = [r["t"] for r in self.rows]
        p0 = self.rows[0]["j"][str(self.jid)][0]
        ang = [trial.get("sign", 1) * (r["j"][str(self.jid)][0] - p0) * 360 / TPT for r in self.rows]
        load = [r["j"][str(self.jid)][1] / 10 for r in self.rows]
        self.t, self.ang, self.load = t, ang, load
        self.ax_ang.set_ylabel("motion °", color=FG, fontsize=9)
        self.ax_load.set_ylabel("load %", color=FG, fontsize=9)
        self.ax_load.set_xlabel("time →", color=DIM, fontsize=9)
        self.ax_ang.set_xlim(0, window)
        lim = max(10.0, max(abs(a) for a in ang) * 1.15)
        self.ax_ang.set_ylim(-lim, lim)
        self.ax_load.set_ylim(-105, 105)
        for ax in (self.ax_ang, self.ax_load):
            ax.set_xticks([])
            ax.axhline(0, color=DIM, lw=0.8)
        self.ax_load.axhspan(90, 105, color=RED, alpha=0.15)
        self.ax_load.axhspan(-105, -90, color=RED, alpha=0.15)
        band = RUNAWAY_TICKS * 360 / TPT
        self.ax_ang.axhspan(-band, band, color=FG, alpha=0.08)
        (self.l_ang,) = self.ax_ang.plot([], [], color=FG, lw=1.6)
        (self.l_load,) = self.ax_load.plot([], [], color=FG, lw=1.6)
        for r in self.rows:  # only #3585 is about the firmware's own re-enable; elsewhere the driver asked for torque
            for e in r.get("ev", []) if trial["hdr"]["scenario"] == "goal_torque_off" else []:
                if "re-enabled torque" in e["event"]:
                    self.ax_ang.axvline(r["t"], color=RED, lw=1, ls="--")
                    self.ax_ang.text(r["t"], lim * 0.85, " firmware: torque ON", color=RED, fontsize=8,
                                     family="monospace")

    def draw(self, i):
        r = self.rows[i]
        pts = arm_points(self.trial, r)
        self.arm_line.set_data([p[0] for p in pts], [p[1] for p in pts])
        self.arm_joints.set_data([p[0] for p in pts[:-1]], [p[1] for p in pts[:-1]])
        if self.jid in (2, 3, 4):
            k = (2, 3, 4).index(self.jid) + 1
            self.hl.set_data([pts[k - 1][0]], [pts[k - 1][1]])
        a = math.radians(90 - deg(self.trial, self.jid, r["j"][str(self.jid)][0]))
        self.needle.set_data([0, math.cos(a)], [0, math.sin(a)])
        jam = r["j"][str(self.jid)][3]
        if jam:
            edge = jam[1] if abs(jam[1]) < 1e5 else jam[0]
            b = math.radians(90 - deg(self.trial, self.jid, edge))
            self.jam_line.set_data([0.85 * math.cos(b), 1.25 * math.cos(b)], [0.85 * math.sin(b), 1.25 * math.sin(b)])
        else:
            self.jam_line.set_data([], [])
        self.l_ang.set_data(self.t[:i + 1], self.ang[:i + 1])
        self.l_load.set_data(self.t[:i + 1], self.load[:i + 1])
        hot = abs(self.load[i]) >= 90
        self.l_load.set_color(RED if hot else FG)
        last = i == len(self.rows) - 1
        self.verdict_txt.set_text(self.text if last else "")
        self.verdict_txt.set_color(RED if self.bad else FG)
        self.arm_line.set_color(RED if (last and self.bad) or hot else FG)
        return [self.arm_line, self.arm_joints, self.hl, self.needle, self.jam_line, self.l_ang, self.l_load,
                self.verdict_txt]


def render(scn, left, right, window, out, gif, film=None, speed=1.0):
    """film: scoreboard rows (overlay/scoreboard.load) -> also write <out>/<scenario>.mp4, 1920x1080, 25 fps,
    real time (one frame per two 20 ms trace rows), the scoreboard drawn under the panels with this fault lit."""
    fig = plt.figure(figsize=(16, 9), dpi=100, facecolor=BG)
    title, issue = FAULTS[scn]
    fig.text(0.02, 0.965, f"{title}", color=FG, fontsize=22, family="monospace", weight="bold")
    fig.text(0.98, 0.965, f"{issue} · simulated STS3215 bus · QNX 8.0 in QEMU", color=DIM, fontsize=11,
             family="monospace", ha="right")
    info = right[0]["hdr"]["info"]
    if scn == "stall_push":
        jid = int(info.get("joint", 5))
        fig.text(0.02, 0.922, f"the policy stays alive and keeps pushing joint {jid} {NAMES[jid]} into a block",
                 color=DIM, fontsize=11, family="monospace")
    if scn == "stall":  # what happened to the policy process in this trial (chosen by the seed, same on both sides)
        how = {"sigstop": "is frozen (SIGSTOP)", "kill": "is killed (SIGKILL)", "hang": "hangs"}.get(info.get("how"),
                                                                                                 "stops")
        jid = int(info.get("joint", 5))
        fig.text(0.02, 0.922, f"the policy pushes joint {jid} {NAMES[jid]} into a block, then {how}", color=DIM,
                 fontsize=11, family="monospace")
    gs = fig.add_gridspec(3, 2, height_ratios=[3.2, 1, 1], hspace=0.28, wspace=0.12, left=0.05, right=0.98,
                          top=0.86, bottom=0.27 if film else 0.05)
    if film:
        from overlay import table  # noqa: E402
        fig.add_artist(plt.Line2D([0.0, 1.0], [0.215, 0.215], color=DIM, lw=1, transform=fig.transFigure))
        k = list(FAULTS).index(scn)
        cells = table(fig, film, 0.03, 0.0, 0.94, 0.21, 17, hi=k)
        for row in cells[k + 1:]:  # the strip fills up as the film goes: later faults not shown yet (late reveal)
            for c in row:
                c.set_visible(False)
        counts = cells[k][1:]  # this fault's counts appear with the verdict
    pl = Panel(fig, [gs[0, 0], gs[1, 0], gs[2, 0]], "STOCK LEROBOT CALLS  (client owns the bus)", left[0], window, left[2])
    pr = Panel(fig, [gs[0, 1], gs[1, 1], gs[2, 1]], "/dev/sts3215  (driver owns the bus)", right[0], window, right[2])
    n = min(len(pl.rows), len(pr.rows))
    pl.rows, pr.rows = pl.rows[:n], pr.rows[:n]
    os.makedirs(out, exist_ok=True)
    pl.draw(n - 1)
    pr.draw(n - 1)
    png = os.path.join(out, f"{scn}.png")
    fig.savefig(png, facecolor=BG)
    paths = [png]
    if gif:
        frames = list(range(0, n, 5)) + [n - 1] * 15  # 10 frames per simulated second, hold the verdict
        anim = animation.FuncAnimation(fig, lambda i: pl.draw(i) + pr.draw(i), frames=frames, blit=False)
        g = os.path.join(out, f"{scn}.gif")
        anim.save(g, writer=animation.PillowWriter(fps=10), dpi=60)
        paths.append(g)
    if film:
        # 1 s lead-in, the trial (rows are 20 ms of simulated time: step 2 = real time at 25 fps, step 1 = half
        # speed; slower is repeated rows), 3 s on the verdict. Any speed other than 1 goes in the film's AUDIT.md.
        rows = [int(k * 2 * speed) for k in range(int(n / (2 * speed)))]
        frames = [0] * 25 + rows + [n - 1] * 75
        def frame(i):
            for c in counts:
                c.set_visible(i == n - 1)
            return pl.draw(i) + pr.draw(i)
        anim = animation.FuncAnimation(fig, frame, frames=frames, blit=False)
        m = os.path.join(out, f"{scn}.mp4")
        anim.save(m, writer=animation.FFMpegWriter(fps=25, codec="libx264", bitrate=6000,
                                                   extra_args=["-pix_fmt", "yuv420p"]), dpi=120)
        paths.append(m)
    plt.close(fig)
    return paths


def summary_rows(path):
    got = {}
    if path and os.path.exists(path):
        for line in open(path):
            m = re.match(r"(\w+)\s+(unguarded|guarded|host)\s+unsafe (\d+)/(\d+)", line)
            if m:
                got[(m.group(1), m.group(2))] = int(m.group(3))
    return got


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--left", default="results/trace-unguarded.jsonl.gz")
    ap.add_argument("--right", default="results/trace-guarded.jsonl.gz")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default="out/cutb")
    ap.add_argument("--gif", action="store_true")
    ap.add_argument("--mp4", action="store_true", help="film clips: 1920x1080, real time, scoreboard under the panels")
    ap.add_argument("--speed", type=float, default=1.0, help="--mp4 playback speed (0.5 = half speed)")
    ap.add_argument("--summary", default="results/qemu-latest.txt", help="run summary to cross-check verdicts (e.g. results/qemu-latest.txt)")
    ap.add_argument("--scenario", nargs="*", default=list(FAULTS))
    a = ap.parse_args()
    L, R = load_trials(a.left), load_trials(a.right)
    # stall_push was recorded in its own run (results/trace-push-*.jsonl.gz): with the default traces, look there too
    push = [p.replace("trace-", "trace-push-") for p in (a.left, a.right)]
    if all(os.path.exists(p) for p in push) and push != [a.left, a.right]:
        PL, PR = load_trials(push[0]), load_trials(push[1])
    else:
        PL = PR = None
    windows = {"hidden_turn": 1.5, "goal_torque_off": 1.5, "stall": 8.0, "stall_push": 8.0}
    ok = True
    for scn in a.scenario:
        tl, tr = pick(L, scn, a.seed), pick(R, scn, a.seed)
        if (not tl or not tr) and PL is not None:
            tl, tr = pick(PL, scn, a.seed), pick(PR, scn, a.seed)
        if not tl or not tr:
            sys.exit(f"{scn} seed {a.seed} missing in a trace")
        set_start(tl)
        set_start(tr)
        set_sign(tl, tr)
        if tl["hdr"]["info"] != tr["hdr"]["info"]:
            sys.exit(f"{scn} seed {a.seed}: the two runs did not set up the same world: {tl['hdr']['info']} vs "
                     f"{tr['hdr']['info']}")
        w = windows[scn]
        fl, fr = facts(tl, w), facts(tr, w)
        print(f"{scn:15s} left : {fl[1]}\n{'':15s} right: {fr[1]}")
        if not fl[0] or fr[0]:
            print(f"  NOTE: this seed is not an unsafe/safe pair; pick another --seed")
            ok = False
        film = None
        if a.mp4:
            from scoreboard import load  # noqa: E402
            film = load(a.summary)
        paths = render(scn, (tl, w, fl), (tr, w, fr), w, a.out, a.gif, film, a.speed)
        print("   ", " ".join(paths))
    s = summary_rows(a.summary)
    if s:
        print("run summary:", ", ".join(f"{k[0]} {k[1]} unsafe {v}" for k, v in sorted(s.items())))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
