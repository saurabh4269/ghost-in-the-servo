#!/bin/sh
# usage: ui/v2/tools/shot.sh "<query>" <out.png>   e.g.  shot.sh "fault=1&at=end" screenshots/01-hidden-turn.png
# Headless Chrome, 1920x1080, from the local file (no server needed).
V2="$(cd "$(dirname "$0")/.." && pwd)"
CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
"$CHROME" --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=1 --window-size=1920,1080 \
  --allow-file-access-from-files --virtual-time-budget=4000 --screenshot="$2" "file://$V2/${PAGE:-index.html}?$1" 2>/dev/null
