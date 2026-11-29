"""Put back, to be drawn, the water windows that hold land which is not sea-coloured (piers, breakwaters, sand).

usage: python docs/malmo/restore_piers.py [--dry-run]
Reads docs/malmo/islets.json (docs/malmo/islets.py). Of the listed windows only those are put back where at
least 12 cells (48 m2) outside the blend's water mask stand 2 m over the window's water and are neither bluish
nor dark: far out, Google's coarse sea surface has bumps that the height test alone takes for land.
"""
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from mapgrid import Layout  # noqa: E402

layout = Layout(os.path.join(ROOT, "renderer", "boundary", "malmo", "malmo-shots-north.json"))
M = os.path.join(ROOT, "diffusion", "blocks", "malmo-norr")
water = np.asarray(Image.open(os.path.join(M, "water-small.png"))) > 127


def small(x, y, suffix, mode):
    pic = Image.new(mode, (128, 128))
    for sx in range(x // 2048, (x + 1023) // 2048 + 1):
        for sy in range(y // 2048, (y + 1023) // 2048 + 1):
            path = os.path.join(layout.grid_dir, f"shot_{layout.cmin + sx}_{layout.rmax - sy}-{suffix}.png")
            if os.path.exists(path):
                shot = Image.open(path).convert(mode)
                part = shot.crop((max(x - sx * 2048, 0), max(y - sy * 2048, 0), min(x + 1024 - sx * 2048, 2048), min(y + 1024 - sy * 2048, 2048)))
                pic.paste(part.resize((part.width // 8, part.height // 8), Image.Resampling.BOX), (max(sx * 2048 - x, 0) // 8, max(sy * 2048 - y, 0) // 8))
    return pic


found = json.load(open(os.path.join(ROOT, "docs", "malmo", "islets.json")))
keep = {}
for f in found:
    x, y = f["cx"], f["cy"]
    wet = water[y // 8 : (y + 1024) // 8, x // 8 : (x + 1024) // 8]
    rgb = np.asarray(small(x, y, "color", "RGB"), dtype=np.float32)
    high = np.asarray(small(x, y, "height", "L"), dtype=np.float32)
    land = ~wet & (high >= f["level"] + 2.0) & ~(rgb[..., 2] > rgb[..., 0] + 15) & (rgb.mean(axis=2) > 60)
    if land.sum() >= 12:
        keep.setdefault(f["region"], []).append(f"{f['x']},{f['y']}")
print(f"of {len(found)} listed windows, {sum(len(v) for v in keep.values())} hold land that is not sea-coloured")
if "--dry-run" not in sys.argv:
    for region, places in sorted(keep.items()):
        out = subprocess.run([sys.executable, os.path.join(ROOT, "docs", "malmo", "restore_water_windows.py"), region, *places], capture_output=True, text=True)
        print("  ", out.stdout.strip() or out.stderr.strip()[-200:])
