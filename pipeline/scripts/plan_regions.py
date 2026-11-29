"""Plan the redraw of the whole-city map: cut it into regions, one job per region.

usage: python scripts/plan_regions.py <map name> <shots json> [info]

Writes diffusion/blocks/<map name>/region-<a>-<b>/ with color.png and block.json for every region
that has windows left to draw. block.json has the layout diffusion/run_block.py reads, plus
"offset", the place of the region in the whole canvas. With "info" it only prints the counts.

A window is planned when all of it lies in rendered shots, it was not already drawn for the
inner-city canvas, and it is not open water (92% water or more).

The shot list names its grid, and with it the folder of the shots (scripts/mapgrid.py): the
first direction or north up. One map folder holds one direction.

When shots are added to the list later (Solna and Sundbyberg were, then Nacka), the windows that
become possible in a region that is already planned go into a new folder beside it,
region-<a>-<b>-add1, -add2 and so on. The dispatcher and the blend read those like any region.
When the added shots make the canvas grow to the left or upwards, the regions planned before are
first moved into the new canvas (their "offset" and "originShot" are rewritten). Regions keep
their names; one above or left of the first plan gets a negative number, as in region-3--2.
"""
from __future__ import annotations

import json
import os
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mapgrid import MPP, ROOT, SHOT, STEP, WIN, Layout, old_windows, rebase_blocks, region_blocks  # noqa: E402
from plan_block import WATER_WINDOW_SHARE, water_mask  # noqa: E402

Image.MAX_IMAGE_PIXELS = None


def rendered(layout):
    have = set()
    # SIMCITY_SHOTS_CHECKED names a list ({"shots": [[col, row], ...]}): only those shots count as rendered.
    # Used while a render is still going, so that no region is planned on a shot that has not been checked.
    checked_file = os.environ.get("SIMCITY_SHOTS_CHECKED")
    checked = {tuple(shot) for shot in json.load(open(checked_file, encoding="utf-8"))["shots"]} if checked_file else None
    for col, row in layout.shots:
        if checked is not None and (col, row) not in checked:
            continue
        meta = os.path.join(layout.grid_dir, f"shot_{col}_{row}.json")
        if os.path.exists(meta) and json.load(open(meta, encoding="utf-8")).get("loaded"):
            have.add((col, row))
    return have


def region_windows(layout, a, b, have, taken):
    return [(x, y) for x, y in layout.region_windows(a, b) if (x, y) not in taken and layout.window_inside(x, y, have)]


def paste_region(layout, box, suffix, mode, have):
    x0, y0, x1, y1 = box
    canvas = Image.new(mode, (x1 - x0, y1 - y0))
    for sx in range(x0 // SHOT, (x1 - 1) // SHOT + 1):
        for sy in range(y0 // SHOT, (y1 - 1) // SHOT + 1):
            shot = (layout.cmin + sx, layout.rmax - sy)
            if shot not in have:
                continue
            image = Image.open(os.path.join(layout.grid_dir, f"shot_{shot[0]}_{shot[1]}-{suffix}.png")).convert(mode)
            canvas.paste(image, (sx * SHOT - x0, sy * SHOT - y0))
    return canvas


def plan_one(job):
    shots_file, map_dir, a, b, windows, have, folder = job
    layout = Layout(shots_file)
    box = layout.region_box(a, b)
    x0, y0, x1, y1 = box
    out_dir = os.path.join(map_dir, folder)
    os.makedirs(out_dir, exist_ok=True)
    color = paste_region(layout, box, "color", "RGB", have)
    height = paste_region(layout, box, "height", "L", have)
    import plan_block

    plan_block.TEAL_IS_SEA = layout.teal_sea
    mask, level = water_mask(color, height, layout.sea_grow)
    water = np.asarray(mask, dtype=np.float32) / 255.0
    draw, skip = [], []
    for x, y in windows:
        lx, ly = x - x0, y - y0
        share = float(water[ly : ly + WIN, lx : lx + WIN].mean())
        entry = {"x": lx, "y": ly, "water": round(share, 3)}
        (skip if share >= WATER_WINDOW_SHARE else draw).append(entry)
    if draw:
        color.save(os.path.join(out_dir, "color.png"), compress_level=4)
    block = {
        "name": folder,
        "grid": layout.grid,
        "canvasWidth": layout.width,
        "canvasHeight": layout.height,
        "originShot": layout.origin_shot(),
        "offset": {"x": x0, "y": y0},
        "width": x1 - x0,
        "height": y1 - y0,
        "metersPerPixel": MPP,
        "window": WIN,
        "step": STEP,
        "waterLevelMeters": level,
        "waterWindowShare": WATER_WINDOW_SHARE,
        "windows": draw,
        "waterWindows": skip,
    }
    if layout.ground_noise:
        block["groundNoise"] = True  # run_block.py then starts each window from the noise of its place
    with open(os.path.join(out_dir, "block.json"), "w", encoding="utf-8") as handle:
        json.dump(block, handle, indent=1)
    return folder, len(draw), len(skip)


def free_folder(map_dir, a, b):
    """The folder for new windows of region (a, b): its own name, or the next -add<n> beside it."""
    name = f"region-{a}-{b}"
    number = 0
    while os.path.exists(os.path.join(map_dir, name, "block.json")):
        number += 1
        name = f"region-{a}-{b}-add{number}"
    return name


def main():
    if len(sys.argv) < 3:
        raise SystemExit("usage: plan_regions.py <map name> <shots json> [info]")
    name, shots_file = sys.argv[1], os.path.abspath(sys.argv[2])
    info = len(sys.argv) > 3 and sys.argv[3] == "info"
    layout = Layout(shots_file)
    have = rendered(layout)
    missing = layout.shots - have
    drawn, old_water = old_windows(layout)
    taken = set(drawn) | old_water
    map_dir = os.path.join(ROOT, "diffusion", "blocks", name)
    for block in region_blocks(map_dir):
        if block.get("grid", layout.grid) != layout.grid:
            raise SystemExit(f"{block['dir']} was planned on {block['grid']}, the shot list is on {layout.grid}")
    if not info:
        moved = rebase_blocks(map_dir, layout)
        if moved:
            print(f"the canvas has grown: {moved} planned regions moved into it")
    # windows of this map that are planned already, drawn or left out as water
    for block in region_blocks(map_dir, layout):
        ox, oy = block["offset"]["x"], block["offset"]["y"]
        for entry in block["windows"] + block["waterWindows"]:
            taken.add((entry["x"] + ox, entry["y"] + oy))
    print(
        f"canvas {layout.width}x{layout.height} shots {len(layout.shots)} rendered {len(have)} "
        f"window grid {layout.grid_cols}x{layout.grid_rows} already drawn {len(drawn)} old water {len(old_water)}"
    )
    jobs, total, waiting, planned = [], 0, 0, 0
    for a, b in layout.regions():
        # the windows of a region are planned together, when every listed shot it touches is rendered
        x0, y0, x1, y1 = layout.region_box(a, b)
        needed = {
            (layout.cmin + sx, layout.rmax - sy)
            for sx in range(x0 // SHOT, (x1 - 1) // SHOT + 1)
            for sy in range(y0 // SHOT, (y1 - 1) // SHOT + 1)
        } & layout.shots
        if not region_windows(layout, a, b, layout.shots, taken):
            if os.path.exists(os.path.join(map_dir, f"region-{a}-{b}", "block.json")):
                planned += 1
            continue
        if not needed <= have:
            waiting += 1
            continue
        windows = region_windows(layout, a, b, have, taken)
        jobs.append((shots_file, map_dir, a, b, windows, have, free_folder(map_dir, a, b)))
        total += len(windows)
    print(f"regions: planned before {planned}, ready now {len(jobs)} with {total} windows before water, waiting for shots {waiting}")
    if missing:
        print(f"{len(missing)} shots are not rendered yet")
    if info:
        return
    os.makedirs(map_dir, exist_ok=True)
    draw_total = skip_total = 0
    with Pool(4) as pool:
        for region, draw, skip in pool.imap_unordered(plan_one, jobs):
            draw_total += draw
            skip_total += skip
            print(f"{region}: draw {draw} water {skip}", flush=True)
    print(f"planned now: windows to draw {draw_total} water windows {skip_total}")
    marker = os.path.join(map_dir, "PLANNED")
    if not waiting:
        # tells scripts/dispatch.py that no more regions are coming
        open(marker, "w").close()
        print("all regions are planned")
    elif os.path.exists(marker):
        # left from an earlier plan; shots were added since, and regions wait for them
        os.remove(marker)


if __name__ == "__main__":
    main()
