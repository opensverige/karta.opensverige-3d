"""A map blended again after a fix of shot edges, against the tiles before.

usage: verify_fix_blend.py <fix dir> <old _files dir> <new _files dir> <out jpg prefix>

Read-only.
A  which top-level tiles differ, and whether every one of them lies on a window that was drawn
   again or within 256 px of a filled run of a shot edge
B  the pyramid of the new tiles: full, and lower levels made again from the level above
C  per filled run, on its rows that lie on land: the largest step in grey across the border in
   the old and in the new tiles against the median step 12 to 20 px away
D  pictures, 192 x 256 px at twice the size: tiles before, tiles after, for the runs with the
   largest step before
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(ROOT, "scripts"), HERE]
from mapgrid import SHOT, Layout  # noqa: E402

import verify_live  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
fix_dir, old_files, new_files, prefix = sys.argv[1:5]
block = json.load(open(os.path.join(fix_dir, "block.json"), encoding="utf-8"))
layout = Layout(os.path.join(ROOT, block["shotsFile"]))
fixed_dir = os.path.join(ROOT, block["fixedGridDir"])
map_dir = os.path.join(ROOT, "diffusion", "blocks", block["map"])
water = np.asarray(Image.open(os.path.join(map_dir, "water-small.png"))) > 0
win = block["window"]
top = str(max(int(v) for v in os.listdir(new_files)))
old_top, new_top = os.path.join(old_files, top), os.path.join(new_files, top)

runs = []  # (col, row, side, border x, first y, last y, deepest)
for col, row in block["fixedShots"]:
    meta = json.load(open(os.path.join(fixed_dir, f"shot_{col}_{row}.json"), encoding="utf-8"))
    sx, sy = layout.shot_origin(col, row)
    for side, found in meta["edgeFilled"].items():
        for first, last in found["runs"]:
            runs.append((col, row, side, sx if side == "left" else sx + SHOT, sy + first, sy + last, found["deepest"]))
drawn = [(e["x"], e["y"]) for e in block["windows"] if e["now"] == "draw"]

# A
names = set(os.listdir(old_top)) | set(os.listdir(new_top))
differ, only_old, only_new, outside = [], 0, 0, []
for name in names:
    a, b = os.path.join(old_top, name), os.path.join(new_top, name)
    if not os.path.exists(a):
        only_new += 1
        continue
    if not os.path.exists(b):
        only_old += 1
        continue
    if os.path.getsize(a) != os.path.getsize(b) or open(a, "rb").read() != open(b, "rb").read():
        tx, ty = (int(v) for v in name[:-4].split("_"))
        x0, y0, x1, y1 = tx * 256, ty * 256, tx * 256 + 256, ty * 256 + 256
        on_window = any(x < x1 and x + win > x0 and y < y1 and y + win > y0 for x, y in drawn)
        near_run = any(bx - 264 < x1 and bx + 264 > x0 and fy - 256 < y1 and ly + 256 > y0 for _, _, _, bx, fy, ly, _ in runs)
        differ.append(name)
        if not (on_window or near_run):
            outside.append(name)
print(f"A top level {top}: {len(names)} tiles, {len(differ)} differ, {only_old} only in the old, {only_new} only in the new; of the differing ones {len(outside)} lie neither on a window drawn again nor near a filled run" + (": " + " ".join(sorted(outside)[:20]) if outside else ""))

# B
verify_live.MAPS["checked"] = (new_files, layout.width, layout.height)
verify_live.pyramid("checked")
verify_live.lower("checked", 150)


def tiles(folder, x, y, w, h):
    pic = Image.new("RGB", (w, h))
    for ty in range(y // 256, (y + h - 1) // 256 + 1):
        for tx in range(x // 256, (x + w - 1) // 256 + 1):
            path = os.path.join(folder, f"{tx}_{ty}.jpg")
            if os.path.exists(path):
                pic.paste(Image.open(path).convert("RGB"), (tx * 256 - x, ty * 256 - y))
    return pic


# C
print("C per filled run: rows on land; step at the border before and after (times the step beside)")
shown = []
for col, row, side, bx, fy, ly, deep in runs:
    if bx < 24 or bx > layout.width - 24:
        continue
    ys = np.arange(fy, ly + 1)
    land = ~water[np.minimum(ys // 8, water.shape[0] - 1), min(bx // 8, water.shape[1] - 1)]
    if land.sum() < 10:
        print(f"  {col},{row} {side} x {bx} y {fy}-{ly}: fewer than 10 rows on land")
        continue
    line = []
    for folder in (old_top, new_top):
        strip = np.asarray(tiles(folder, bx - 24, fy, 48, ly - fy + 1), dtype=np.float32).mean(axis=2)[land]
        steps = np.abs(np.diff(strip, axis=1)).mean(axis=0)
        beside = max(float(np.median(np.concatenate([steps[2:11], steps[36:45]]))), 0.1)
        line.append((float(steps[23 - deep - 1 : 23 + deep + 1].max()), beside))
    print(f"  {col},{row} {side} x {bx} y {fy}-{ly}: {int(land.sum())} rows; {line[0][0]:.1f} ({line[0][0] / line[0][1]:.2f}) -> {line[1][0]:.1f} ({line[1][0] / line[1][1]:.2f})")
    shown.append((line[0][0] / line[0][1], line[1][0] / line[1][1], col, row, side, bx, (fy + ly) // 2 - 128))

# D
shown.sort(reverse=True)
per = 5
for s in range(0, min(len(shown), 10), per):
    part = shown[s : s + per]
    page = Image.new("RGB", (len(part) * (2 * 384 + 12) - 12, 512 + 16), (255, 255, 255))
    for k, (before, after, col, row, side, bx, y) in enumerate(part):
        y = max(0, min(y, layout.height - 256))
        left = k * (2 * 384 + 12)
        page.paste(tiles(old_top, bx - 96, y, 192, 256).resize((384, 512), Image.Resampling.NEAREST), (left, 16))
        page.paste(tiles(new_top, bx - 96, y, 192, 256).resize((384, 512), Image.Resampling.NEAREST), (left + 388, 16))
        ImageDraw.Draw(page).text((left + 2, 2), f"{col},{row} {side}  x {bx} y {y}  step {before:.1f} -> {after:.1f} times: tiles before | after", fill=(0, 0, 0))
    page.save(f"{prefix}-{s // per + 1}.jpg", quality=93)
    print(f"wrote {prefix}-{s // per + 1}.jpg")
