#!/usr/bin/env python3
"""Transcribe every VO line inside the FINAL MIX (music + SFX on) and compare with the script.
Usage: mixcheck.py MIX.(wav|mp4) [OUT.md]"""
import sys, os, json, difflib, subprocess, importlib.util, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("el", os.path.join(HERE, "../../../../shared/video/voice/el.py"))
el = importlib.util.module_from_spec(spec); spec.loader.exec_module(el)
mix = sys.argv[1]; out = sys.argv[2] if len(sys.argv) > 2 else None
tl = json.load(open(os.path.join(HERE, "remotion/public/gits/timeline.json")))
L = {l["id"]: l for l in json.load(open(os.path.join(HERE, "remotion/public/gits/vo/lines.json")))["lines"]}
rows, bad = [], 0
tmp = tempfile.mkdtemp()
for c in tl["voice"]["cues"]:
    l = L[c["id"]]; seg = os.path.join(tmp, c["id"] + ".wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(max(0, c["at"] - 0.05)), "-t", str(l["dur"] + 0.1), "-i", mix, "-vn", "-ac", "1", "-ar", "16000", seg], check=True)
    heard = el.stt(seg).get("text", "")
    want, got = el.words_of(l["text"]), el.words_of(heard)
    r = difflib.SequenceMatcher(None, want, got).ratio()
    ok = r >= 0.8; bad += not ok
    rows.append(f"| {'ok' if ok else '**LOW**'} | {c['id']} | {c['at']:.2f} | {r:.2f} | {l['text']} | {heard.strip()} |")
    print(f"{'ok ' if ok else 'LOW'} {c['id']} {r:.2f} {heard.strip()}")
md = ["| | id | at (s) | match | script | heard in the final mix |", "|---|---|---|---|---|---|", *rows, "", f"{bad} below 0.8 of {len(rows)}."]
if out: open(out, "w").write("\n".join(md) + "\n")
print(f"{bad} low of {len(rows)}")
