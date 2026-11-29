"""Check the Malmö shots rendered since the last run, mend their edges, and list the checked ones.

usage: python docs/malmo/check_new_shots.py [--limit 0.03]

For every shot of renderer/boundary/malmo/malmo-shots-north.json that is rendered and not yet in
renderer/boundary/malmo/malmo-checked.json:
- "loaded" must be true in its json;
- the share of smooth land (scripts/scan_shots.py: 64 px cells whose mean step is under 1.6 grey levels) must
  be at most the limit. Water is left out with the plan's Malmö mask (scripts/plan_block.py with the
  growth by height), not with the dark-blue test alone, which does not know this sea;
- a sliver without ground along a side (scripts/fill_shot_edges.py) is filled in place; the shot as it
  was goes to renderer/output/grid-malmo-north-before-edgefill/.
Shots that pass are added to malmo-checked.json, which scripts/plan_regions.py reads through
SIMCITY_SHOTS_CHECKED. Shots that fail are printed and written to malmo-rerender.json ("shots").
"""
import json
import os
import shutil
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from fill_shot_edges import fill_side, runs  # noqa: E402
from plan_block import water_cells  # noqa: E402
from mapgrid import GRIDS  # noqa: E402

SEA_TOP = GRIDS["malmo-grid-north"].get("seaGrow", 0)  # the highest the sea stands in this grid's shots
import plan_block  # noqa: E402

plan_block.TEAL_IS_SEA = True  # "tealSea" of malmo-grid-north in scripts/mapgrid.py
import torch  # noqa: E402

torch.set_num_threads(1)  # eight workers beside a running render: one thread each

GRID = os.path.join(ROOT, "renderer", "output", "grid-malmo-north")
KEEP = GRID + "-before-edgefill"
B = os.path.join(ROOT, "renderer", "boundary", "malmo")
CELL, SMOOTH_STEP = 64, 1.6


def check(shot):
    col, row = shot
    base = os.path.join(GRID, f"shot_{col}_{row}")
    meta = json.load(open(base + ".json", encoding="utf-8"))
    if not meta.get("loaded"):
        return shot, "not loaded", None
    source_c = Image.open(base + "-color.png")
    source_h = Image.open(base + "-height.png")
    colour_mode, height_mode = source_c.mode, source_h.mode
    colour, height = np.array(source_c), np.array(source_h)
    if height.ndim == 2:
        height = height[..., None]
    found = {}
    views = {
        "left": (colour, height),
        "right": (colour[:, ::-1], height[:, ::-1]),
        "top": (colour.transpose(1, 0, 2), height.transpose(1, 0, 2)),
        "bottom": (colour.transpose(1, 0, 2)[:, ::-1], height.transpose(1, 0, 2)[:, ::-1]),
    }
    for side, (cview, hview) in views.items():
        rows, deepest = fill_side(cview, hview, 20)
        if len(rows):
            found[side] = {"px": int(len(rows)), "deepest": deepest, "runs": runs(rows)}
    if found:
        os.makedirs(KEEP, exist_ok=True)
        for suffix in ("-color.png", "-height.png", ".json"):
            if not os.path.exists(os.path.join(KEEP, os.path.basename(base) + suffix)):
                shutil.copyfile(base + suffix, os.path.join(KEEP, os.path.basename(base) + suffix))
        meta["edgeFilled"] = found
        Image.fromarray(colour, colour_mode).save(base + "-color.png")
        Image.fromarray(height[..., 0] if height_mode == "L" else height, height_mode).save(base + "-height.png")
        with open(base + ".json", "w", encoding="utf-8") as handle:
            handle.write(json.dumps(meta, indent=2) + "\n")
    rgb = np.asarray(Image.fromarray(colour, colour_mode).convert("RGB"), dtype=np.float32)
    high = height[..., 0] if height.shape[-1] else height
    grey = rgb.mean(axis=2)
    step = np.zeros_like(grey)
    step[:, 1:] += np.abs(np.diff(grey, axis=1))
    step[1:, :] += np.abs(np.diff(grey, axis=0))
    step /= 2
    n = grey.shape[0] // CELL
    cells = lambda v: v[: n * CELL, : n * CELL].reshape(n, CELL, n, CELL).mean(axis=(1, 3))  # noqa: E731
    small = np.asarray(Image.fromarray(rgb.astype(np.uint8)).resize((256, 256), Image.Resampling.BOX))
    low = np.asarray(Image.fromarray(high).resize((256, 256), Image.Resampling.BOX))
    water, _ = water_cells(small, low, SEA_TOP)
    # sea of another colour with no dark blue in the shot to grow from: anything within a metre of the most
    # common height, when that height holds over half the shot, is taken as water here
    counts = np.bincount(np.rint(low).astype(int).ravel(), minlength=256)
    top = int(counts.argmax())
    if counts[top] > 0.5 * low.size:
        water = water | (np.abs(low - top) <= 1)
    wet = water.reshape(n, 256 // n, n, 256 // n).mean(axis=(1, 3)) > 0.5
    smooth = float(((cells(step) < SMOOTH_STEP) & ~wet).mean())
    note = ", ".join(f"{side} {v['px']} px" for side, v in found.items())
    return shot, smooth, note


def main():
    limit = float(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else 0.12  # 0.03 until 02:08 on 13 Nov: 34 shots between 3 and 16 % were all fields, flat roofs and water the mask does not know
    listed = [tuple(s) for s in json.load(open(os.path.join(B, "malmo-shots-north.json")))["shots"]]
    checked_path = os.path.join(B, "malmo-checked.json")
    checked = {tuple(s) for s in json.load(open(checked_path))["shots"]} if os.path.exists(checked_path) else set()
    todo = [s for s in listed if s not in checked and all(os.path.exists(os.path.join(GRID, f"shot_{s[0]}_{s[1]}{x}")) for x in ("-color.png", "-height.png", ".json"))]
    bad, mended = [], 0
    with Pool(4) as pool:
        for shot, result, note in pool.imap_unordered(check, todo, chunksize=4):
            if result == "not loaded" or result > limit:
                bad.append((shot, result))
                continue
            checked.add(shot)
            if note:
                mended += 1
                print(f"shot {shot[0]},{shot[1]}: edge filled: {note}", flush=True)
    for shot, result in sorted(bad, key=lambda b: str(b[1]), reverse=True):
        print(f"shot {shot[0]},{shot[1]}: {'not loaded' if result == 'not loaded' else f'smooth land {result:.1%}'}")
    with open(checked_path, "w", encoding="utf-8") as handle:
        json.dump({"grid": "malmo-grid-north", "shots": sorted(list(s) for s in checked)}, handle)
    with open(os.path.join(B, "malmo-rerender.json"), "w", encoding="utf-8") as handle:
        json.dump({"grid": "malmo-grid-north", "shots": [list(s) for s, _ in bad]}, handle)
    print(f"looked at {len(todo)}, passed {len(todo) - len(bad)}, to render again {len(bad)}, edges filled in {mended}; checked in all {len(checked)} of {len(listed)}")


if __name__ == "__main__":
    main()
