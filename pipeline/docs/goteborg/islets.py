"""Find the plan's water windows that hold land (islets, skerries, a piece of shore) by the blend's water mask.

usage: python docs/goteborg/islets.py [--sheet out.jpg] [--restore N]

For every water window of diffusion/blocks/goteborg-norr: the cells (2 m) that the blend's mask
(water-small.png) does not hold as water and that stand at least 2 m over the water of the window (its
median height among the mask's water cells). A window left out as water is filled whole by the blend, so
such land would vanish from the map. Prints the count per size, writes docs/goteborg/islets.json, and with
--restore N puts every window with at least N such cells back to be drawn (restore_water_windows.py).
"""
import glob
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

Image.MAX_IMAGE_PIXELS = None
ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from mapgrid import Layout  # noqa: E402

M = os.path.join(ROOT, "diffusion", "blocks", "goteborg-norr")
layout = Layout(os.path.join(ROOT, "renderer", "boundary", "goteborg", "goteborg-shots-north.json"))
water = np.asarray(Image.open(os.path.join(M, "water-small.png"))) > 127


def shots_small(x, y, suffix, mode):
    """A window of the shots at 1/8 size."""
    pic = Image.new(mode, (128, 128))
    for sx in range(x // 2048, (x + 1023) // 2048 + 1):
        for sy in range(y // 2048, (y + 1023) // 2048 + 1):
            path = os.path.join(layout.grid_dir, f"shot_{layout.cmin + sx}_{layout.rmax - sy}-{suffix}.png")
            if os.path.exists(path):
                shot = Image.open(path).convert(mode)
                part = shot.crop((max(x - sx * 2048, 0), max(y - sy * 2048, 0), min(x + 1024 - sx * 2048, 2048), min(y + 1024 - sy * 2048, 2048)))
                part = part.resize((part.width // 8, part.height // 8), Image.Resampling.BOX)
                pic.paste(part, ((max(sx * 2048 - x, 0)) // 8, (max(sy * 2048 - y, 0)) // 8))
    return pic


found = []
for b in sorted(glob.glob(os.path.join(M, "region-*", "block.json"))):
    j = json.load(open(b, encoding="utf-8"))
    ox, oy = j["offset"]["x"], j["offset"]["y"]
    for e in j["waterWindows"]:
        x, y = ox + e["x"], oy + e["y"]
        wet = water[y // 8 : (y + 1024) // 8, x // 8 : (x + 1024) // 8]
        if wet.mean() >= 0.998 or not wet.any():
            continue
        high = np.asarray(shots_small(x, y, "height", "L"), dtype=np.float32)
        level = float(np.median(high[wet]))
        land = ~wet & (high >= level + 2.0)
        if land.sum() >= 4:
            found.append({"region": j["name"], "x": e["x"], "y": e["y"], "cx": x, "cy": y, "land": int(land.sum()), "dry": int((~wet).sum()), "level": level})
found.sort(key=lambda f: -f["land"])
json.dump(found, open(os.path.join(ROOT, "docs", "goteborg", "islets.json"), "w"), indent=0)
counts = np.array([f["land"] for f in found])
print("water windows with at least 4 cells of land 2 m over the water:", len(found))
for lo, hi in ((4, 12), (12, 25), (25, 60), (60, 150), (150, 400), (400, 20000)):
    print(f"  {lo * 4} to {hi * 4} m2: {int(((counts >= lo) & (counts < hi)).sum())} windows")
if "--sheet" in sys.argv:
    out = sys.argv[sys.argv.index("--sheet") + 1]
    picks = [found[i] for i in np.linspace(0, len(found) - 1, 40).astype(int)]
    sheet = Image.new("RGB", (8 * 244, 5 * 244), "white")
    d = ImageDraw.Draw(sheet)
    for n, f in enumerate(picks):
        im = shots_small(f["cx"], f["cy"], "color", "RGB").resize((240, 240), Image.Resampling.NEAREST)
        px, py = (n % 8) * 244, (n // 8) * 244
        sheet.paste(im, (px, py))
        d.text((px + 4, py + 2), f"{f['land'] * 4} m2", fill=(255, 255, 0))
    sheet.save(out, quality=85)
if "--restore" in sys.argv:
    least = int(sys.argv[sys.argv.index("--restore") + 1])
    by_region = {}
    for f in found:
        if f["land"] >= least:
            by_region.setdefault(f["region"], []).append(f"{f['x']},{f['y']}")
    total = 0
    for region, places in sorted(by_region.items()):
        result = subprocess.run([sys.executable, os.path.join(ROOT, "docs", "goteborg", "restore_water_windows.py"), region, *places], capture_output=True, text=True)
        print(result.stdout.strip() or result.stderr.strip()[-200:])
        total += len(places)
    print(f"put back to be drawn: {total} windows in {len(by_region)} regions")
