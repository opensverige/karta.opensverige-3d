"""Malmö: a piece of the 1/8 colour map with the blend's water mask laid over it in blue, for the eye.

usage: python docs/malmo/mask_crop.py <out.jpg> <cx> <cy> <half> [<cx> <cy> <half> ...]   (1/8 cells; 2 m each)
Each piece is shown twice side by side: the colour image, and the same with the mask in blue and its edge red.
"""
import os
import sys

import numpy as np
from PIL import Image

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
Image.MAX_IMAGE_PIXELS = None
colour = Image.open(os.path.join(ROOT, "docs", "malmo", "small-colour.png"))
height = np.asarray(Image.open(os.path.join(ROOT, "docs", "malmo", "small-height.png")))
name = "water-small.png"
water = np.asarray(Image.open(os.path.join(ROOT, "diffusion", "blocks", "malmo-norr", name)).convert("L")) > 127
args = [int(v) for v in sys.argv[2:]]
rows = []
for cx, cy, half in zip(args[0::3], args[1::3], args[2::3]):
    box = (max(cx - half, 0), max(cy - half, 0), min(cx + half, water.shape[1]), min(cy + half, water.shape[0]))
    part = np.asarray(colour.crop(box)).astype(np.float32)
    mask = water[box[1] : box[3], box[0] : box[2]]
    over = part.copy()
    over[mask] = over[mask] * 0.45 + np.array([40, 90, 255], dtype=np.float32) * 0.55
    high = height[box[1] : box[3], box[0] : box[2]]
    print(f"piece {cx},{cy}: mask share {mask.mean():.2f}; height of mask cells {np.percentile(high[mask], [5, 50, 95]) if mask.any() else None}; of the rest {np.percentile(high[~mask & (high > 0)], [5, 50, 95]) if (~mask & (high > 0)).any() else None}")
    pair = np.concatenate([part, over], axis=1).astype(np.uint8)
    rows.append(Image.fromarray(pair).resize((1400, 700), Image.Resampling.LANCZOS))
sheet = Image.new("RGB", (1400, 700 * len(rows)))
for index, row in enumerate(rows):
    sheet.paste(row, (0, 700 * index))
sheet.save(sys.argv[1], quality=88)
