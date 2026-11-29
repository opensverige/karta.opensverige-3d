"""Blend the test canvases the way the map is blended, water fill included, for both versions of the windows.

usage: python docs/forskning-5x/e1/markbrus/ground_blend.py [check] [canvas ...]      (default: all four canvases)

The blend is ground_lib.blend_rect(): the steps of blend_chunk() in diffusion/blend_map.py, calling
that file's own functions (weights, light water windows, fill 24 m out, fill to the shore with the
model's vote, water windows), for the rectangle of a canvas and only the canvas's own windows. Inside
256 px from the canvas edge that is what the map's tiles would hold; in the outer 256 px the map also
has windows from outside the canvas.

"check" blends one chunk of the map (34,14: the one the canvas "brygga" lies in) with blend_chunk()
itself into data/check/live/ and with blend_rect() into data/check/mine/, from the same windows of the
map, and counts the tiles that are the same byte for byte.

Writes per canvas data/<canvas>/<version>-blend.png (as the tiles would be), <version>-model.png (the
windows blended, no fill), <version>-alpha.png (how much of each pixel is fill), <version>-vote.png
(how much the model's own drawing is its water colour), and doubt.png, shore.png (where the fill asks
the model, and the fill before it asks). CPU only.
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import ground_lib as gl  # noqa: E402

bm = gl.bm


def save_grey(values, path):
    Image.fromarray(np.clip(np.rint(values * 255.0), 0, 255).astype(np.uint8), "L").save(path)


def check(state, water_small):
    cx, cy = 34, 14
    x0, y0 = cx * bm.CHUNK, cy * bm.CHUNK
    x1, y1 = x0 + bm.CHUNK, y0 + bm.CHUNK
    layout = gl.Layout(gl.SHOTS)
    paths = {}
    for block in gl.region_blocks(gl.MAP_DIR, layout):
        for entry in block["windows"]:
            wx, wy = entry["x"] + block["offset"]["x"], entry["y"] + block["offset"]["y"]
            if wx < x1 and wx + gl.WIN > x0 and wy < y1 and wy + gl.WIN > y0:
                paths[(wx, wy)] = os.path.join(block["dir"], "windows", f"w_{entry['x']}_{entry['y']}.png")
    live_dir, mine_dir = os.path.join(gl.DATA, "check", "live"), os.path.join(gl.DATA, "check", "mine")
    os.makedirs(live_dir, exist_ok=True)
    os.makedirs(mine_dir, exist_ok=True)
    inside = []
    for (wx, wy), path in paths.items():
        share = float(water_small[wy // 8 : (wy + gl.WIN) // 8, wx // 8 : (wx + gl.WIN) // 8].mean())
        inside.append((wx, wy, path, float(np.clip((bm.LIGHT_FROM - share) / bm.LIGHT_SPAN, bm.LIGHT_MIN, 1.0))))
    state["top_dir"] = live_dir
    began = time.time()
    bm.blend_chunk((cx, cy, inside))
    print(f"blend_chunk({cx},{cy}): {len(inside)} windows, {time.time() - began:.0f}s", flush=True)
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
    print(f"blend_rect against blend_chunk on chunk {cx},{cy}: {same} tiles the same byte for byte, {differ} differ", flush=True)


def main():
    args = sys.argv[1:]
    state = gl.blend_state()
    water_small = np.asarray(Image.open(os.path.join(gl.MAP_DIR, "water-small.png"))) > 0
    if "check" in args:
        check(state, water_small)
        args.remove("check")
        if not args:
            return
    for canvas in gl.all_canvases(args or None):
        x0, y0, x1, y1 = canvas.box()
        for version in gl.VERSIONS:
            if not all(os.path.exists(canvas.path(version, *place)) for place in canvas.windows):
                print(f"{canvas.name} {version}: not all windows are drawn yet, skipped", flush=True)
                continue
            began = time.time()
            result = gl.blend_rect(state, canvas.load(version), water_small, x0, y0, x1, y1)
            stem = os.path.join(canvas.dir, version)
            Image.fromarray(result["out"], "RGB").save(stem + "-blend.png")
            Image.fromarray(result["model"], "RGB").save(stem + "-model.png")
            save_grey(result["alpha"], stem + "-alpha.png")
            if result["shore"] is not None:
                save_grey(result["vote"], stem + "-vote.png")
                save_grey(result["doubt"], os.path.join(canvas.dir, "doubt.png"))
                save_grey(result["shore"], os.path.join(canvas.dir, "shore.png"))
            light = {f"{x},{y}": round(v, 3) for (x, y), v in result["lights"].items() if v < 1.0}
            print(
                f"{canvas.name} {version}: fill {float(result['alpha'].mean()):.4f} of the canvas, "
                f"in doubt {0.0 if result['doubt'] is None else float(result['doubt'].mean()):.4f}, light windows {light}, {time.time() - began:.0f}s",
                flush=True,
            )


if __name__ == "__main__":
    main()
