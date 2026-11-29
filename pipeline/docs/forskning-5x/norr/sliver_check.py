"""Do the shot sides without ground (edge_slivers.py) show in the north map's tiles?

usage: sliver_check.py <slivers json> <out jpg>

Read-only. Per shot side: the rows of the gap, how many of them lie on mask water, and in the live
tiles the mean step in grey across the border on those rows against the steps 12 to 20 px away.
The picture shows, for the sides with the largest step ratio on land, 192 x 256 px at the border
at twice the size: the render and the tiles.
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from mapgrid import Layout  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
SHOT = 2048
layout = Layout(os.path.join(ROOT, "renderer", "boundary", "stockholm-shots-north.json"))
live = os.path.join(ROOT, "tiles", "stockholm-norr_files", "18")
water = np.asarray(Image.open(os.path.join(ROOT, "diffusion", "blocks", "stockholm-norr", "water-small.png"))) > 0


def tiles(x, y, w, h):
    pic = Image.new("RGB", (w, h))
    for ty in range(y // 256, (y + h - 1) // 256 + 1):
        for tx in range(x // 256, (x + w - 1) // 256 + 1):
            path = os.path.join(live, f"{tx}_{ty}.jpg")
            if os.path.exists(path):
                pic.paste(Image.open(path).convert("RGB"), (tx * 256 - x, ty * 256 - y))
    return pic


rows = []
for name, found in json.load(open(sys.argv[1], encoding="utf-8")).items():
    col, row = (int(v) for v in name[len("shot_") : -len("-height.png")].split("_"))
    high = np.asarray(Image.open(os.path.join(layout.grid_dir, name)).convert("L"))
    for side, (count, deep) in found.items():
        edge = high[:, 0] if side == "left" else high[:, -1]
        inner = high[:, 8] if side == "left" else high[:, -9]
        gap = np.flatnonzero((edge == 0) & (inner > 0))
        x = (col - layout.cmin) * SHOT + (0 if side == "left" else SHOT)  # the canvas x of the border
        y0 = (layout.rmax - row) * SHOT
        if x <= 24 or x >= layout.width - 24:
            rows.append((name, side, count, deep, x, y0, None, None, None, None))
            continue
        on_water = float(water[np.minimum((y0 + gap) // 8, water.shape[0] - 1), min(x // 8, water.shape[1] - 1)].mean())
        strip = np.asarray(tiles(x - 24, y0, 48, SHOT), dtype=np.float32).mean(axis=2)[gap]
        land = ~water[np.minimum((y0 + gap) // 8, water.shape[0] - 1), min(x // 8, water.shape[1] - 1)]
        if land.sum() < 10:
            rows.append((name, side, count, deep, x, y0, on_water, None, None, gap))
            continue
        steps = np.abs(np.diff(strip[land], axis=1)).mean(axis=0)  # 47 steps, the border between index 22 and 24
        across = float(steps[23 - deep - 1 : 23 + deep + 1].max()) if side == "left" else float(steps[23 - deep - 1 : 23 + deep + 1].max())
        beside = max(float(np.median(np.concatenate([steps[2:11], steps[36:45]]))), 0.1)
        rows.append((name, side, count, deep, x, y0, on_water, across, beside, gap[land]))
print("shot, side: px along the side, depth; canvas x of the border; share of the gap on mask water; in the tiles on the land rows: largest step at the border, median step 12-20 px away")
shown = []
for name, side, count, deep, x, y0, on_water, across, beside, gap in sorted(rows, key=lambda r: -(r[7] / r[8] if r[7] else 0)):
    if on_water is None:
        print(f"  {name} {side}: {count} px, {deep} deep; x {x}: at the canvas edge")
    elif across is None:
        print(f"  {name} {side}: {count} px, {deep} deep; x {x}; {on_water:.2f} on water; fewer than 10 rows on land")
    else:
        print(f"  {name} {side}: {count} px, {deep} deep; x {x}, y {y0 + int(gap[0])}-{y0 + int(gap[-1])}; {on_water:.2f} on water; step {across:.1f} against {beside:.1f} ({across / beside:.2f} times)")
        shown.append((name, side, x, y0 + int(gap[len(gap) // 2]) - 128, across / beside))
start = int(sys.argv[3]) if len(sys.argv) > 3 else 0  # the picture takes five sides from this rank on
shown = shown[start : start + 5]
page = Image.new("RGB", (len(shown) * (2 * 384 + 12) - 12, 512 + 16), (255, 255, 255))
state_grid = layout.grid_dir
for k, (name, side, x, y, ratio) in enumerate(shown):
    y = max(0, min(y, layout.height - 256))
    render = Image.new("RGB", (192, 256))
    for sx in range((x - 96) // SHOT, (x + 95) // SHOT + 1):
        for sy in range(y // SHOT, (y + 255) // SHOT + 1):
            path = os.path.join(state_grid, f"shot_{layout.cmin + sx}_{layout.rmax - sy}-color.png")
            if os.path.exists(path):
                render.paste(Image.open(path).convert("RGB"), (sx * SHOT - (x - 96), sy * SHOT - y))
    left = k * (2 * 384 + 12)
    page.paste(render.resize((384, 512), Image.Resampling.NEAREST), (left, 16))
    page.paste(tiles(x - 96, y, 192, 256).resize((384, 512), Image.Resampling.NEAREST), (left + 388, 16))
    ImageDraw.Draw(page).text((left + 2, 2), f"{name[:-11]} {side}  x {x}  y {y}  step {ratio:.2f} times: render | tiles", fill=(0, 0, 0))
page.save(sys.argv[2], quality=93)
