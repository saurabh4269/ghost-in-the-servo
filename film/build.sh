#!/bin/sh
# Cut B film assets from the committed run (results/). Everything on screen comes from the simulator's ground-truth
# traces and the run summaries; nothing is typed by hand. Light work (about a minute of CPU): runs locally.
#   film/build.sh            -> out/film/{clips,stills}/..., out/film/cutb-rough.mp4 (silent rough assembly)
set -e
cd "$(dirname "$0")/.."
PY=.venv/bin/python
OUT=out/film
rm -rf "$OUT"; mkdir -p "$OUT/clips" "$OUT/stills"
SUM="--summary results/qemu-latest.txt"
# #5324 and #3585 happen in about 1.5 s: half speed (disclosed in film/AUDIT.md). #5372 plays in real time.
$PY demo/cutb_plot.py --mp4 --speed 0.5 $SUM --scenario hidden_turn goal_torque_off --out "$OUT/clips"
$PY demo/cutb_plot.py --mp4 $SUM --scenario stall --out "$OUT/clips"
$PY demo/cutb_plot.py --mp4 $SUM --scenario stall_push --out "$OUT/clips" \
    --left results/trace-push-unguarded.jsonl.gz --right results/trace-push-guarded.jsonl.gz
$PY demo/overlay.py --out "$OUT/stills" --cutb /nonexistent >/dev/null
# rough assembly (silent): opening hold on the first frame, the four clips, the late-reveal scoreboard
ffmpeg -v error -y -i "$OUT/clips/hidden_turn.mp4" -frames:v 1 "$OUT/stills/open.png"
ffmpeg -v error -y -loop 1 -t 4 -i "$OUT/stills/open.png" -r 25 -c:v libx264 -pix_fmt yuv420p "$OUT/clips/0-open.mp4"
ffmpeg -v error -y -loop 1 -t 5 -i "$OUT/stills/scoreboard.png" -r 25 -c:v libx264 -pix_fmt yuv420p "$OUT/clips/9-scoreboard.mp4"
: > "$OUT/list.txt"
for c in 0-open hidden_turn goal_torque_off stall stall_push 9-scoreboard; do
    echo "file 'clips/$c.mp4'" >> "$OUT/list.txt"
done
ffmpeg -v error -y -f concat -safe 0 -i "$OUT/list.txt" -c:v libx264 -pix_fmt yuv420p -r 25 "$OUT/cutb-rough.mp4"
ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT/cutb-rough.mp4" | sed 's/^/rough cut seconds: /'
