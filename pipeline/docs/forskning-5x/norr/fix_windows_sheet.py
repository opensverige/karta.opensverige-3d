"""The windows of a fix before and after, at the filled shot edges.

usage: fix_windows_sheet.py <fix dir> <out jpg prefix>

Read-only. Per filled run of rows (from the fixed shots' "edgeFilled"): 192 x 256 px around the
middle of the run, at twice the size: the render before, the render after the fill, the window
as it is in the map, the window drawn again. Prints the largest step in grey across the border
column in the old and in the new window, on the rows of the run, against the median step 12 to
20 px away.
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from mapgrid import SHOT, Layout  # noqa: E402

fix_dir, prefix = sys.argv[1], sys.argv[2]
block = json.load(open(os.path.join(fix_dir, "block.json"), encoding="utf-8"))
layout = Layout(os.path.join(ROOT, block["shotsFile"]))
fixed_dir = os.path.join(ROOT, block["fixedGridDir"])
win = block["window"]
drawn = [e for e in block["windows"] if e["now"] == "draw"]


def render(folder_first, x, y, w, h):
    pic = Image.new("RGB", (w, h))
    for sx in range(x // SHOT, (x + w - 1) // SHOT + 1):
        for sy in range(y // SHOT, (y + h - 1) // SHOT + 1):
            name = f"shot_{layout.cmin + sx}_{layout.rmax - sy}-color.png"
            for folder in (folder_first, layout.grid_dir):
                if folder and os.path.exists(os.path.join(folder, name)):
                    pic.paste(Image.open(os.path.join(folder, name)).convert("RGB"), (sx * SHOT - x, sy * SHOT - y))
                    break
    return pic


rows = []
for col, row in block["fixedShots"]:
    meta = json.load(open(os.path.join(fixed_dir, f"shot_{col}_{row}.json"), encoding="utf-8"))
    sx, sy = layout.shot_origin(col, row)
    for side, found in meta["edgeFilled"].items():
        border = sx if side == "left" else sx + SHOT
        first, last = max(found["runs"], key=lambda run: run[1] - run[0])
        for entry in drawn:
            x, y = entry["x"], entry["y"]
            lo, hi = max(sy + first, y), min(sy + last + 1, y + win)
            if not (x + 24 <= border <= x + win - 24 and hi - lo >= 20):
                continue
            new_path = os.path.join(fix_dir, "windows", f"w_{x}_{y}.png")
            if not os.path.exists(new_path):
                continue
            old = np.asarray(Image.open(os.path.join(ROOT, entry["file"])).convert("RGB"), dtype=np.float32)
            new = np.asarray(Image.open(new_path).convert("RGB"), dtype=np.float32)
            line = []
            for pic in (old, new):
                strip = pic[lo - y : hi - y, border - x - 24 : border - x + 24].mean(axis=2)
                steps = np.abs(np.diff(strip, axis=1)).mean(axis=0)
                d = found["deepest"]
                line.append((float(steps[23 - d - 1 : 23 + d + 1].max()), max(float(np.median(np.concatenate([steps[2:11], steps[36:45]]))), 0.1)))
            changed = float((np.abs(old - new).max(axis=2) > 30).mean())
            print(f"shot {col},{row} {side}, window {x},{y}, rows {lo}-{hi - 1}: step at the border {line[0][0]:.1f} before ({line[0][0] / line[0][1]:.1f} times that beside), {line[1][0]:.1f} after ({line[1][0] / line[1][1]:.1f} times); {changed * 100:.1f}% of the window differs by more than 30 levels")
            cy = (lo + hi) // 2
            cy0 = max(y, min(cy - 128, y + win - 256))
            cx0 = max(x, min(border - 96, x + win - 192))
            crop = (cx0 - x, cy0 - y, cx0 - x + 192, cy0 - y + 256)
            rows.append((f"{col},{row} {side}  window {x},{y}  x {cx0} y {cy0}", line[0][0] / line[0][1], [
                render(None, cx0, cy0, 192, 256), render(fixed_dir, cx0, cy0, 192, 256),
                Image.fromarray(old.astype(np.uint8)).crop(crop), Image.fromarray(new.astype(np.uint8)).crop(crop)]))
rows.sort(key=lambda r: -r[1])
per = 3
for s in range(0, len(rows), per):
    part = rows[s : s + per]
    page = Image.new("RGB", (4 * 388 - 4, len(part) * (512 + 20)), (255, 255, 255))
    for r, (label, ratio, pics) in enumerate(part):
        top = r * 532
        ImageDraw.Draw(page).text((2, top + 4), label + f"   step {ratio:.1f} times before   |  render before, render filled, window before, window drawn again", fill=(0, 0, 0))
        for k, pic in enumerate(pics):
            page.paste(pic.resize((384, 512), Image.Resampling.NEAREST), (k * 388, top + 20))
    page.save(f"{prefix}-{s // per + 1}.jpg", quality=93)
print(f"{len(rows)} window sides, {(len(rows) + per - 1) // per} sheets")
