"""What Gothenburg's water looks like in the shots: colour of the ground at the sea's level, against the old rule.

usage: python docs/goteborg/water_stats.py [shots json]   (default: the spread sample)
Per shot with at least 5 % of its ground within 1 m of a level between 32 and 40 m: the level, the share of
those cells that the "dark blue" rule of plan_block.py passes, and the spread of their colour (at 1/8 size).
"""
import json
import os
import sys

import numpy as np
from PIL import Image

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
GRID = os.path.join(ROOT, "renderer", "output", "grid-goteborg-north")
path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "renderer", "boundary", "goteborg", "goteborg-probe.json")
shots = [tuple(s) for s in json.load(open(path))["shots"]]
for c, r in sorted(shots):
    base = os.path.join(GRID, f"shot_{c}_{r}")
    if not os.path.exists(base + "-color.png"):
        continue
    rgb = np.asarray(Image.open(base + "-color.png").convert("RGB").resize((256, 256), Image.Resampling.BOX), dtype=np.float32)
    low = np.asarray(Image.open(base + "-height.png").convert("L").resize((256, 256), Image.Resampling.BOX), dtype=np.float32)
    counts = np.bincount(low.round().astype(int).ravel(), minlength=256)
    level = int(counts[32:41].argmax()) + 32
    at = np.abs(low - level) <= 1.0
    if at.mean() < 0.05:
        continue
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mean = (red + green + blue) / 3
    old = (blue > red + 6) & (blue > green - 4) & (mean < 95)
    gy, gx = np.gradient(mean)
    rough = np.hypot(gx, gy)
    q = lambda v: " ".join(f"{np.percentile(v[at], p):6.1f}" for p in (5, 50, 95))
    print(f"{c:4d},{r:4d} level {level} share {at.mean():5.1%} old rule passes {old[at].mean():5.1%} | b-r {q(blue - red)} | b-g {q(blue - green)} | mean {q(mean)} | rough {q(rough)} || land +3..8 m: share {((low > level + 3) & (low < level + 8)).mean():5.1%} old {old[(low > level + 3) & (low < level + 8)].mean() if ((low > level + 3) & (low < level + 8)).any() else 0:5.1%}")
