#!/usr/bin/env python3
"""ghost-in-the-servo.srt from the VO cues (tags removed; long lines split at sentence ends, timed by length)."""
import json, re, os
H = os.path.dirname(os.path.abspath(__file__))
tl = json.load(open(f"{H}/remotion/public/gits/timeline.json"))
L = {l["id"]: l for l in json.load(open(f"{H}/remotion/public/gits/vo/lines.json"))["lines"]}
def ts(t): h, r = divmod(t, 3600); m, s = divmod(r, 60); return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s % 1) * 1000)) % 1000:03d}".replace(f"{int(s):02d},", f"{int(s):02d},", 1)
out, n = [], 0
for c in sorted(tl["voice"]["cues"], key=lambda c: c["at"]):
    l = L[c["id"]]; text = re.sub(r"\s+", " ", re.sub(r"\[[^\]]*\]", " ", l["text"])).strip().replace("Q-N-X", "QNX")
    parts = re.findall(r"[^.!?…]+[.!?…]*", text)
    chunks, cur = [], ""
    for p in parts:
        p = p.strip()
        if cur and len(cur) + len(p) + 1 > 60: chunks.append(cur); cur = p
        else: cur = (cur + " " + p).strip()
    if cur: chunks.append(cur)
    t, total = c["at"] + 0.05, sum(len(x) for x in chunks)
    span = l["dur"] - 0.1
    for ch in chunks:
        d = span * len(ch) / total; n += 1
        out.append(f"{n}\n{ts(t)} --> {ts(t + d)}\n{ch}\n"); t += d
open(f"{H}/ghost-in-the-servo.srt", "w").write("\n".join(out))
print(n, "cues")
