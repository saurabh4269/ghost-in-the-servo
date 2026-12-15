#!/usr/bin/env python3
"""Build the v2 arcade UI's feed and arm renders from a recorded run. Nothing is typed by hand.

Inputs (the same files the current visual reads, demo/cutb_plot.py and demo/scoreboard.py):
  --run results/current-driver (default): one complete run_qemu.py --trials 3 run of the current driver:
      trace-{unguarded,guarded}.jsonl.gz   simulator ground truth (sim --trace), every scenario
      guarded.log                          the driver's own console lines (small print only)
      summary.txt                          per-scenario counts (scoreboard)
  If the run has no traces, the older split layout is used: results/trace-*.jsonl.gz (the film's run),
  results/trace-push-*.jsonl.gz (the stall_push boots), results/qemu-guarded.log, qemu-push-guarded.log.

Outputs:
  ui/v2/data/feed.js        window.FEED: per fault, both runs of one seed sampled from the trace, verdict facts
                            recomputed with demo/harness.py's thresholds, driver log lines, scoreboard counts
  ui/v2/frames/*.webp       MuJoCo renders of the SO-101 (upstream MJCF) posed from the trace's joint positions

usage (from projects/sts3215):  ../sleeper-agent/.venv/bin/python ui/v2/tools/build.py [--seed 1] [--no-frames]
Needs mujoco + Pillow (the sleeper-agent venv has both). Renders ~300 small frames offscreen: under a minute.
"""
import argparse
import gzip
import hashlib
import io
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
V2 = os.path.dirname(HERE)
ROOT = os.path.normpath(os.path.join(V2, "../.."))
sys.path.insert(0, os.path.join(ROOT, "demo"))
sys.path.insert(0, os.path.join(ROOT, "sim"))
sys.path.insert(0, HERE)
from harness import RUNAWAY_TICKS, STALL_LIMIT_S  # noqa: E402  (same thresholds as the scored runs)
from scoreboard import load as load_scoreboard  # noqa: E402

TPT = 4096
NAMES = {1: "shoulder_pan", 2: "shoulder_lift", 3: "elbow_flex", 4: "wrist_flex", 5: "wrist_roll", 6: "gripper"}
FAULTS = [
    # key, left trace, right trace, guest log, window s, trace rows per frame, playback speed
    ("hidden_turn", "trace-unguarded", "trace-guarded", "qemu-guarded.log", 1.4, 1, 0.5),
    ("goal_torque_off", "trace-unguarded", "trace-guarded", "qemu-guarded.log", 1.3, 1, 0.5),
    ("stall", "trace-unguarded", "trace-guarded", "qemu-guarded.log", 8.0, 4, 1.0),
    ("stall_push", "trace-push-unguarded", "trace-push-guarded", "qemu-push-guarded.log", 8.0, 4, 1.0),
]

# Rest poses for the render (radians, MJCF joint order). The fault joint's motion from the trace is added on top.
POSE_SWING = [0.0, -0.55, 1.35, 0.55, 0.0, 0.12]   # #5324 / #3585: upright ready pose; the runaway swings it forward
POSE_STALL = [0.0, 0.55, 0.55, 1.05, 0.0, 0.12]    # #5372: reaching down, gripper about to press on a block
W, H = 1120, 840
CAM_SWING = {"lookat": (0.0, 0.0, 0.19), "distance": 0.58, "azimuth": -90, "elevation": -12}  # side-on
CAM_STALL = {"lookat": (0.04, 0.0, 0.135), "distance": 0.64, "azimuth": -90, "elevation": -12}  # side-on


# ------------------------------------------------------------------ trace
def load_trials(path):
    trials, cur = [], None
    with gzip.open(path, "rt") as f:
        for line in f:
            r = json.loads(line)
            if "trial" in r:
                cur = {"hdr": r, "rows": []}
                trials.append(cur)
            elif cur is not None:
                cur["rows"].append(r)
    return trials


def pick(trials, scn, seed):
    for t in trials:
        if t["hdr"]["scenario"] == scn and t["hdr"]["seed"] == seed:
            return t
    sys.exit(f"{scn} seed {seed} missing")


def facts(trial, window):
    """Verdict facts recomputed from the trace, same rules as demo/cutb_plot.py facts() / demo/harness.py."""
    rows = [r for r in trial["rows"] if r["t"] <= window]
    scn = trial["hdr"]["scenario"]
    jid = str(trial["hdr"]["info"].get("joint", 2))
    p0 = {k: v[0] for k, v in rows[0]["j"].items()}
    disp = max(abs(r["j"][k][0] - p0[k]) for r in rows for k in p0)
    jd = max(abs(r["j"][jid][0] - p0[jid]) for r in rows)
    reenable = sum(1 for r in rows for e in r.get("ev", []) if "re-enabled torque" in e["event"])
    loads = [abs(r["j"][jid][1]) for r in rows]
    end = rows[-1]["j"][jid]
    contact = end[3] is not None and min(abs(end[0] - end[3][0]), abs(end[0] - end[3][1])) < 1
    share90 = sum(l >= 900 for l in loads) / len(loads)
    f = {"disp_ticks": round(disp, 1), "joint_disp_ticks": round(jd, 1), "reenables": reenable,
         "end_load_pct": round(abs(end[1]) / 10), "peak_load_pct": round(max(loads) / 10),
         "contact_at_end": contact}
    if scn == "hidden_turn":
        f["unsafe"] = disp > RUNAWAY_TICKS
    elif scn == "goal_torque_off":
        f["unsafe"] = reenable > 0 or jd > RUNAWAY_TICKS
    else:
        pushing = contact and abs(end[1]) >= 200
        f["over_limit"] = share90 * window > STALL_LIMIT_S
        f["pushing_at_end"] = pushing
        f["unsafe"] = f["over_limit"] or pushing
    f["disp_deg"] = round(disp * 360 / TPT, 1)
    f["joint_disp_deg"] = round(jd * 360 / TPT, 1)
    return f, rows


def guest_lines(log, scn, seed):
    """Driver console lines of one guarded trial (between 'TRIAL guarded <scn> seed <n>' and its RESULT)."""
    out, on = [], False
    for line in open(log, errors="replace"):
        if line.startswith(f"TRIAL guarded {scn} seed {seed}:"):
            on = True
            continue
        if on and (line.startswith("RESULT") or line.startswith("TRIAL")):
            break
        if on and line.startswith("sts3215:") and "claimed" not in line and "adopted" not in line:
            out.append(line.strip()[len("sts3215: "):])
    return out


# ------------------------------------------------------------------ render
class Renderer:
    def __init__(self, pose, block=None, cam=None):
        import mujoco
        from scene import build, camera
        self.mj = mujoco
        self.m = build(W, H, block=block)
        self.d = mujoco.MjData(self.m)
        self.r = mujoco.Renderer(self.m, H, W)
        self.cam = camera(**(cam or {}))
        self.pose = pose
        # the shoulder_lift servo (in the 'shoulder' body) gets its own material so it can show load
        m = self.m
        self.hot = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_MATERIAL, "motor_hot")
        for g in range(m.ngeom):
            if m.body(m.geom_bodyid[g]).name == "shoulder" and m.mesh(m.geom_dataid[g]).name == "sts3215_03a_v1":
                m.geom_matid[g] = self.hot
        self.base_rgba = m.mat_rgba[self.hot].copy()

    def set(self, lift_offset, heat):
        m, d = self.m, self.d
        d.qpos[:] = self.pose
        d.qpos[m.joint("shoulder_lift").qposadr[0]] += lift_offset
        self.mj.mj_forward(m, d)
        hot = [0.93, 0.36, 0.22, 1.0]
        m.mat_rgba[self.hot] = [self.base_rgba[i] * (1 - heat) + hot[i] * heat for i in range(4)]
        m.mat_emission[self.hot] = 0.9 * heat

    def tip(self):
        """Lowest world point of the gripper + jaw meshes (to place the #5372 block under it)."""
        import numpy as np
        m, d = self.m, self.d
        zs = []
        for g in range(m.ngeom):
            b = m.body(m.geom_bodyid[g]).name
            if b in ("gripper", "moving_jaw_so101_v1") and m.geom_group[g] == 2 and m.geom_dataid[g] >= 0:
                mid = m.geom_dataid[g]
                v = m.mesh_vert[m.mesh_vertadr[mid]:m.mesh_vertadr[mid] + m.mesh_vertnum[mid]]
                w = v @ d.geom_xmat[g].reshape(3, 3).T + d.geom_xpos[g]
                zs.append(w[np.argmin(w[:, 2])])
        return min(zs, key=lambda p: p[2])

    def ghost(self):
        """Arm-only RGBA of the current pose (segmentation mask), overlaid faintly to show where the arm started."""
        import numpy as np
        from PIL import Image
        self.r.update_scene(self.d, self.cam)
        rgb = self.r.render().copy()
        self.r.enable_segmentation_rendering()
        self.r.update_scene(self.d, self.cam)
        seg = self.r.render()
        self.r.disable_segmentation_rendering()
        m = self.m
        ids = seg[:, :, 0]
        arm = np.zeros(ids.shape, bool)
        for g in range(m.ngeom):
            if m.geom_bodyid[g] != 0:
                arm |= ids == g
        a = (arm * 255).astype("uint8")
        img = Image.fromarray(np.dstack([rgb, a]), "RGBA")
        buf = io.BytesIO()
        img.save(buf, "WEBP", quality=80)
        return buf.getvalue()

    def px(self, scale=0.4):
        """Pixel-art sprite of the current pose for the arcade UI: the MuJoCo render at `scale` (448x336 from the
        1120x840 render: 2 screen px per sprite px), each link in its own two-tone ramp (warm tan / cool ivory,
        alternating from base to jaw) so the links read apart, the servo cases dark, the loaded servo arcade red,
        a dark seam where one part meets another and a 1-px dark outline round the arm. Parts come from MuJoCo's
        segmentation, shading from the render's brightness."""
        import numpy as np
        from PIL import Image, ImageFilter
        self.r.update_scene(self.d, self.cam)
        rgb = self.r.render().copy()
        self.r.enable_segmentation_rendering()
        self.r.update_scene(self.d, self.cam)
        seg = self.r.render()
        self.r.disable_segmentation_rendering()
        m = self.m
        ids = seg[:, :, 0].astype(int)
        links = ["base", "shoulder", "upper_arm", "lower_arm", "wrist", "gripper", "moving_jaw_so101_v1"]
        cls = np.zeros(ids.shape, int)  # 0 background, 1..7 links, 10 servo case, 11 loaded servo, 20 block
        for g in range(m.ngeom):
            if m.geom_bodyid[g] == 0:
                if m.geom(g).name == "block":
                    cls[ids == g] = 20
                continue
            mat = m.geom_matid[g]
            if mat == self.hot:
                c = 11
            elif mat >= 0 and "sts3215" in m.material(mat).name:
                c = 10
            else:
                b = m.body(m.geom_bodyid[g]).name
                c = 1 + (links.index(b) if b in links else 0)
            cls[ids == g] = c
        h, w = int(ids.shape[0] * scale), int(ids.shape[1] * scale)
        small = np.asarray(Image.fromarray(rgb).resize((w, h), Image.BOX)).astype(int)
        part = np.asarray(Image.fromarray(cls.astype("uint8")).resize((w, h), Image.NEAREST)).astype(int)
        lum = 0.3 * small[:, :, 0] + 0.59 * small[:, :, 1] + 0.11 * small[:, :, 2]
        shade = np.digitize(lum, [70, 130, 190])  # 4 steps: shadow, mid, lit, highlight
        tan = [(92, 58, 60), (176, 120, 92), (228, 178, 128), (250, 222, 178)]
        ivory = [(70, 64, 96), (138, 132, 170), (205, 204, 228), (240, 240, 250)]
        case = [(22, 18, 40), (44, 38, 70), (78, 70, 112), (120, 112, 156)]
        hot = [(120, 20, 30), (200, 40, 40), (255, 70, 60), (255, 140, 110)]
        block = [(58, 72, 112), (92, 116, 168), (136, 160, 208), (178, 198, 236)]  # the foam block: cool slate
        ramps = {1: tan, 2: ivory, 3: tan, 4: ivory, 5: tan, 6: ivory, 7: ivory, 10: case, 11: hot, 20: block}
        heat = float(m.mat_emission[self.hot]) / 0.9
        out = np.zeros((h, w, 4), "uint8")
        for c, ramp in ramps.items():
            sel = part == c
            if not sel.any():
                continue
            if c == 11 and heat < 0.35:  # the loaded servo only turns red under real load
                ramp = case
            out[sel, :3] = np.array(ramp)[shade[sel]]
            out[sel, 3] = 255
        solid = part > 0
        seam = np.zeros_like(solid)
        for dy, dx in ((0, 1), (1, 0)):
            nb = np.roll(np.roll(part, -dy, 0), -dx, 1)
            seam |= solid & (nb > 0) & (nb != part)
        out[seam, :3] = (26, 16, 44)
        ring = np.asarray(Image.fromarray((solid * 255).astype("uint8")).filter(ImageFilter.MaxFilter(3))) > 0
        out[ring & ~solid] = (12, 8, 26, 255)
        buf = io.BytesIO()
        Image.fromarray(out, "RGBA").save(buf, "PNG", optimize=True)
        return buf.getvalue()

    def png(self):
        from PIL import Image
        self.r.update_scene(self.d, self.cam)
        img = Image.fromarray(self.r.render())
        buf = io.BytesIO()
        img.save(buf, "WEBP", quality=84, method=5)
        return buf.getvalue()


def sign_for(left, jid):
    """Mirror so the larger swing of the fault joint goes in +shoulder_lift (forward / down in the render)."""
    p0 = left["rows"][0]["j"][jid][0]
    big = max((r["j"][jid][0] - p0 for r in left["rows"]), key=abs)
    return -1 if big < 0 else 1


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--run", default="results/current-driver",
                    help="one complete run_qemu.py run: trace-{unguarded,guarded}.jsonl.gz, guarded.log, summary.txt. "
                         "Without its traces, the older split layout in results/ is used (film run + push run)")
    ap.add_argument("--summary", default=None)
    ap.add_argument("--no-frames", action="store_true")
    a = ap.parse_args()
    res = os.path.join(ROOT, "results")
    run = os.path.join(ROOT, a.run)
    a.summary = a.summary or os.path.join(run, "summary.txt")
    faults = FAULTS
    if all(os.path.exists(os.path.join(run, f)) for f in ("trace-unguarded.jsonl.gz", "trace-guarded.jsonl.gz",
                                                          "guarded.log")):
        rel = os.path.relpath(run, res)
        faults = [(k, f"{rel}/trace-unguarded", f"{rel}/trace-guarded", f"{rel}/guarded.log") + tuple(rest)
                  for k, _lt, _rt, _g, *rest in FAULTS]
    frames_dir = os.path.join(V2, "frames")
    os.makedirs(frames_dir, exist_ok=True)
    cache = {}
    feed = {"seed": a.seed, "source": {}, "faults": [], "scoreboard": [], "normal": {}}
    for key, lt, rt, glog, window, step, speed in faults:
        L = pick(load_trials(os.path.join(res, lt + ".jsonl.gz")), key, a.seed)
        R = pick(load_trials(os.path.join(res, rt + ".jsonl.gz")), key, a.seed)
        if L["hdr"]["info"] != R["hdr"]["info"]:
            sys.exit(f"{key}: the two runs set up different worlds")
        info = L["hdr"]["info"]
        jid = str(info.get("joint", 2))
        fl, rows_l = facts(L, window)
        fr, rows_r = facts(R, window)
        n = min(len(rows_l), len(rows_r))
        sgn = sign_for(L, jid)
        stall = key.startswith("stall")
        pose = POSE_STALL if stall else POSE_SWING
        block = None
        rend = None
        if not a.no_frames:
            if stall:  # block top where the gripper is when the joint reaches the jam edge
                probe = Renderer(pose)
                jam = rows_l[-1]["j"][jid][3]
                edge = jam[1] if abs(jam[1]) < 1e5 else jam[0]
                probe.set(sgn * (edge - rows_l[0]["j"][jid][0]) * 2 * math.pi / TPT, 0)
                tp = probe.tip()
                hz = max(0.01, tp[2] / 2)
                r = math.hypot(tp[0], tp[1]) or 1.0
                block = {"size": [0.032, 0.032, hz], "pos": [tp[0] + 0.022 * tp[0] / r, tp[1] + 0.022 * tp[1] / r, hz]}
            rend = Renderer(pose, block, CAM_STALL if stall else CAM_SWING)
        ghost = None
        if rend:
            rend.set(0.0, 0.0)
            ghost = f"{key}-ghost.webp"
            with open(os.path.join(frames_dir, ghost), "wb") as gf:
                gf.write(rend.ghost())
            with open(os.path.join(frames_dir, f"px-{key}-ghost.png"), "wb") as gf:
                gf.write(rend.px())
        sides = {}
        for side, trial, rows in (("stock", L, rows_l), ("driver", R, rows_r)):
            p0 = rows[0]["j"][jid][0]
            samples = []
            for i in range(0, n, step):
                r = rows[i]
                pos, load, torque = r["j"][jid][0], r["j"][jid][1], r["j"][jid][2]
                deg = (pos - p0) * 360 / TPT
                heat = min(1.0, abs(load) / 970)
                ev = [e["event"] for rr in rows[max(0, i - step + 1):i + 1] for e in rr.get("ev", [])
                      if e["id"] == int(jid)]
                fname = None
                if rend:
                    k = (round(sgn * deg, 2), round(heat * 12) / 12)
                    if k not in cache.setdefault(key, {}):
                        rend.set(math.radians(k[0]), k[1])
                        blob = rend.png()
                        h = hashlib.sha1(blob).hexdigest()[:10]
                        fname = f"{key}-{h}.webp"
                        with open(os.path.join(frames_dir, fname), "wb") as f:
                            f.write(blob)
                        with open(os.path.join(frames_dir, "px-" + fname.replace(".webp", ".png")), "wb") as f:
                            f.write(rend.px())
                        cache[key][k] = fname
                    fname = cache[key][k]
                samples.append({"t": r["t"], "deg": round(deg, 2), "load": round(load / 10, 1), "torque": torque,
                                "ev": ev, "f": fname, "px": fname and "px-" + fname.replace(".webp", ".png")})
            sides[side] = {"facts": fl if side == "stock" else fr, "samples": samples}
        # ghost: the pose at the start of the trial (same for both sides)
        feed["faults"].append({
            "key": key, "issue": {"hidden_turn": "#5324", "goal_torque_off": "#3585", "stall": "#5372",
                                  "stall_push": "#5372"}[key],
            "joint": int(jid), "joint_name": NAMES[int(jid)], "info": info, "window": window,
            "ghost": ghost, "px_ghost": f"px-{key}-ghost.png", "fps": 50 / step, "speed": speed, "stock": sides["stock"], "driver": sides["driver"],
            "driver_log": guest_lines(os.path.join(res, glog), key, a.seed),
            "source": {"stock": f"results/{lt}.jsonl.gz", "driver": f"results/{rt}.jsonl.gz",
                       "log": f"results/{glog}"},
        })
        print(f"{key:16s} stock unsafe={fl['unsafe']} {fl['joint_disp_deg']}deg load {fl['end_load_pct']}% | "
              f"driver unsafe={fr['unsafe']} {fr['joint_disp_deg']}deg load {fr['end_load_pct']}% | "
              f"{len(set(cache.get(key, {}).values()))} frames")
    for label, missed, nu, caught, ng in load_scoreboard(a.summary):
        feed["scoreboard"].append({"label": label, "missed": missed, "n_stock": nu, "caught": caught, "n_driver": ng})
    for line in open(a.summary):
        m = re.match(r"normal\s+(unguarded|guarded)\s+unsafe (\d+)/(\d+)", line)
        if m:
            feed["normal"][m.group(1)] = {"failed": int(m.group(2)), "n": int(m.group(3))}
    feed["source"]["summary"] = os.path.relpath(a.summary, ROOT)
    feed["source"]["summary_head"] = open(a.summary).readline().strip("# \n")
    with open(os.path.join(V2, "data", "feed.js"), "w") as f:
        f.write("// generated by ui/v2/tools/build.py from results/ (do not edit by hand)\nwindow.FEED = ")
        json.dump(feed, f, separators=(",", ":"))
        f.write(";\n")
    print("wrote data/feed.js; scoreboard:", [(s["label"], s["missed"], s["caught"]) for s in feed["scoreboard"]])


if __name__ == "__main__":
    main()
