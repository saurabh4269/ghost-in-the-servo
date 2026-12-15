#!/usr/bin/env python3
"""Pack the vendored Lucide SVGs (assets/icons/*.svg, lucide-static 0.460.0, ISC) into assets/icons.js so the page
works from file:// without fetches."""
import json, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "..", "assets", "icons")
out = {}
for f in sorted(os.listdir(D)):
    if f.endswith(".svg"):
        s = open(os.path.join(D, f)).read()
        out[f[:-4]] = re.sub(r"\s+", " ", re.search(r"<svg.*?>(.*)</svg>", s, re.S).group(1)).strip()
open(os.path.join(HERE, "..", "assets", "icons.js"), "w").write(
    "// Lucide icons (ISC), packed by tools/build_icons.py\nwindow.ICONS = " + json.dumps(out) + ";\n")
print(len(out), "icons")
