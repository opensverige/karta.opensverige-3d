"""Malmö: a piece of blended tiles beside the same piece of the shots' colour image, at full size or smaller.

usage: python docs/malmo/tile_view.py <tiles _files folder> <out.jpg> <x0> <y0> <x1> <y1> [<shown width of each half>]
Canvas pixels of the top level. The left half is Google's colour image, the right half the blend.
"""
import os
import sys

from PIL import Image

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from mapgrid import Layout, SHOT  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
folder, out = sys.argv[1], sys.argv[2]
x0, y0, x1, y1 = [int(v) for v in sys.argv[3:7]]
shown = int(sys.argv[7]) if len(sys.argv) > 7 else None
layout = Layout(os.environ.get("SHOTS_FILE") or os.path.join(ROOT, "renderer", "boundary", "malmo", "malmo-shots-north.json"))
top = max(int(name) for name in os.listdir(folder) if name.isdigit())
TILE = 512
if not os.path.exists(os.path.join(folder, str(top), "0_0.jpg")) or Image.open(os.path.join(folder, str(top), "0_0.jpg")).width != 512:
    first = next(name for name in os.listdir(os.path.join(folder, str(top))))
    TILE = max(Image.open(os.path.join(folder, str(top), first)).size)
blend = Image.new("RGB", (x1 - x0, y1 - y0))
for ty in range(y0 // TILE, (y1 - 1) // TILE + 1):
    for tx in range(x0 // TILE, (x1 - 1) // TILE + 1):
        path = os.path.join(folder, str(top), f"{tx}_{ty}.jpg")
        if os.path.exists(path):
            blend.paste(Image.open(path), (tx * TILE - x0, ty * TILE - y0))
colour = Image.new("RGB", (x1 - x0, y1 - y0))
for sy in range(y0 // SHOT, (y1 - 1) // SHOT + 1):
    for sx in range(x0 // SHOT, (x1 - 1) // SHOT + 1):
        col, row = layout.cmin + sx, layout.rmax - sy
        path = os.path.join(layout.grid_dir, f"shot_{col}_{row}-color.png")
        if os.path.exists(path):
            colour.paste(Image.open(path).convert("RGB"), (sx * SHOT - x0, sy * SHOT - y0))
pair = Image.new("RGB", (2 * (x1 - x0) + 8, y1 - y0), (255, 255, 255))
pair.paste(colour, (0, 0))
pair.paste(blend, (x1 - x0 + 8, 0))
if shown:
    scale = shown / (x1 - x0)
    pair = pair.resize((int(pair.width * scale), int(pair.height * scale)), Image.Resampling.LANCZOS)
pair.save(out, quality=90)
print("tile size", TILE, "top level", top, "written", out, pair.size)
