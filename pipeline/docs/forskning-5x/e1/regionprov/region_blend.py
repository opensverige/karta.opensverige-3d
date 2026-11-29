"""Blend the trial regions the way their maps are blended, water fill included, for both versions of the windows.

usage: python docs/forskning-5x/e1/regionprov/region_blend.py [check] [norr] [forsta]      (default: both trials)

The blend is ground_lib.blend_rect() of the earlier test: the steps of blend_chunk() in diffusion/blend_map.py with
that file's own functions, here for the rectangle of a region, 4096 px of its width at a time, and only the region's
own windows. Inside 256 px from the region's edge that is what the map's tiles would hold; in the outer 256 px the
map also has windows of the neighbouring regions.

"check" does for the first direction's map what the earlier test did for north up: one chunk (14,12, in the trial
region) blended with blend_chunk() itself and with blend_rect() from the same windows of the map, tiles compared
byte for byte.

Writes into the trial folder: <version>-blend.png (as the tiles would be), <version>-model.png (the windows blended,
no fill), <version>-alpha.png (how much of each pixel is fill), <version>-vote.png, doubt.png. CPU only.
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import region_lib as rl  # noqa: E402
from mapgrid import WIN, old_windows, region_blocks  # noqa: E402

bm, gl = rl.bm, rl.gl
PIECE = 4096


def check(trial):
    cx, cy = 14, 12
    state, water_small = trial.state(), trial.water_small()
    x0, y0 = cx * bm.CHUNK, cy * bm.CHUNK
    x1, y1 = x0 + bm.CHUNK, y0 + bm.CHUNK
    paths = {place: path for place, path in old_windows(trial.layout)[0].items()}
    for block in region_blocks(trial.map_dir, trial.layout):
        for entry in block["windows"]:
            paths[(entry["x"] + block["offset"]["x"], entry["y"] + block["offset"]["y"])] = os.path.join(block["dir"], "windows", f"w_{entry['x']}_{entry['y']}.png")
    paths = {(wx, wy): p for (wx, wy), p in paths.items() if wx < x1 and wx + WIN > x0 and wy < y1 and wy + WIN > y0 and os.path.exists(p)}
    live_dir, mine_dir = os.path.join(HERE, "check", "live"), os.path.join(HERE, "check", "mine")
    os.makedirs(live_dir, exist_ok=True)
    os.makedirs(mine_dir, exist_ok=True)
    inside = []
    for (wx, wy), path in paths.items():
        share = float(water_small[wy // 8 : (wy + WIN) // 8, wx // 8 : (wx + WIN) // 8].mean())
        inside.append((wx, wy, path, float(np.clip((bm.LIGHT_FROM - share) / bm.LIGHT_SPAN, bm.LIGHT_MIN, 1.0))))
    state["top_dir"] = live_dir
    bm.blend_chunk((cx, cy, inside))
    windows = {place: np.asarray(Image.open(path).convert("RGB"), dtype=np.float32) for place, path in paths.items()}
    out = gl.blend_rect(state, windows, water_small, x0, y0, x1, y1)["out"]
    same = differ = 0
    for ty in range(y0 // bm.TILE, y1 // bm.TILE):
        for tx in range(x0 // bm.TILE, x1 // bm.TILE):
            px, py = tx * bm.TILE - x0, ty * bm.TILE - y0
            mine = os.path.join(mine_dir, f"{tx}_{ty}.jpg")
            bm.save_tile(out[py : py + bm.TILE, px : px + bm.TILE], mine)
            if open(mine, "rb").read() == open(os.path.join(live_dir, f"{tx}_{ty}.jpg"), "rb").read():
                same += 1
            else:
                differ += 1
    print(f"{trial.name}: blend_rect against blend_chunk on chunk {cx},{cy} with {len(inside)} windows of the map: {same} tiles the same byte for byte, {differ} differ", flush=True)


def blend(trial):
    state, water_small = trial.state(), trial.water_small()
    x0, y0, x1, y1 = trial.box()
    w, h = trial.width, trial.height
    for version in rl.VERSIONS:
        if not all(os.path.exists(trial.path(version, *place)) for place in trial.windows):
            print(f"{trial.name} {version}: not all windows are drawn yet, skipped", flush=True)
            continue
        began = time.time()
        out = np.zeros((h, w, 3), dtype=np.uint8)
        model = np.zeros((h, w, 3), dtype=np.uint8)
        alpha = np.zeros((h, w), dtype=np.uint8)
        vote = np.zeros((h, w), dtype=np.uint8)
        doubt = np.zeros((h, w), dtype=np.uint8)
        lights = {}
        for a in range(x0, x1, PIECE):
            b = min(a + PIECE, x1)
            places = [p for p in trial.windows if p[0] < b and p[0] + WIN > a]
            result = gl.blend_rect(state, trial.load(version, places), water_small, a, y0, b, y1)
            cut = slice(a - x0, b - x0)
            out[:, cut], model[:, cut] = result["out"], result["model"]
            alpha[:, cut] = np.clip(np.rint(result["alpha"] * 255.0), 0, 255)
            if result["doubt"] is not None:
                doubt[:, cut] = np.clip(np.rint(result["doubt"] * 255.0), 0, 255)
                vote[:, cut] = np.clip(np.rint(result["vote"] * 255.0), 0, 255)
            lights.update(result["lights"])
        stem = os.path.join(trial.dir, version)
        Image.fromarray(out, "RGB").save(stem + "-blend.png", compress_level=3)
        Image.fromarray(model, "RGB").save(stem + "-model.png", compress_level=3)
        Image.fromarray(alpha, "L").save(stem + "-alpha.png")
        Image.fromarray(vote, "L").save(stem + "-vote.png")
        Image.fromarray(doubt, "L").save(os.path.join(trial.dir, "doubt.png"))
        light = sum(v < 1.0 for v in lights.values())
        print(f"{trial.name} {version}: fill {float((alpha > 127).mean()):.4f} of the region, in doubt {float((doubt > 127).mean()):.4f}, windows that count light {light}, {time.time() - began:.0f}s", flush=True)


def main():
    args = sys.argv[1:]
    if "check" in args:
        check(rl.Trial("forsta"))
        args.remove("check")
        if not args:
            return
    for name in args or list(rl.TRIALS):
        blend(rl.Trial(name))


if __name__ == "__main__":
    main()
