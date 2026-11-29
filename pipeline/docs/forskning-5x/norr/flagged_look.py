"""The windows that measure_map.py flags for drawn detail where the colour image is smooth: what is left of it in the tiles?

usage: flagged_look.py <first|north> <measure json> <out jpg prefix> [how many to show]

Read-only. Per flagged window: the same measure on the live tiles over the window's footprint
(the water fill and the neighbouring windows have had their say there), and sheets with the
colour image, the window and the tiles at half size for those where most is left.
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path[:0] = [os.path.dirname(HERE)]
import measure_baseline as mb  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
which, source, prefix = sys.argv[1:4]
show = int(sys.argv[4]) if len(sys.argv) > 4 else 12
live = os.path.join(ROOT, "tiles", "stockholm-kommun_files" if which == "first" else "stockholm-norr_files", "18")
WIN = 1024


def tiles(x, y):
    pic = Image.new("RGB", (WIN, WIN))
    for ty in range(y // 256, (y + WIN - 1) // 256 + 1):
        for tx in range(x // 256, (x + WIN - 1) // 256 + 1):
            path = os.path.join(live, f"{tx}_{ty}.jpg")
            if os.path.exists(path):
                pic.paste(Image.open(path).convert("RGB"), (tx * 256 - x, ty * 256 - y))
    return pic


rows = []
canvases = {}
for row in json.load(open(source, encoding="utf-8"))["inventedList"]:
    if row["canvas"] is None:
        continue
    folder = os.path.dirname(os.path.dirname(row["path"]))
    if folder not in canvases:
        canvases = {folder: Image.open(os.path.join(folder, "color.png")).convert("RGB")}
    colour = canvases[folder].crop((row["x"], row["y"], row["x"] + WIN, row["y"] + WIN))
    now = tiles(*row["canvas"])
    cc = mb.cells(mb.grad(mb.luma(np.asarray(colour))))
    ct = mb.cells(mb.grad(mb.luma(np.asarray(now))))
    left = float(((cc < 2.0) & (ct > 6.0)).mean())
    rows.append((left, row, colour, Image.open(row["path"]).convert("RGB"), now))
    rows.sort(key=lambda r: -r[0])
    for old in rows[show:]:
        rows[rows.index(old)] = old[:2] + (None, None, None)
print(f"{len(rows)} flagged windows; share of cells with drawn detail on smooth colour, in the window and in the tiles now:")
for left, row, *_ in rows:
    print(f"  {row['block']} canvas {row['canvas'][0]},{row['canvas'][1]}: water {row['water']:.2f}, window {row['invented']:.3f}, tiles {left:.3f}, edge correlation {row['edgeCorr']:.2f}")
print(f"left in the tiles: over 2% in {sum(r[0] > 0.02 for r in rows)}, over 5% in {sum(r[0] > 0.05 for r in rows)}, over 10% in {sum(r[0] > 0.10 for r in rows)}")
S = 384
for s in range(0, show, 4):
    part = [r for r in rows[s : s + 4] if r[2] is not None]
    if not part:
        break
    page = Image.new("RGB", (3 * (S + 4) - 4, len(part) * (S + 18)), (255, 255, 255))
    for k, (left, row, colour, window, now) in enumerate(part):
        top = k * (S + 18)
        ImageDraw.Draw(page).text((2, top + 3), f"{row['block']}  canvas {row['canvas'][0]},{row['canvas'][1]}  water {row['water']:.2f}  window {row['invented']:.2f}  tiles {left:.2f}   | colour image, window, tiles now", fill=(0, 0, 0))
        for j, pic in enumerate((colour, window, now)):
            page.paste(pic.resize((S, S), Image.Resampling.LANCZOS), (j * (S + 4), top + 18))
    page.save(f"{prefix}-{s // 4 + 1}.jpg", quality=92)
