"""A sheet of the spread sample of Gothenburg shots, placed as on the map, and what the lowest ground of each looks like.

usage: python docs/goteborg/probe_sheet.py     (reads renderer/boundary/goteborg/goteborg-probe.json)
Writes docs/goteborg/provtitt-3d.jpg and prints, per shot, the most common height and the mean colour there.
"""
import json
import os

import numpy as np
from PIL import Image, ImageDraw

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
GRID = os.path.join(ROOT, "renderer", "output", "grid-goteborg-north")
shots = [tuple(s) for s in json.load(open(os.path.join(ROOT, "renderer", "boundary", "goteborg", "goteborg-probe.json")))["shots"]]
cols = sorted({c for c, _ in shots})
rows = sorted({r for _, r in shots}, reverse=True)
T = 176
sheet = Image.new("RGB", (len(cols) * T, len(rows) * T), (40, 40, 40))
draw = ImageDraw.Draw(sheet)
for c, r in shots:
    base = os.path.join(GRID, f"shot_{c}_{r}")
    if not os.path.exists(base + "-color.png"):
        continue
    colour = Image.open(base + "-color.png").convert("RGB")
    high = np.asarray(Image.open(base + "-height.png").convert("L"))
    sheet.paste(colour.resize((T - 4, T - 4), Image.Resampling.LANCZOS), (cols.index(c) * T + 2, rows.index(r) * T + 2))
    draw.text((cols.index(c) * T + 6, rows.index(r) * T + 4), f"{c},{r}", fill=(255, 255, 0))
    rgb = np.asarray(colour)
    counts = np.bincount(high.ravel(), minlength=256)
    level = int(counts[1:].argmax()) + 1
    at = high == level
    mean = rgb[at].mean(axis=0)
    meta = json.load(open(base + ".json", encoding="utf-8"))
    print(f"{c:4d},{r:4d}  most common height {level:3d} m on {at.mean():5.1%}  colour there {mean[0]:5.1f} {mean[1]:5.1f} {mean[2]:5.1f}  lowest {int(high[high > 0].min()) if (high > 0).any() else 0:3d}  no ground {float((high == 0).mean()):5.1%}  loaded {meta.get('loaded')}")
sheet.save(os.path.join(ROOT, "docs", "goteborg", "provtitt-3d.jpg"), quality=88)
print("sheet", sheet.size)
