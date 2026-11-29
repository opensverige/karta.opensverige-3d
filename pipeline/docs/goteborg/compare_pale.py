"""Gothenburg: the map before and after the pale-land mend, compared over the whole canvas at 16 m per px.

usage: python docs/goteborg/compare_pale.py
Level 12 of both tile sets (1/64 of the canvas). Prints how much changed by more than 12 of 255 and how much
of that lies within 100 m of a pale-land cell or inside a window put back at 15:08; writes
docs/goteborg/granskning-pale/andrat.jpg (the new map, dimmed, changes far from any such place in red).
"""
import json
import os
import sys

import numpy as np
from PIL import Image

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "docs", "goteborg"))
Image.MAX_IMAGE_PIXELS = None
LEVEL, SCALE = 12, 64


def level(folder):
    d = os.path.join(ROOT, "tiles", folder, str(LEVEL))
    names = os.listdir(d)
    cols = max(int(n.split("_")[0]) for n in names) + 1
    rows = max(int(n.split("_")[1].split(".")[0]) for n in names) + 1
    first = Image.open(os.path.join(d, "0_0.jpg"))
    tile = first.width
    out = Image.new("RGB", (cols * tile, rows * tile))
    for n in names:
        x, y = n.split(".")[0].split("_")
        out.paste(Image.open(os.path.join(d, n)), (int(x) * tile, int(y) * tile))
    return out


old, new = level("goteborg-norr_files"), level("goteborg-norr-ny_files")
w, h = min(old.width, new.width), min(old.height, new.height)
a = np.asarray(old.crop((0, 0, w, h)), dtype=np.int16)
b = np.asarray(new.crop((0, 0, w, h)), dtype=np.int16)
changed = np.abs(a - b).max(axis=2) > 12
hard = np.load(os.path.join(ROOT, "docs", "goteborg", "pale-hard.npy"))  # of the first look (looser test): a superset
import pale_apply as pa  # noqa: E402

near_cells = pa.bm.spread(hard, 101, True)  # 100 m
hh, ww = near_cells.shape
near = near_cells[: hh // 8 * 8, : ww // 8 * 8].reshape(hh // 8, 8, ww // 8, 8).any(axis=(1, 3))
zone = np.zeros((h, w), dtype=bool)
zone[: min(h, near.shape[0]), : min(w, near.shape[1])] = near[:h, :w]
for f in json.load(open(os.path.join(ROOT, "docs", "goteborg", "pale-water-windows.json"))):
    zone[f["cy"] // SCALE : (f["cy"] + 1024) // SCALE + 1, f["cx"] // SCALE : (f["cx"] + 1024) // SCALE + 1] = True
inside = b.sum(axis=2) > 0
total = int(inside.sum())
print(f"level {LEVEL}: {w} x {h} px; changed {changed.sum()} px = {changed.sum() / total * 100:.2f} % of the map; of that {((changed & zone).sum() / max(changed.sum(), 1)) * 100:.1f} % near pale land or in a window put back")
far = changed & ~zone
print(f"changed elsewhere: {far.sum()} px = {far.sum() * (SCALE * 0.25) ** 2 / 1e6:.2f} km2")
pic = (b * 0.5).astype(np.uint8)
pic[changed & zone] = (255, 220, 0)
pic[far] = (255, 0, 0)
Image.fromarray(pic).save(os.path.join(ROOT, "docs", "goteborg", "granskning-pale", "andrat.jpg"), quality=88)
ys, xs = np.nonzero(far)
if len(xs):
    # the places with most change elsewhere, in boxes of 32 px (512 m)
    boxes = {}
    for x, y in zip(xs // 32, ys // 32):
        boxes[(x, y)] = boxes.get((x, y), 0) + 1
    for (x, y), n in sorted(boxes.items(), key=lambda kv: -kv[1])[:12]:
        print(f"  {n} px around canvas {x * 32 * SCALE + 1024},{y * 32 * SCALE + 1024}")
