"""Malmö: pale ground standing inside the blend's water mask (gravel yards, quays, sand), group by group.

usage: python docs/malmo/mask_pale.py [mask file name]   (prints the groups; writes docs/malmo/mask-pale.jpg)
A cell is "pale" when it is light and not blue: grey over 120 and blue no more than 8 over red. Groups of 60
cells (240 m2) and more are listed, and the largest 48 are put on a sheet with the mask in blue.
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "diffusion"))
from blend_map import groups, spread  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
colour = Image.open(os.path.join(ROOT, "docs", "malmo", "small-colour.png"))
rgb = np.asarray(colour, dtype=np.float32)
high = np.asarray(Image.open(os.path.join(ROOT, "docs", "malmo", "small-height.png")), dtype=np.float32)
name = sys.argv[1] if len(sys.argv) > 1 else "water-small.png"
water = np.asarray(Image.open(os.path.join(ROOT, "diffusion", "blocks", "malmo-norr", name)).convert("L")) > 127
red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
grey = (red + green + blue) / 3
pale = water & (grey > 120) & (blue <= red + 8)
# close pinholes so a yard is one group
pale = spread(spread(pale, 3, True), 3, False) & water
found = []
for rows, cols in groups(pale):
    if rows.size < 60:
        continue
    found.append((rows, cols))
found.sort(key=lambda g: -g[0].size)
print(len(found), "pale groups of 60 cells and more;", sum(g[0].size for g in found), "cells in all (", round(sum(g[0].size for g in found) * 4 / 10000, 1), "ha )")
tiles = []
for index, (rows, cols) in enumerate(found[:48]):
    cx, cy = int(cols.mean()), int(rows.mean())
    half = max(70, int(max(np.ptp(cols), np.ptp(rows)) * 0.8))
    box = (max(cx - half, 0), max(cy - half, 0), min(cx + half, water.shape[1]), min(cy + half, water.shape[0]))
    part = np.asarray(colour.crop(box)).astype(np.float32)
    mask = water[box[1] : box[3], box[0] : box[2]]
    over = part.copy()
    over[mask] = over[mask] * 0.5 + np.array([40, 90, 255], dtype=np.float32) * 0.5
    pair = np.concatenate([part, over], axis=1).astype(np.uint8)
    tile = Image.fromarray(pair).resize((520, 260), Image.Resampling.LANCZOS)
    h = high[rows, cols]
    text = f"{index}: {rows.size} c at {cx},{cy}  h {np.percentile(h, 5):.0f}-{np.percentile(h, 95):.0f} m  rgb {red[rows, cols].mean():.0f},{green[rows, cols].mean():.0f},{blue[rows, cols].mean():.0f}"
    print(text)
    ImageDraw.Draw(tile).text((4, 4), text, fill=(255, 255, 0))
    tiles.append(tile)
if tiles:
    per_row = 4
    sheet = Image.new("RGB", (per_row * 520, ((len(tiles) + per_row - 1) // per_row) * 260))
    for index, tile in enumerate(tiles):
        sheet.paste(tile, ((index % per_row) * 520, (index // per_row) * 260))
    sheet.save(os.path.join(ROOT, "docs", "malmo", "mask-pale.jpg"), quality=86)
