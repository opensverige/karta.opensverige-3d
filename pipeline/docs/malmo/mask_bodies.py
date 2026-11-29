"""Malmö: every body of the blend's water mask, with its size, height and colour.

usage: python docs/malmo/mask_bodies.py      (prints the bodies, largest first; writes docs/malmo/mask-bodies.json)
A gravel yard in the north harbour (pale grey, at 32 to 36 m, the sea's own heights) stands in the mask as
water. This lists what else does: the largest body is the sea, every other one is looked at.
"""
import json
import os
import sys

import numpy as np
from PIL import Image

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "diffusion"))
from blend_map import groups  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
rgb = np.asarray(Image.open(os.path.join(ROOT, "docs", "malmo", "small-colour.png")), dtype=np.float32)
high = np.asarray(Image.open(os.path.join(ROOT, "docs", "malmo", "small-height.png")), dtype=np.float32)
water = np.asarray(Image.open(os.path.join(ROOT, "diffusion", "blocks", "malmo-norr", sys.argv[1] if len(sys.argv) > 1 else "water-small.png")).convert("L")) > 127
red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
grey = (red + green + blue) / 3
dark_blue = (blue > red + 6) & (blue > green - 4) & (grey < 95)
bluish = (blue > red + 8) | (green > red + 15)
out = []
for rows, cols in groups(water):
    out.append({
        "cells": int(rows.size), "box": [int(cols.min()), int(rows.min()), int(cols.max()) + 1, int(rows.max()) + 1],
        "rgb": [round(float(c[rows, cols].mean())) for c in (red, green, blue)],
        "darkBlue": round(float(dark_blue[rows, cols].mean()), 2), "bluish": round(float(bluish[rows, cols].mean()), 2),
        "pale": round(float((grey[rows, cols] > 120).mean()), 2),
        "height": [float(v) for v in np.percentile(high[rows, cols], [5, 50, 95])],
    })
out.sort(key=lambda entry: -entry["cells"])
json.dump(out, open(os.path.join(ROOT, "docs", "malmo", "mask-bodies.json"), "w"), indent=0)
print(len(out), "bodies")
for entry in out[:45]:
    print(entry)
