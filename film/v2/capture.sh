#!/bin/bash
# Headless capture of every ui/v2 shot the film uses (virtual clock, 30 fps, JPEG q90).
set -e
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(cd "$HERE/../../ui/v2" && pwd); CAP=${CAPTURE_MJS:?set CAPTURE_MJS to the headless capture script (capture.mjs)}; S=$HERE/remotion/public/gits/shots
c() { node $CAP --root $ROOT --page index.html --format jpeg --quality 90 --quiet --query "$1" --duration "$2" --out "$S/$3"; echo "done $3"; }
c "level=1" 9 l1
c "level=2" 8 l2
c "level=3" 17 l3
c "level=4" 11 l4
c "view=scores" 11 scores
c "level=1&at=start" 0.1 l1_start
c "level=1&at=0.62" 0.1 l1_mid
c "level=1&at=end" 0.1 l1_end
