"""Gothenburg: keep the blend's deep water fill off pontoons, boats, skerries and other pale land in the mask.

usage: python docs/goteborg/pale_apply.py windows     list the water windows of the plan that hold such cells
       python docs/goteborg/pale_apply.py restore     put those windows back to be drawn (region-...-add<n>)
       python docs/goteborg/pale_apply.py deep        write deep-small.png again, 24 m off every such cell

Why (13 Nov afternoon; Gustaf: "Ja, laga"): in the finished map the marinas have lost their pontoons and boats
(seen at Långedrag), low skerries are flooded and a landfill of grey rock in the port (Arendal, about 9 ha) is
sea. For a grid with "seaGrow" the mask takes pale things at the water's level, and the deep fill paints them
over. Found and mended on Malmö first: docs/malmo/pale_land.py has the test and the reasons.

Different from Malmö:
- two fifths of a cell's full-size pixels must be pale (not one fifth) and a group is 12 cells (not 6): the
  rippled grey sea west of Hisingen has pale wave crests (docs/goteborg/pale-land-prov-2.jpg);
- the zones of sun glint are left alone (glint-wide-small.png), as pale_land.py does by itself;
- three things that are pale but not land are left out by hand (docs/goteborg/pale-far.jpg): a cloud over the
  sea, a white triangle at the border of two of Google's photo sets, and the wake of a fast boat;
- only deep-small.png is changed. water-small.png and level-small.png stay: the shores of every island are pale
  rock, and with the level kept the full-size test goes on deciding there exactly as it has done.
"""
import json
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
os.environ["PALE_MAP"] = "goteborg"
os.environ["PALE_MIN_GROUP"] = "12"
os.environ["PALE_SHARE"] = "102"
sys.path.insert(0, os.path.join(ROOT, "docs", "malmo"))
import pale_land as pl  # noqa: E402
import blend_map as bm  # noqa: E402
import mapgrid  # noqa: E402

MAP_DIR = pl.MAP_DIR
DOCS = os.path.join(ROOT, "docs", "goteborg")
# cells of the 1/8 canvas (x0, y0, x1, y1): pale, and not land
NOT_LAND = [
    (2560, 8440, 2760, 8710),  # a cloud over the sea
    (3615, 8570, 3675, 8660),  # a white triangle where two photo sets meet
    (30, 8580, 140, 8820),  # the wake of a fast boat
]
MIN_CELLS = 12  # a water window is put back when it holds this many cells (48 m2)


def hard_cells():
    colour, height, water, glint = pl.load()
    hard = pl.pale_cells(np.asarray(colour, dtype=np.float32), water, glint)
    for x0, y0, x1, y1 in NOT_LAND:
        hard[y0:y1, x0:x1] = False
    return hard, water


def main():
    what = sys.argv[1]
    hard, water = hard_cells()
    print(f"pale land in the mask: {int(hard.sum())} cells ({hard.sum() * 4 / 10000:.1f} ha)")
    layout = mapgrid.Layout(pl.SHOTS)
    if what in ("windows", "restore"):
        found = []
        for block in mapgrid.region_blocks(MAP_DIR, layout):
            ox, oy = block["offset"]["x"], block["offset"]["y"]
            for entry in block.get("waterWindows", []):
                x, y = entry["x"] + ox, entry["y"] + oy
                count = int(hard[y // 8 : (y + mapgrid.WIN) // 8, x // 8 : (x + mapgrid.WIN) // 8].sum())
                if count >= MIN_CELLS:
                    found.append({"region": os.path.basename(block["dir"]), "x": entry["x"], "y": entry["y"], "cx": x, "cy": y, "cells": count})
        found.sort(key=lambda f: -f["cells"])
        with open(os.path.join(DOCS, "pale-water-windows.json"), "w", encoding="utf-8") as handle:
            json.dump(found, handle, indent=0)
        print(f"water windows with at least {MIN_CELLS} such cells: {len(found)} in {len({f['region'] for f in found})} regions")
        if what == "restore":
            by_region = {}
            for f in found:
                by_region.setdefault(f["region"], []).append(f"{f['x']},{f['y']}")
            done = 0
            for region, places in sorted(by_region.items()):
                out = subprocess.run([sys.executable, os.path.join(DOCS, "restore_water_windows.py"), region, *places], capture_output=True, text=True)
                line = out.stdout.strip() or out.stderr.strip()[-200:]
                done += len(places) if "windows to" in line else 0
                print("  ", line)
            print("put back:", done)
    elif what == "deep":
        old_path = os.path.join(MAP_DIR, "deep-small.png")
        kept = os.path.join(MAP_DIR, "deep-small-before-pale.png")
        if not os.path.exists(kept):
            shutil.copy2(old_path, kept)
        old = np.asarray(Image.open(kept))
        mask = Image.fromarray((water * 255).astype(np.uint8), "L")
        pull = bm.SHORE_PULL_BACK // bm.MASK_SCALE
        solid = np.asarray(mask.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))) > 127

        def deep_of(cells):
            return np.asarray(Image.fromarray((cells * 255).astype(np.uint8), "L").filter(ImageFilter.MinFilter(2 * pull + 1)).filter(ImageFilter.GaussianBlur(bm.FEATHER / bm.MASK_SCALE)))

        again = deep_of(solid)
        print("deep made again from the mask as it is equals the file:", bool(np.array_equal(again, old)), "| cells that differ:", int((again != old).sum()))
        new = np.minimum(old, deep_of(solid & ~hard))  # never more fill than the file had
        Image.fromarray(new, "L").save(old_path, compress_level=3)
        print(f"deep over half: {int((old > 127).sum())} -> {int((new > 127).sum())} cells ({((old > 127).sum() - (new > 127).sum()) * 4 / 10000:.0f} ha less deep fill)")


if __name__ == "__main__":
    main()
