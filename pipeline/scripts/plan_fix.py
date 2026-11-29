"""Plan the redraw of the windows that lie over grid shots which were rendered again.

usage: python scripts/plan_fix.py <map name> <shots json> <fix name> <fixed grid dir>

Reads   the shots in <fixed grid dir> (the ones rendered again) and their neighbours in the
        grid folder the shot list names (renderer/output/grid or grid-north), and the plan of
        the map (regions, and for the first direction the inner-city bands)
Writes  diffusion/blocks/<fix name>/block.json   the windows to draw again, in canvas pixels
        diffusion/blocks/<fix name>/colour/c_<x>_<y>.png   the new colour image of each window

Nothing of the map itself is touched. diffusion/run_fix.py draws the windows into the same
folder, and scripts/apply_fix.py puts them into the map.

Every planned window that touches a fixed shot is listed. Water is worked out again from the new
shot and its eight neighbours, as scripts/plan_block.py does it, because a shot with unloaded
tiles can have been planned with the wrong water.
"""
from __future__ import annotations

import glob
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mapgrid import ROOT, SHOT, STEP, WIN, Layout, old_windows, region_blocks  # noqa: E402
from plan_block import WATER_WINDOW_SHARE, water_mask  # noqa: E402

Image.MAX_IMAGE_PIXELS = None


def main():
    if len(sys.argv) != 5:
        raise SystemExit("usage: plan_fix.py <map name> <shots json> <fix name> <fixed grid dir>")
    name, shots_file, fix_name, fixed_dir = sys.argv[1], os.path.abspath(sys.argv[2]), sys.argv[3], os.path.abspath(sys.argv[4])
    layout = Layout(shots_file)
    map_dir = os.path.join(ROOT, "diffusion", "blocks", name)
    out_dir = os.path.join(ROOT, "diffusion", "blocks", fix_name)
    os.makedirs(os.path.join(out_dir, "colour"), exist_ok=True)

    fixed = set()
    for path in glob.glob(os.path.join(fixed_dir, "shot_*.json")):
        meta = json.load(open(path, encoding="utf-8"))
        if meta.get("loaded"):
            fixed.add((meta["col"], meta["row"]))
    skip = {tuple(int(v) for v in part.split(",")) for part in os.environ.get("FIX_SKIP_SHOTS", "").split() if part}
    fixed -= skip

    # the plan of the map: every window with where it is kept, and whether it was drawn or left as water
    plan = {}
    drawn, old_water = old_windows(layout)
    for (x, y), path in drawn.items():
        plan[(x, y)] = {"was": "draw", "file": os.path.relpath(path, ROOT).replace(os.sep, "/")}
    for x, y in old_water:
        plan[(x, y)] = {"was": "water", "file": None}
    # with the layout, a region's offset is given in this canvas even when it was planned in a smaller one
    for block in region_blocks(map_dir, layout):
        ox, oy = block["offset"]["x"], block["offset"]["y"]
        for entry in block["windows"]:
            path = os.path.join(block["dir"], "windows", f"w_{entry['x']}_{entry['y']}.png")
            plan[(entry["x"] + ox, entry["y"] + oy)] = {"was": "draw", "file": os.path.relpath(path, ROOT).replace(os.sep, "/"), "block": block["name"]}
        for entry in block["waterWindows"]:
            plan[(entry["x"] + ox, entry["y"] + oy)] = {"was": "water", "file": None, "block": block["name"]}

    def shot_image(col, row, suffix, mode):
        # the grid folder comes from the shot list (first direction or north up)
        for folder in (fixed_dir, layout.grid_dir):
            if folder == fixed_dir and (col, row) not in fixed:
                continue
            path = os.path.join(folder, f"shot_{col}_{row}-{suffix}.png")
            if os.path.exists(path):
                return Image.open(path).convert(mode)
        return None

    entries = {}
    for col, row in sorted(fixed):
        rx0, ry0 = layout.shot_origin(col, row)
        # the shot and its eight neighbours, the fixed shot in the middle
        colour = Image.new("RGB", (3 * SHOT, 3 * SHOT))
        height = Image.new("L", (3 * SHOT, 3 * SHOT))
        for dc in (-1, 0, 1):
            for dr in (-1, 0, 1):
                if (col + dc, row + dr) not in layout.shots:
                    continue
                place = ((dc + 1) * SHOT, (1 - dr) * SHOT)  # the row grows up the picture
                part = shot_image(col + dc, row + dr, "color", "RGB")
                if part is not None:
                    colour.paste(part, place)
                    height.paste(shot_image(col + dc, row + dr, "height", "L"), place)
        import plan_block

        plan_block.TEAL_IS_SEA = layout.teal_sea
        mask, level = water_mask(colour, height, layout.sea_grow)
        water = np.asarray(mask, dtype=np.float32) / 255.0
        lx0, ly0 = rx0 - SHOT, ry0 - SHOT  # canvas position of the corner of the 3 x 3 picture
        i0 = -(-(rx0 - WIN + 1 - layout.gx0) // STEP)
        i1 = (rx0 + SHOT - 1 - layout.gx0) // STEP
        j0 = -(-(ry0 - WIN + 1 - layout.gy0) // STEP)
        j1 = (ry0 + SHOT - 1 - layout.gy0) // STEP
        count = 0
        for j in range(j0, j1 + 1):
            for i in range(i0, i1 + 1):
                x, y = layout.window_origin(i, j)
                if (x, y) not in plan:
                    continue
                share = float(water[y - ly0 : y - ly0 + WIN, x - lx0 : x - lx0 + WIN].mean())
                entry = dict(plan[(x, y)], x=x, y=y, water=round(share, 3), shot=[col, row])
                entry["now"] = "water" if share >= WATER_WINDOW_SHARE else "draw"
                if entry["now"] == "draw":
                    colour.crop((x - lx0, y - ly0, x - lx0 + WIN, y - ly0 + WIN)).save(os.path.join(out_dir, "colour", f"c_{x}_{y}.png"))
                entries[(x, y)] = entry
                count += 1
        print(f"shot {col},{row}: water level {level}, {count} planned windows touch it", flush=True)
    windows = [entries[key] for key in sorted(entries)]
    block = {
        "name": fix_name,
        "map": name,
        "shotsFile": os.path.relpath(shots_file, ROOT).replace(os.sep, "/"),
        "fixedGridDir": os.path.relpath(fixed_dir, ROOT).replace(os.sep, "/"),
        "fixedShots": sorted(list(shot) for shot in fixed),
        "window": WIN,
        "step": STEP,
        "windows": windows,
    }
    if layout.ground_noise:
        block["groundNoise"] = True  # run_fix.py then gives each window the noise of its place, as the map has it
    with open(os.path.join(out_dir, "block.json"), "w", encoding="utf-8") as handle:
        json.dump(block, handle, indent=1)
    draw = sum(entry["now"] == "draw" for entry in windows)
    changed = sum(entry["now"] != entry["was"] for entry in windows)
    print(f"{len(windows)} windows: {draw} to draw, {len(windows) - draw} water, {changed} change between drawn and water")


if __name__ == "__main__":
    main()
