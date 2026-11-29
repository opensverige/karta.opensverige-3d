"""Look again at the water windows of regions planned with an earlier water rule.

usage: python docs/malmo/audit_water_windows.py [--before HH:MM] [--sheet out.jpg]

For every region of diffusion/blocks/malmo-norr whose block.json was written before the given time today
(default: all) and that has water windows: the region's colour and height are put together again from the
shots, the water mask is worked out with the rule as scripts/plan_block.py has it now, and every water window
whose share of water is now under the limit (0.92) is listed. Writes docs/malmo/audit-water-windows.json and,
with --sheet, a sheet of those windows' colour images.
"""
import datetime
import glob
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from mapgrid import WIN, Layout  # noqa: E402
from plan_block import WATER_WINDOW_SHARE, water_mask  # noqa: E402
import plan_block  # noqa: E402

plan_block.TEAL_IS_SEA = True  # "tealSea" of malmo-grid-north in scripts/mapgrid.py
from plan_regions import paste_region  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
MAP = os.path.join(ROOT, "diffusion", "blocks", "malmo-norr")
layout = Layout(os.path.join(ROOT, "renderer", "boundary", "malmo", "malmo-shots-north.json"))
before = None
if "--before" in sys.argv:
    hh, mm = sys.argv[sys.argv.index("--before") + 1].split(":")
    before = datetime.datetime.now().replace(hour=int(hh), minute=int(mm), second=0).timestamp()
found, crops = [], []
looked = 0
for path in sorted(glob.glob(os.path.join(MAP, "region-*", "block.json"))):
    if before is not None and os.path.getmtime(path) >= before:
        continue
    block = json.load(open(path, encoding="utf-8"))
    if not block["waterWindows"]:
        continue
    x0, y0 = block["offset"]["x"], block["offset"]["y"]
    box = (x0, y0, x0 + block["width"], y0 + block["height"])
    colour = paste_region(layout, box, "color", "RGB", layout.shots)
    height = paste_region(layout, box, "height", "L", layout.shots)
    mask, _ = water_mask(colour, height, layout.sea_grow)
    water = np.asarray(mask, dtype=np.float32) / 255.0
    looked += len(block["waterWindows"])
    for entry in block["waterWindows"]:
        share = float(water[entry["y"] : entry["y"] + WIN, entry["x"] : entry["x"] + WIN].mean())
        if share < WATER_WINDOW_SHARE:
            found.append({"region": block["name"], "x": entry["x"], "y": entry["y"], "was": entry["water"], "now": round(share, 3)})
            crops.append((block["name"], entry["x"], entry["y"], share, colour.crop((entry["x"], entry["y"], entry["x"] + WIN, entry["y"] + WIN)).resize((256, 256), Image.Resampling.LANCZOS)))
    print(f"{block['name']}: {len(block['waterWindows'])} water windows, now under the limit: {sum(f['region'] == block['name'] for f in found)}", flush=True)
json.dump(found, open(os.path.join(ROOT, "docs", "malmo", "audit-water-windows.json"), "w"), indent=1)
print(f"water windows looked at {looked}, under the limit with the rule as it is now: {len(found)}")
if "--sheet" in sys.argv and crops:
    out = sys.argv[sys.argv.index("--sheet") + 1]
    per = 7
    sheet = Image.new("RGB", (per * 260, ((len(crops[:56]) + per - 1) // per) * 260), "white")
    d = ImageDraw.Draw(sheet)
    for n, (name, x, y, share, im) in enumerate(crops[:56]):
        px, py = (n % per) * 260, (n // per) * 260
        sheet.paste(im, (px, py))
        d.text((px + 4, py + 2), f"{name[7:]} {x},{y} {share:.2f}", fill=(255, 255, 0))
    sheet.save(out, quality=85)
    print("sheet", out, "shows", min(len(crops), 56), "of", len(crops))
