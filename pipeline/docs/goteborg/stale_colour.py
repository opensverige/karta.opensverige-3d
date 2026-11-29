"""Find planned windows whose colour image is not what the shots hold now (a region planned before a shot was mended).

usage: python docs/goteborg/stale_colour.py <out json> [region name pattern, default region-*]

For every region folder of diffusion/blocks/goteborg-norr that matches: the region's color.png against the
shots as they are now, put together the way scripts/plan_regions.py does it. A window counts as stale when
any 64 px cell of it differs by more than 6 grey levels on average. Read-only.
"""
import fnmatch
import glob
import json
import os
import sys

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from mapgrid import Layout  # noqa: E402
from plan_regions import paste_region  # noqa: E402

M = os.path.join(ROOT, "diffusion", "blocks", "goteborg-norr")
layout = Layout(os.path.join(ROOT, "renderer", "boundary", "goteborg", "goteborg-shots-north.json"))
pattern = sys.argv[2] if len(sys.argv) > 2 else "region-*"
found = []
for path in sorted(glob.glob(os.path.join(M, "region-*", "block.json"))):
    block = json.load(open(path, encoding="utf-8"))
    if not fnmatch.fnmatch(block["name"], pattern) or not block["windows"]:
        continue
    folder = os.path.dirname(path)
    x0, y0 = block["offset"]["x"], block["offset"]["y"]
    old = np.asarray(Image.open(os.path.join(folder, "color.png")).convert("L"), dtype=np.int16)
    new = np.asarray(paste_region(layout, (x0, y0, x0 + block["width"], y0 + block["height"]), "color", "RGB", layout.shots).convert("L"), dtype=np.int16)
    diff = np.abs(old - new)
    stale = []
    for e in block["windows"]:
        part = diff[e["y"] : e["y"] + 1024, e["x"] : e["x"] + 1024]
        cells = part.reshape(16, 64, 16, 64).mean(axis=(1, 3))
        if cells.max() > 6:
            stale.append({"x": e["x"], "y": e["y"], "cells": int((cells > 6).sum()), "mean": round(float(part.mean()), 2)})
    print(f"{block['name']}: {len(block['windows'])} windows, stale {len(stale)}, canvas differs on {float((diff > 6).mean()):.4f}", flush=True)
    if stale:
        found.append({"region": block["name"], "offset": [x0, y0], "windows": stale})
json.dump(found, open(sys.argv[1], "w"), indent=0)
print("regions with stale windows:", len(found), "windows:", sum(len(f["windows"]) for f in found))
