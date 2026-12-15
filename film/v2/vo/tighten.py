#!/usr/bin/env python3
"""Shorten long pauses inside each VO clip (an edit, not a re-take): any pause longer than the cap is cut down
to the cap. Caps: cold open 0.18 s, the freeze/twist and the closing line keep 0.55 s, everything else 0.30 s.
Reads SRC/lines.json + wavs, writes DST/ with updated durations. Usage: tighten.py SRC DST"""
import json, os, subprocess, sys, shutil
src, dst = sys.argv[1], sys.argv[2]
os.makedirs(dst, exist_ok=True)
cap = {**{c: 0.18 for c in ("c01", "c02", "c03", "c04")}, **{c: 0.55 for c in ("c12", "c13", "c14", "c22")}}
d = json.load(open(os.path.join(src, "lines.json")))
for l in d["lines"]:
    k = cap.get(l["id"], 0.30)
    i, o = os.path.join(src, l["file"]), os.path.join(dst, l["file"])
    af = f"silenceremove=start_periods=0:stop_periods=-1:stop_duration={k}:stop_threshold=-42dB:stop_silence={k}:detection=rms:window=0.03"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", i, "-af", af, "-ar", "48000", "-ac", "1", o], check=True)
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", o]))
    print(f"{l['id']} {l['dur']:.2f} -> {dur:.2f}")
    l["dur_original"] = l["dur"]; l["dur"] = round(dur, 3)
d["tightened"] = "pauses capped: cold open 0.18 s, c12-c14/c22 0.55 s, rest 0.30 s (vo/tighten.py)"
json.dump(d, open(os.path.join(dst, "lines.json"), "w"), indent=1)
print("total", round(sum(l["dur"] for l in d["lines"]), 2))
