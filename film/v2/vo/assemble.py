#!/usr/bin/env python3
"""Build the final VO folder from the chosen takes (all eleven_v3, voice p0Gik0TBCfzjohLCb7Mr, stability 0.5):
  c01-c05 from take A seed 21 (vo/open.txt), c06-c23 from take B seed 21 (vo/body.txt), except c18 from take B
  seed 3 (the only take where [coughs] came out as a real cough).
Edits (no re-synthesis): c01-c04 tempo x1.12 (pitch kept, atempo) so the cold open fits 10 s; long pauses capped
(0.30 s; 0.55 s for c12-c14 and c22); leading/trailing silence trimmed to 0.05/0.12 s. Then el.py check re-runs
the transcription on the edited clips."""
import json, os, subprocess
OUT = "remotion/public/gits/vo"; os.makedirs(OUT, exist_ok=True)
src = {f"c{i:02d}": "vo/A-s21" for i in range(1, 6)}
src.update({f"c{i:02d}": "vo/B-s21" for i in range(6, 24)}); src["c18"] = "vo/B-s3"
tempo = {c: 1.12 for c in ("c01", "c02", "c03", "c04")}
cap = {c: 0.55 for c in ("c12", "c13", "c14", "c22")}
lines = []
for cid, d in src.items():
    meta = {l["id"]: l for l in json.load(open(f"{d}/lines.json"))["lines"]}[cid]
    k = cap.get(cid, 0.30)
    af = [f"silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05:stop_periods=-1:stop_duration={k}:stop_threshold=-45dB:stop_silence={k}:detection=rms:window=0.02",
          "areverse", "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.12:detection=rms:window=0.02", "areverse"]
    if cid in tempo: af.append(f"atempo={tempo[cid]}")
    o = f"{OUT}/{cid}.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{d}/{cid}.wav", "-af", ",".join(af), "-ar", "48000", "-ac", "1", o], check=True)
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", o]))
    lines.append({"id": cid, "text": meta["text"], "file": f"{cid}.wav", "dur": round(dur, 3), "take": d, "dur_take": meta["dur"], "tempo": tempo.get(cid, 1.0)})
    print(f"{cid} {meta['dur']:.2f} -> {dur:.2f}  ({d})")
json.dump({"voice_id": "p0Gik0TBCfzjohLCb7Mr", "voice_name": "Andrew - Fifties Announcer", "model": "eleven_v3",
           "settings": {"stability": 0.5, "similarity_boost": 0.8, "style": 0.0, "speed": 1.0}, "lines": lines},
          open(f"{OUT}/lines.json", "w"), indent=1)
print("total %.2f" % sum(l["dur"] for l in lines))
