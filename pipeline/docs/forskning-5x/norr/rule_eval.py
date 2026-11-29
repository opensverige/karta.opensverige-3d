"""The 13 E4 footprints in the first map, blended four ways by rule_blend.py: the numbers of E4 for each way.

usage: rule_eval.py <scratch dir with e4/> <dir with the pictures of rule_blend.py --first>

Names in the blend dir are e<x>_<y> with x, y of the window in the canvas as it was before Nacka.
The measure is docs/forskning-5x/e4/e4_eval.py. "Busy on water" and "land drawn on water" are counted
against a water mask of the same kind as today's test, so they favour it; the land edge correlation
does not depend on the mask.
"""
import json
import os
import sys

import numpy as np
from PIL import Image

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path[:0] = [os.path.join(ROOT, "docs", "forskning-5x"), os.path.join(ROOT, "docs", "forskning-5x", "e4")]
from e4_eval import stats  # noqa: E402

sp, blend = sys.argv[1], sys.argv[2]
rows = {}
for w in json.load(open(os.path.join(sp, "e4", "windows.json"))):
    x, y = w["x"], w["y"]
    folder = os.path.join(sp, "e4", f"{x}_{y}")
    colour = np.asarray(Image.open(os.path.join(folder, "colour.png")).convert("RGB"))
    water = np.asarray(Image.open(os.path.join(folder, "alpha.png")).convert("L")) > 127
    for way in ("old", "today", "rule", "vote", "vote2", "vote3"):
        path = os.path.join(blend, f"e{x}_{y}-{way}.png")
        if os.path.exists(path):
            rows.setdefault((w["kind"], way), []).append(stats(np.asarray(Image.open(path).convert("RGB")), colour, water))
for (kind, way), r in sorted(rows.items()):
    print(f"{kind:8s} {way:6s} n {len(r):2d}  busy on water {np.mean([t[0] for t in r]):.3f}  land drawn on water {np.mean([t[1] for t in r]):.3f}  land edge correlation {np.nanmean([t[2] for t in r]):.3f}")
