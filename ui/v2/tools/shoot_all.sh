#!/bin/sh
# Re-shoot every key state as 1920x1080 PNGs.  usage: ui/v2/tools/shoot_all.sh
#   arcade (index.html) -> screenshots/
cd "$(dirname "$0")/.." || exit 1
S=tools/shot.sh
$S "level=1&at=start"   screenshots/01a-level1-ready.png
$S "level=1&at=0.62"    screenshots/01b-level1-running.png
$S "level=1&at=end"     screenshots/01c-level1-verdict.png
$S "level=2&at=0.5"     screenshots/02a-level2-running.png
$S "level=2&at=end"     screenshots/02b-level2-verdict.png
$S "level=3&at=4"       screenshots/03a-level3-running.png
$S "level=3&at=end"     screenshots/03b-level3-verdict.png
$S "level=4&at=end"     screenshots/04-level4-verdict.png
$S "view=scores&at=end" screenshots/05-high-scores.png
ls -1 screenshots
