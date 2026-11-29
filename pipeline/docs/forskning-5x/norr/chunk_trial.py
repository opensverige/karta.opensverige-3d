"""Blend single chunks with diffusion/blend_map.py from small maps made earlier, into a folder of its own.

usage: chunk_trial.py <g1|north> <small maps dir> <out tiles dir> <current|candidate|old> <box x0,y0,x1,y1> [more boxes]
"""
import json, os, sys, time, warnings
warnings.filterwarnings("ignore")
ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(ROOT, "diffusion"), os.path.join(ROOT, "scripts")]
import numpy as np
from PIL import Image
import blend_map as bm
from mapgrid import Layout, old_windows, region_blocks

which, maps_dir, out_dir, mode = sys.argv[1:5]
boxes = [tuple(int(v) for v in text.split(",")) for text in sys.argv[5:]]
if which == "g1":
    layout = Layout(os.path.join(ROOT, "renderer", "boundary", "stockholm-shots-898.json"))
    windows, _ = old_windows(layout)
    windows = dict(windows)
    blocks = region_blocks(os.path.join(ROOT, "diffusion", "blocks", "stockholm"), layout)
else:
    layout = Layout(os.path.join(ROOT, "renderer", "boundary", "stockholm-shots-north.json"))
    windows = {}
    blocks = json.load(open(os.path.join(HERE, "north-blocks.json"), encoding="utf-8"))
for block in blocks:
    for entry in block["windows"]:
        path = os.path.join(block["dir"], "windows", f"w_{entry['x']}_{entry['y']}.png")
        if os.path.exists(path):
            windows[(entry["x"] + block["offset"]["x"], entry["y"] + block["offset"]["y"])] = path
water = np.asarray(Image.open(os.path.join(maps_dir, "water-small.png"))) > 0
if mode == "candidate":
    import fine_candidate
    bm.fine_alpha = fine_candidate.fine_alpha
old = mode == "old"
chunks = set()
for x0, y0, x1, y1 in boxes:
    for cx in range(x0 // bm.CHUNK, (x1 - 1) // bm.CHUNK + 1):
        for cy in range(y0 // bm.CHUNK, (y1 - 1) // bm.CHUNK + 1):
            chunks.add((cx, cy))
os.makedirs(out_dir, exist_ok=True)
bm.init_worker(maps_dir, out_dir, layout.width, layout.height, layout.grid_dir, layout.cmin, layout.rmax, old)
started = time.time()
for cx, cy in sorted(chunks):
    inside = []
    for (wx, wy), path in windows.items():
        if wx < (cx + 1) * bm.CHUNK and wx + bm.WIN > cx * bm.CHUNK and wy < (cy + 1) * bm.CHUNK and wy + bm.WIN > cy * bm.CHUNK:
            share = float(water[wy // 8 : (wy + bm.WIN) // 8, wx // 8 : (wx + bm.WIN) // 8].mean())
            light = 1.0 if old else float(np.clip((bm.LIGHT_FROM - share) / bm.LIGHT_SPAN, bm.LIGHT_MIN, 1.0))
            inside.append((wx, wy, path, light))
    bm.blend_chunk((cx, cy, inside))
print(f"{mode}: {len(chunks)} chunks into {out_dir} in {time.time() - started:.0f}s")
