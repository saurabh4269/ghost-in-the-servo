#!/usr/bin/env python3
"""Ghost in the Servo: every cue of the film in one place -> remotion/public/gits/timeline.json.
Times are film seconds. Footage = headless captures of ui/v2 (capture.sh). Log lines are copied verbatim
from results/ (file:line next to each)."""
import json, os
G = "gits"; SH = f"{G}/shots"
V, VO, SFX, MUS = [], [], [], []

def frames(d, start, dur, frm=0.0, **kw): V.append({"type": "frames", "dir": f"{SH}/{d}", "start": start, "dur": dur, "from": frm, **kw})
def still(d, start, dur, zoom=None): frames(d, start, dur, 0.0, rate=0.0001, **({"zoom": zoom} if zoom else {}))
def custom(kind, start, dur, **props): V.append({"type": "custom", "kind": kind, "start": start, "dur": dur, "props": props})
def strip(start, dur, text, tone="neutral", variant="log", **kw): custom("strip", start, dur, text=text, tone=tone, variant=variant, **kw)
def flip(at): custom("flip", at - 0.15, 0.3)
def vo(cid, at): VO.append({"id": cid, "at": at})
def sfx(name, at, vol=0.7, duck=None): SFX.append({"src": f"{G}/sfx/{name}.wav", "at": at, "volume": vol, "duck": (at > 11.0) if duck is None else duck})
def music(src, start, end, frm=0.0, vol=0.32, fi=0.05, fo=0.4): MUS.append({"src": f"{G}/music/{src}.wav", "start": start, "end": end, "from": frm, "volume": vol, "fadeIn": fi, "fadeOut": fo, "loop": True})

# ---------------- 0.0-9.8 COLD OPEN: Level 1 played live (READY? lengthened by one 1 s blink cycle)
frames("l1", 0.0, 1.0, 0.0)                   # READY? page 0-1
frames("l1", 1.0, 8.8, 0.0)                   # page 0 -> 8.8: swing at film 3.1-4.3, reveal (LIFE LOST / BLOCKED) at 5.6
vo("c01", 0.05); vo("c02", 3.15); vo("c03", 5.55); vo("c04", 8.5)
sfx("coin", 0.0, 0.6); sfx("bell", 0.45, 0.45); sfx("blip", 1.0, 0.35); sfx("blip", 2.0, 0.35)
sfx("whine", 3.0, 0.55); sfx("whoosh", 3.5, 0.5); sfx("clunk", 4.3, 0.6)
sfx("lifelost", 5.6, 0.55); sfx("blocked", 5.65, 0.6)

# ---------------- 9.8-11.6 TITLE
flip(9.8)
still("l1_end", 9.8, 1.8)
custom("stinger", 9.8, 1.8, text="GHOST IN THE SERVO", dim=0.6)
vo("c05", 9.95); sfx("stinger", 9.8, 0.38, duck=False)
music("bed", 9.8, 49.4, 0.0, fi=0.05, fo=0.25)  # bed enters on the title; stops dead at the freeze

# ---------------- 11.6-17.6 THE MOMENT
t = 11.6                                        # "Rewind": READY? blinking (1 s cycles of page 0-1) ...
while t < 17.3 - 1e-6: frames("l1", t, min(1.0, 17.3 - t), 0.0); t += 1.0
frames("l1", 17.3, 6.9, 1.4)                    # ... then the same Level 1 run replays: swing 18.0-19.2, reveal 20.5
vo("c06", 11.8); sfx("enter", 17.15, 0.6)

# ---------------- 17.6-24.2 THE SECRET (hidden turn)
vo("c07", 17.7); sfx("chime", 18.4, 0.45)
strip(19.3, 1.9, "SERVO SAYS 2120 · SERVO THINKS 6216", variant="data")          # qemu-guarded.log:35 (present 2120, extended 6216)
strip(21.3, 2.9, "LEROBOT #5324 · #3585 · #5372 · REPORTED BY SO-101 OWNERS", variant="data")  # research/issue-*.txt

# ---------------- 24.2-30.8 WHY TODAY FAILS
frames("l1", 24.2, 6.6, 8.3, zoom={"from": 1.0, "to": 1.035, "x": 0.25, "y": 0.6})   # verdict held
vo("c08", 24.3); sfx("deny", 30.2, 0.45)

# ---------------- 30.8-38.6 THE INSIGHT
frames("l1", 30.8, 7.8, 9.0, zoom={"from": 1.0, "to": 1.035, "x": 0.75, "y": 0.6})
custom("stinger", 31.5, 2.2, text="NEVER LET THE PLAYER BE THE REFEREE", dim=0.55, size=40, y=500)
vo("c09", 30.9); sfx("blip", 32.3, 0.4)
strip(34.0, 2.6, "sts3215: running as uid 99 gid 99")                               # qemu-guarded.log:19
strip(36.8, 1.8, "sts_demo: unguarded mode needs -u <raw bus device>: Permission denied", tone="red")  # qemu-guarded.log:30

# ---------------- 38.6-46.0 LEVEL 2 GHOST TORQUE (played live from page 0.9; reveal at film 42.1)
frames("l2", 38.6, 7.4, 0.9)
vo("c10", 38.7); vo("c11", 42.75)
sfx("theremin", 39.5, 0.5); sfx("lifelost", 42.1, 0.45, duck=False); sfx("blocked", 42.15, 0.5, duck=False)
strip(42.4, 3.6, "sts3215: REFUSED EPERM GOAL_TORQUE_OFF joint 2 shoulder_lift: torque is off by host intent; goal 244 would re-enable it in firmware (lerobot #3585)", tone="red")  # qemu-guarded.log:62

# ---------------- 46.0-61.0 LEVEL 3 FROZEN PUSH: the strong example + twist (real time)
frames("l3", 46.0, 1.0, 0.0)                  # READY? one extra blink
frames("l3", 47.0, 14.0, 0.0)                 # page 0 -> 14: push at 49.0, driver lets go at ~49.4, reveal at 56.8
vo("c12", 46.6)
sfx("strain", 48.9, 0.3); sfx("tapestop", 49.0, 0.35)
strip(49.4, 2.4, "policy process 49162: sigstop")                                                  # qemu-guarded.log:103
vo("c13", 50.8)
sfx("lifelost", 56.8, 0.5, duck=False); sfx("blocked", 56.85, 0.55, duck=False)
vo("c14", 57.0)
strip(57.0, 3.6, "sts3215: controller pid 49162 lost (heartbeat missed): applying HOLD", tone="green")  # qemu-guarded.log:104
music("bed", 56.8, 71.6, 40.0, fi=0.1, fo=0.3)

# ---------------- 61.0-71.6 LEVEL 4 ENDLESS PUSH (real time; driver backs off at ~64.0, reveal at 70.1)
frames("l4", 61.0, 10.6, 0.0)
vo("c15", 61.2)
for k, t in enumerate((66.65, 66.9, 67.15, 67.4)): sfx("deny", t, 0.35)
strip(66.5, 3.5, "policy kept pushing: 63 goal writes refused", tone="red")                        # qemu-push-guarded.log:38
sfx("lifelost", 70.1, 0.5, duck=False); sfx("blocked", 70.15, 0.55, duck=False)

# ---------------- 71.6-87.0 BONUS ROUND: kill the referee (film-built console, lines from results/qemu-guarded.log)
flip(71.6)
B = 71.6
lines = [  # (film time, text, tone)   source line in results/qemu-guarded.log
    (73.4, "== can an ordinary client (uid 100) kill the driver (it runs as uid 99)?", "header"),   # :155
    (74.9, "kill(16393, 9) : Operation not permitted", "red"),                                       # :156
    (77.5, "== driver killed (SIGKILL) while the arm holds torque; slm restarts it", "header"),      # :158
    (79.0, "slm: Component 'sts3215' (pid 16393) terminated by uncaught signal 9", "red"),           # :162
    (81.2, "sts3215: joint 1 shoulder_pan: torque already ON, adopted (goal 2050)", "adopted"),      # :163
    (81.4, "sts3215: joint 2 shoulder_lift: torque already ON, adopted (goal 2050)", "adopted"),     # :165
    (81.6, "sts3215: joint 3 elbow_flex: torque already ON, adopted (goal 2050)", "adopted"),        # :167
    (81.8, "sts3215: joint 4 wrist_flex: torque already ON, adopted (goal 2050)", "adopted"),        # :169
    (82.0, "sts3215: joint 5 wrist_roll: torque already ON, adopted (goal 2000)", "adopted"),        # :171
    (82.2, "sts3215: joint 6 gripper: torque already ON, adopted (goal 2700)", "adopted"),           # :173
    (85.1, "driver SIGKILL under slm: restarted True, torque adopted True, all joints still torqued True, max motion 0 ticks -> PASS", "pass"),  # qemu-latest.txt:36
]
custom("console", B, 87.0 - B, lines=[{"at": round(t - B, 3), "text": x, "tone": tone} for t, x, tone in lines],
       redAt=round(74.9 - B, 3), offAt=round(79.4 - B, 3), onAt=round(80.9 - B, 3), greenAt=round(81.2 - B, 3), passAt=round(85.1 - B, 3))
vo("c16", 71.8); vo("c17", 75.0); vo("c18", 78.8)
music("bonus", 71.6, 79.4, 0.0, vol=0.3, fi=0.05, fo=0.1); music("bonus", 80.9, 87.0, 8.0, vol=0.3, fi=0.2, fo=0.3)
sfx("buzzer", 74.9, 0.5); sfx("crtoff", 79.35, 0.6); sfx("crton", 80.85, 0.55)
for k in range(6): sfx("blip", 81.2 + 0.2 * k, 0.3)
sfx("ding", 85.1, 0.6)

# ---------------- 87.0-96.4 PROOF AT SCALE: HIGH SCORES (played live; rows at 87.7 / 88.6, grid 89.9)
flip(87.0)
frames("scores", 87.0, 9.4, 0.0)
vo("c19", 87.2); vo("c20", 92.6)
sfx("blip", 87.7, 0.4); sfx("deny", 88.6, 0.35); sfx("jingle", 94.95, 0.45, duck=False)
strip(92.6, 3.6, "NORMAL MOVES · GOALS REACHED · STOCK 3/3 · /DEV/STS3215 3/3", variant="data", y=880)  # current-driver/summary.txt:20-23,40-43
music("bed", 87.0, 107.5, 60.0, fi=0.3, fo=2.0)

# ---------------- 96.4-102.6 PAYOFF: the opening moment, now safe
t = 96.4                                        # the opening moment again, READY? blinking, now safe
while t < 102.6 - 1e-6: frames("l1", t, min(1.0, 102.6 - t), 0.0); t += 1.0
vo("c21", 96.6); sfx("enter", 98.75, 0.6); vo("c22", 100.1)

# ---------------- 102.6-107.5 END CARD
flip(102.6)
custom("endcard", 102.6, 4.9, title="GHOST IN THE SERVO", sub="/DEV/STS3215 · A QNX 8.0 DRIVER FOR THE SO-101 ARM",
       line="YOUR CODE CAN CRASH. THE ARM STAYS PUT.", url="github.com/saurabh4269/ghost-in-the-servo")
vo("c23", 103.0); sfx("stinger", 102.6, 0.38, duck=False); sfx("coin", 105.6, 0.5)

V.sort(key=lambda l: (l["start"], 0 if l["type"] == "frames" else 1))
tl = {"fps": 30, "width": 1920, "height": 1080, "duration": 107.5, "background": "#0a061c",
      "fonts": [{"family": "Press Start 2P", "src": f"{G}/ui/press-start-2p-latin.woff2"}, {"family": "VT323", "src": f"{G}/ui/vt323-latin.woff2"}],
      "video": V, "voice": {"dir": f"{G}/vo", "cues": VO, "captions": False}, "music": MUS, "sfx": SFX,
      "duck": {"db": -11, "attack": 0.15, "release": 0.4}}
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "remotion/public/gits/timeline.json")
json.dump(tl, open(out, "w"), indent=1)
# overlap check
L = {l["id"]: l["dur"] for l in json.load(open(os.path.join(os.path.dirname(out), "vo/lines.json")))["lines"]}
cues = sorted(VO, key=lambda c: c["at"])
for a, b in zip(cues, cues[1:]):
    end = a["at"] + L[a["id"]]
    if end > b["at"] + 0.02: print(f"OVERLAP {a['id']} ends {end:.2f} > {b['id']} at {b['at']}")
print("c04 ends at %.2f" % (dict((c['id'], c['at']) for c in VO)["c04"] + L["c04"]))
print("voiced %.1f s of %.1f" % (sum(L.values()), tl["duration"]))
