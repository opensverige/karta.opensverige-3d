"""Does run_block.py --ground-noise put every window of both maps at the place in the noise that the blend puts it in the map?

usage: python docs/forskning-5x/e1/regionprov/region_places.py      (CPU only, reads the plans)

For every planned window of both maps (regions, the -add folders, the inner-city bands the first map reuses) and of
the fix folders, two numbers are compared:
- the shift run_block.py (run_fix.py) works out from block.json alone: block offset plus window, in cells, mod 64;
- the shift of the place where blend_map.py puts the window (mapgrid.region_blocks / old_windows with today's
  canvas), counted from the anchor of the window grid.
Also prepares the two trial folders (region_lib.Trial.prepare) and prints what they hold.
"""
from __future__ import annotations

import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import region_lib as rl  # noqa: E402
from mapgrid import Layout, old_windows, region_blocks  # noqa: E402

ROOT = rl.ROOT


def main():
    for map_name, shots in (("stockholm-norr", "stockholm-shots-north.json"), ("stockholm", "stockholm-shots.json")):
        layout = Layout(os.path.join(ROOT, "renderer", "boundary", shots))
        map_dir = os.path.join(ROOT, "diffusion", "blocks", map_name)
        anchor = (layout.anchor_x, layout.anchor_y)
        same = differ = off_grid = 0
        shifts = set()
        placed = {b["name"]: b for b in region_blocks(map_dir, layout)}
        for path in sorted(glob.glob(os.path.join(map_dir, "region-*", "block.json"))):
            raw = json.load(open(path, encoding="utf-8"))  # as run_block.py reads it
            blend = placed[raw["name"]]["offset"]  # where the blend puts the region in today's canvas
            for entry in raw["windows"]:
                mine = rl.run_block_shift(raw, entry)
                x, y = blend["x"] + entry["x"], blend["y"] + entry["y"]
                theirs = (((x - anchor[0]) // 16) % 64, ((y - anchor[1]) // 16) % 64)
                off_grid += (x - anchor[0]) % 768 != 0 or (y - anchor[1]) % 768 != 0
                same += mine == theirs
                differ += mine != theirs
                shifts.add(mine)
        print(f"{map_name}: regions {len(placed)}, windows with the same place {same}, with another {differ}, off the window grid {off_grid}, different shifts {len(shifts)}; anchor {anchor}")
        if layout.reuse:
            drawn, _ = old_windows(layout)  # where the blend puts the band windows
            by_file = {os.path.normpath(path): place for place, path in drawn.items()}
            same = differ = 0
            for path in sorted(glob.glob(os.path.join(ROOT, "diffusion", "blocks", layout.reuse, "band-*", "block.json"))):
                raw = json.load(open(path, encoding="utf-8"))
                for entry in raw["windows"]:
                    mine = rl.run_block_shift(raw, entry)
                    x, y = by_file[os.path.normpath(os.path.join(os.path.dirname(path), "windows", f"w_{entry['x']}_{entry['y']}.png"))]
                    theirs = (((x - anchor[0]) // 16) % 64, ((y - anchor[1]) // 16) % 64)
                    same += mine == theirs
                    differ += mine != theirs
            print(f"{map_name}: inner-city band windows with the same place {same}, with another {differ}")
        for path in sorted(glob.glob(os.path.join(ROOT, "diffusion", "blocks", f"{map_name}-fix-*", "block.json"))):
            raw = json.load(open(path, encoding="utf-8"))
            same = differ = 0
            for entry in raw["windows"]:
                mine = ((entry["x"] // 16) % 64, (entry["y"] // 16) % 64)  # run_fix.py: canvas pixels as they stand
                theirs = (((entry["x"] - anchor[0]) // 16) % 64, ((entry["y"] - anchor[1]) // 16) % 64)
                same += mine == theirs
                differ += mine != theirs
            print(f"{os.path.basename(os.path.dirname(path))}: fix windows with the same place {same}, with another {differ}")
    for name in rl.TRIALS:
        trial = rl.Trial(name)
        trial.prepare()
        shifts = {}
        for place in trial.windows:
            shifts[trial.shift(*place)] = shifts.get(trial.shift(*place), 0) + 1
        raw = json.load(open(os.path.join(trial.dir, "block.json"), encoding="utf-8"))
        print(f"{name}: {trial.source} -> {trial.dir}; canvas box {trial.box()}, {trial.cols} x {trial.rows} windows, {len(trial.windows)} to draw, "
              f"{len(trial.water_windows)} water windows, windows per shift {min(shifts.values())} to {max(shifts.values())}, with shift 0,0: {shifts.get((0, 0), 0)}; "
              f"block.json offset {raw['offset']} originShot {raw.get('originShot')}")


if __name__ == "__main__":
    main()
