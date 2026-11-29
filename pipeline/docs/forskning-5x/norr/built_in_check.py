"""Blend single chunks with diffusion/blend_map.py as it is, from the small maps already in the map folder, into a folder of its own.

usage: built_in_check.py <first|north> <vote|novote|old> <out tiles dir> <cx,cy> [more chunks]

Read-only on the project: the map folder is only read (deep-small.png, level-small.png, skipped-small.png,
water-small.png, the windows), the tiles go to <out tiles dir>. Windows not drawn yet are left out.
With "novote" the tiles must be byte for byte those of the map's own tiles when they were blended
from the same small maps and windows; --compare <live top-level dir> counts that.
"""
import os
import sys
import time
import warnings

warnings.filterwarnings("ignore")
ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path[:0] = [os.path.join(ROOT, "diffusion"), os.path.join(ROOT, "scripts")]
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import blend_map as bm  # noqa: E402
from mapgrid import Layout, old_windows, region_blocks  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
compare = None
if "--compare" in sys.argv:
    compare = sys.argv[sys.argv.index("--compare") + 1]
    sys.argv.remove("--compare")
    sys.argv.remove(compare)
which, mode, out_dir = sys.argv[1:4]
chunks = [tuple(int(v) for v in text.split(",")) for text in sys.argv[4:]]
name, shots = ("stockholm", "stockholm-shots.json") if which == "first" else ("stockholm-norr", "stockholm-shots-north.json")
map_dir = os.path.join(ROOT, "diffusion", "blocks", name)
layout = Layout(os.path.join(ROOT, "renderer", "boundary", shots))
windows = dict(old_windows(layout)[0])
for block in region_blocks(map_dir, layout):
    for entry in block["windows"]:
        path = os.path.join(block["dir"], "windows", f"w_{entry['x']}_{entry['y']}.png")
        if os.path.exists(path):
            windows[(entry["x"] + block["offset"]["x"], entry["y"] + block["offset"]["y"])] = path
water = np.asarray(Image.open(os.path.join(map_dir, "water-small.png"))) > 0
os.makedirs(out_dir, exist_ok=True)
old = mode == "old"
bm.init_worker(map_dir, out_dir, layout.width, layout.height, layout.grid_dir, layout.cmin, layout.rmax, old, mode == "vote")
for cx, cy in chunks:
    started = time.time()
    inside = []
    for (wx, wy), path in windows.items():
        if wx < (cx + 1) * bm.CHUNK and wx + bm.WIN > cx * bm.CHUNK and wy < (cy + 1) * bm.CHUNK and wy + bm.WIN > cy * bm.CHUNK:
            share = float(water[wy // 8 : (wy + bm.WIN) // 8, wx // 8 : (wx + bm.WIN) // 8].mean())
            light = 1.0 if old else float(np.clip((bm.LIGHT_FROM - share) / bm.LIGHT_SPAN, bm.LIGHT_MIN, 1.0))
            inside.append((wx, wy, path, light))
    bm.blend_chunk((cx, cy, inside))
    line = f"{which} {mode} chunk {cx},{cy}: {len(inside)} windows, {time.time() - started:.0f}s"
    if compare:
        same = differ = 0
        for ty in range(cy * 16, cy * 16 + 16):
            for tx in range(cx * 16, cx * 16 + 16):
                mine, live = os.path.join(out_dir, f"{tx}_{ty}.jpg"), os.path.join(compare, f"{tx}_{ty}.jpg")
                if os.path.exists(mine) and os.path.exists(live):
                    if open(mine, "rb").read() == open(live, "rb").read():
                        same += 1
                    else:
                        differ += 1
        line += f"; against {compare}: {same} tiles byte for byte the same, {differ} differ"
    print(line, flush=True)
