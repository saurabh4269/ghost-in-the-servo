#!/bin/bash
# Audio master on the rendered film (video stream copied): peak limiter, then two-pass loudnorm to -14 LUFS / -1.5 dBTP.
set -e; IN="$1"; OUT="$2"
PRE="alimiter=level_in=1.6:limit=0.56:attack=5:release=60:level=false"
m=$(ffmpeg -hide_banner -nostats -i "$IN" -vn -af "$PRE,loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json" -f null - 2>&1 | sed -n '/^{/,/^}/p')
j() { echo "$m" | sed -nE "s/.*\"$1\" : \"([^\"]*)\".*/\1/p"; }
ffmpeg -v error -y -i "$IN" -c:v copy -af "$PRE,loudnorm=I=-14:TP=-1.5:LRA=11:linear=true:measured_I=$(j input_i):measured_TP=$(j input_tp):measured_LRA=$(j input_lra):measured_thresh=$(j input_thresh):offset=$(j target_offset),aresample=48000" \
  -c:a aac -b:a 192k -movflags +faststart "$OUT"
ffmpeg -nostats -i "$OUT" -af ebur128=peak=true -f null - 2>&1 | grep -E "^\s+(I|LRA|Peak):"
