"""Gothenburg: where the "pale land" cells of docs/malmo/pale_land.py lie in the water mask.

usage: python docs/goteborg/pale_overview.py
Writes docs/goteborg/pale-oversikt.jpg (the canvas at 1/64, pale cells red where within 150 m of land that is
not in the mask, yellow where further out) and docs/goteborg/pale-far.jpg (the 40 largest groups far from land).
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
os.environ["PALE_MAP"] = "goteborg"
sys.path.insert(0, os.path.join(ROOT, "docs", "malmo"))
import pale_land as pl  # noqa: E402
from blend_map import groups, spread  # noqa: E402

colour, height, water, glint = pl.load()
rgb = np.asarray(colour, dtype=np.float32)
high = np.asarray(height)
hard = pl.pale_cells(rgb, water, glint)
covered = high > 0
land = covered & ~water
near = spread(land, 151, True)
print("pale cells", int(hard.sum()), "near land (150 m)", int((hard & near).sum()), "far", int((hard & ~near).sum()), "glint zone cells", 0 if glint is None else int(glint.sum()))
np.save(os.path.join(ROOT, "docs", "goteborg", "pale-hard.npy"), hard)
h, w = hard.shape
small = np.asarray(colour.resize((w // 8, h // 8), Image.Resampling.BOX)).astype(np.float32) * 0.55
def down(mask):
    return mask[: h // 8 * 8, : w // 8 * 8].reshape(h // 8, 8, w // 8, 8).any(axis=(1, 3))
small[down(hard & near)] = (255, 40, 40)
small[down(hard & ~near)] = (255, 255, 0)
Image.fromarray(small.astype(np.uint8)).save(os.path.join(ROOT, "docs", "goteborg", "pale-oversikt.jpg"), quality=85)
far = []
for rows, cols in groups(spread(hard & ~near, 5, True)):
    if rows.size >= 60:
        far.append((rows, cols))
far.sort(key=lambda g: -g[0].size)
print(len(far), "far groups (grown by 4 m) of 60 cells and more")
tiles = []
for index, (rows, cols) in enumerate(far[:40]):
    cx, cy = int(cols.mean()), int(rows.mean())
    half = max(80, int(max(np.ptp(cols), np.ptp(rows)) * 0.8))
    box = (max(cx - half, 0), max(cy - half, 0), min(cx + half, w), min(cy + half, h))
    part = np.asarray(colour.crop(box)).astype(np.float32)
    over = part.copy()
    over[hard[box[1] : box[3], box[0] : box[2]]] = (255, 0, 0)
    tile = Image.fromarray(np.concatenate([part, over], axis=1).astype(np.uint8)).resize((480, 240), Image.Resampling.LANCZOS)
    ImageDraw.Draw(tile).text((4, 4), f"{index}: {int(hard[rows, cols].sum())} c at {cx},{cy}", fill=(255, 255, 0))
    tiles.append(tile)
if tiles:
    sheet = Image.new("RGB", (4 * 480, ((len(tiles) + 3) // 4) * 240))
    for index, tile in enumerate(tiles):
        sheet.paste(tile, ((index % 4) * 480, (index // 4) * 240))
    sheet.save(os.path.join(ROOT, "docs", "goteborg", "pale-far.jpg"), quality=86)
