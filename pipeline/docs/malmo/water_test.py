"""Try the plan's water mask on Malmö shots: the colour rule alone, and with the growth by height.

usage: python docs/malmo/water_test.py <out jpg> <c,r> [<c,r> ...]     single shots, or
       python docs/malmo/water_test.py <out jpg> block <col> <row> <cols> <rows>   shots side by side (row = top row)
Per picture: the colour image, and the same with water found by colour tinted blue and water added by height tinted red.
"""
import os
import sys

import numpy as np
from PIL import Image

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from plan_block import water_cells  # noqa: E402
from mapgrid import GRIDS  # noqa: E402

SEA_TOP = GRIDS["malmo-grid-north"].get("seaGrow", 0)  # the highest the sea stands in this grid's shots
import plan_block  # noqa: E402

plan_block.TEAL_IS_SEA = True  # "tealSea" of malmo-grid-north in scripts/mapgrid.py

GRID = os.path.join(ROOT, "renderer", "output", "grid-malmo-north")


def load(c, r, cols=1, rows=1):
    colour = Image.new("RGB", (cols * 2048, rows * 2048))
    high = Image.new("L", (cols * 2048, rows * 2048))
    for j in range(rows):
        for i in range(cols):
            base = os.path.join(GRID, f"shot_{c + i}_{r - j}")
            if os.path.exists(base + ".json"):
                colour.paste(Image.open(base + "-color.png").convert("RGB"), (i * 2048, j * 2048))
                high.paste(Image.open(base + "-height.png").convert("L"), (i * 2048, j * 2048))
    return colour, high


def panel(colour, high, label, size):
    w, h = colour.size
    small = np.asarray(colour.resize((w // 8, h // 8), Image.Resampling.BOX))
    low = np.asarray(high.resize((w // 8, h // 8), Image.Resampling.BOX))
    old, level = water_cells(small, low)
    new, _ = water_cells(small, low, SEA_TOP)
    added = new & ~old
    lost = old & ~new
    print(f"{label}: level {level}, water by colour {old.mean():.1%}, with growth {new.mean():.1%}, added {added.mean():.1%}, lost {lost.mean():.1%}")
    tint = small.astype(np.float32)
    both = old & new
    tint[both] = tint[both] * 0.45 + np.array([0, 90, 255]) * 0.55
    tint[added] = tint[added] * 0.45 + np.array([255, 30, 30]) * 0.55
    tint[lost] = tint[lost] * 0.45 + np.array([255, 230, 0]) * 0.55  # water by the old rule only: yellow
    a = Image.fromarray(small).resize(size, Image.Resampling.LANCZOS)
    b = Image.fromarray(tint.astype(np.uint8)).resize(size, Image.Resampling.LANCZOS)
    return a, b


out = sys.argv[1]
if sys.argv[2] == "block":
    c, r, cols, rows = map(int, sys.argv[3:7])
    colour, high = load(c, r, cols, rows)
    scale = min(1900 / colour.width, 900 / colour.height)
    size = (int(colour.width * scale), int(colour.height * scale))
    a, b = panel(colour, high, f"block {c},{r} {cols}x{rows}", size)
    sheet = Image.new("RGB", (size[0], size[1] * 2 + 6), "white")
    sheet.paste(a, (0, 0)); sheet.paste(b, (0, size[1] + 6))
else:
    shots = [tuple(map(int, s.split(","))) for s in sys.argv[2:]]
    T = 380
    per_row = 5
    lines = (len(shots) + per_row - 1) // per_row
    sheet = Image.new("RGB", (per_row * (T + 4), lines * (2 * T + 10)), "white")
    for n, (c, r) in enumerate(shots):
        colour, high = load(c, r)
        a, b = panel(colour, high, f"{c},{r}", (T, T))
        x, y = (n % per_row) * (T + 4), (n // per_row) * (2 * T + 10)
        sheet.paste(a, (x, y)); sheet.paste(b, (x, y + T + 2))
sheet.save(out, quality=88)
print("wrote", out, sheet.size)
