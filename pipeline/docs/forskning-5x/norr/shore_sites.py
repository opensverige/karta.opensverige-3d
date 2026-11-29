"""Print random shore squares of a map as arguments for rule_blend.py.

usage: shore_sites.py <first|north> <count> <seed>
A square of 1024 px on the window grid's 256 px raster whose 1/8 water mask reads 15% to 85% water.
"""
import os
import sys

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
which, count, seed = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
name = "stockholm" if which == "first" else "stockholm-norr"
water = np.asarray(Image.open(os.path.join(ROOT, "diffusion", "blocks", name, "water-small.png"))) > 0
skipped = np.asarray(Image.open(os.path.join(ROOT, "diffusion", "blocks", name, "skipped-small.png"))) > 0
rng = np.random.default_rng(seed)
found = []
while len(found) < count:
    x = int(rng.integers(0, (water.shape[1] * 8 - 1024) // 256)) * 256
    y = int(rng.integers(0, (water.shape[0] * 8 - 1024) // 256)) * 256
    part = water[y // 8 : y // 8 + 128, x // 8 : x // 8 + 128]
    if 0.15 < part.mean() < 0.85 and not skipped[y // 8 : y // 8 + 128, x // 8 : x // 8 + 128].any():
        found.append(f"r{x}_{y}:{x + 512},{y + 512}")
print(" ".join(found))
