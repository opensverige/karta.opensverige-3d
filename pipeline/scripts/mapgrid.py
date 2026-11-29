"""Shared layout of the whole-city maps: one canvas per viewing direction, on the grids of
renderer/grid-config.ts.

The canvas is the bounding box of a shot list (renderer/boundary/stockholm-shots.json for the
first direction, stockholm-shots-north.json for north up; the list names its grid). It is sparse:
only the listed shots exist. Canvas pixels are counted from the top-left corner of the top-left
shot of that box, so they move when the list grows to the left or upwards.

Two things do not move when the canvas grows, because they are counted from a fixed shot of the
grid (the anchor) and not from the canvas corner:
- the redraw windows, 1024 px on one 768 px grid. For the first direction the anchor is the corner
  of the inner-city canvas (diffusion/blocks/innerstad), so its windows are reused;
- the regions, 36 x 4 windows each, one job for one card. A region keeps its name and its windows.

A planned region remembers in "originShot" which canvas corner its "offset" is counted from.
region_blocks() moves the offset into the canvas of the layout it is given, and rebase_blocks()
writes that into the files, so scripts that read "offset" as it stands keep working.
"""
from __future__ import annotations

import glob
import json
import os

ROOT = os.environ.get("SIMCITY_ROOT", r"C:\Users\<user>\Documents\SimCIty-AIkarta")
SHOT = 2048
MPP = 0.25
WIN = 1024
STEP = 768
# a region is this many window columns and rows; one region is one job for one card
REGION_COLS, REGION_ROWS = 36, 4

# shots    folder of the grid's shots under renderer/output
# anchor   (column, row) of the shot whose top-left corner the window grid is counted from
# region0  added to a window's index from the anchor before it is cut into regions. For the first
#          grid it makes the regions planned on 10 and 11 Nov keep their names.
# reuse    a canvas drawn earlier on the same window grid, whose windows are taken as they are
GRIDS = {
    "stockholm-grid-1": {"shots": "grid", "anchor": (-6, 5), "region0": (72, 2), "reuse": "innerstad"},
    "stockholm-grid-north": {"shots": "grid-north", "anchor": (0, -1), "region0": (0, 0), "reuse": None},
    # Gothenburg, north up (13 Nov): its own origin in renderer/grid-config.ts. The anchor is the top-left
    # shot of the first shot list (renderer/boundary/goteborg/goteborg-shots-north.json), so its regions
    # count from 0; shots added left of or above it later give negative region numbers, as elsewhere.
    # "groundNoise": every plan of this grid tells the draw scripts to start each window from the noise
    # of its place in the map (block.json "groundNoise", read by diffusion/run_block.py and run_fix.py),
    # so the whole map is drawn one way whoever starts the dispatcher. The Stockholm maps do not have it.
    "goteborg-grid-north": {"shots": "grid-goteborg-north", "anchor": (-32, 25), "region0": (0, 0), "reuse": None, "groundNoise": True, "seaGrow": 38},
    # Malmö, north up (13 Nov): as Gothenburg. The sea stands between 23 and 37 m in its shots (far out
    # Google has only a coarse blue surface), the harbour's land from 38 m. The anchor is the top-left shot
    # of the city's shot list (the municipality cut to the city, make_shot_list.CITIES "clip"); nothing
    # was drawn on the first list of the whole municipality, whose top-left shot was -16,12.
    "malmo-grid-north": {"shots": "grid-malmo-north", "anchor": (-15, 6), "region0": (0, 0), "reuse": None, "groundNoise": True, "seaGrow": 38, "tealSea": True},
}
# the inner-city canvas started at shot column -6, and its top row was shot row 5
OLD_COL, OLD_TOP_ROW = GRIDS["stockholm-grid-1"]["anchor"]


class Layout:
    def __init__(self, shots_file):
        data = json.load(open(shots_file, encoding="utf-8"))
        self.grid = data.get("grid", "stockholm-grid-1")
        if self.grid not in GRIDS:
            raise SystemExit(f"{shots_file}: grid {self.grid} is not known to scripts/mapgrid.py")
        spec = GRIDS[self.grid]
        self.grid_dir = os.path.join(ROOT, "renderer", "output", spec["shots"])
        self.reuse = spec["reuse"]
        self.ground_noise = bool(spec.get("groundNoise", False))
        # "seaGrow": the plan's water mask also takes water of other colours at the level of the water it
        # finds by colour (scripts/plan_block.py grow_by_height). Gothenburg's sea is not one colour.
        # Its value is the highest the sea and its lagoons stand in the grid's shots, in metres (0 = off).
        self.sea_grow = spec.get("seaGrow", 0)
        # "tealSea": the water rules take teal that is not smooth as sea, not as crops (plan_block.TEAL_IS_SEA)
        self.teal_sea = bool(spec.get("tealSea", False))
        self.region0 = spec["region0"]
        self.shots = {tuple(shot) for shot in data["shots"]}
        cols = [shot[0] for shot in self.shots]
        rows = [shot[1] for shot in self.shots]
        self.cmin, self.cmax, self.rmin, self.rmax = min(cols), max(cols), min(rows), max(rows)
        self.width = (self.cmax - self.cmin + 1) * SHOT
        self.height = (self.rmax - self.rmin + 1) * SHOT
        # where the anchor sits in this canvas (for the first grid: the inner-city canvas)
        self.anchor_x = (spec["anchor"][0] - self.cmin) * SHOT
        self.anchor_y = (self.rmax - spec["anchor"][1]) * SHOT
        self.old_x, self.old_y = self.anchor_x, self.anchor_y
        # the window grid: x = gx0 + 768 i, y = gy0 + 768 j, counted so that i, j >= 0 start inside
        self.gx0 = self.anchor_x % STEP
        self.gy0 = self.anchor_y % STEP
        self.grid_cols = (self.width - WIN - self.gx0) // STEP + 1
        self.grid_rows = (self.height - WIN - self.gy0) // STEP + 1

    def shot_origin(self, col, row):
        return (col - self.cmin) * SHOT, (self.rmax - row) * SHOT

    def shot_at(self, x, y):
        return self.cmin + x // SHOT, self.rmax - y // SHOT

    def window_origin(self, i, j):
        return self.gx0 + STEP * i, self.gy0 + STEP * j

    def window_inside(self, x, y, have=None):
        """True when all four corners of the window lie in listed (or rendered) shots."""
        shots = self.shots if have is None else have
        return all(self.shot_at(px, py) in shots for px in (x, x + WIN - 1) for py in (y, y + WIN - 1))

    def region_of(self, x, y):
        """The region (a, b) of the window at canvas position x, y. Negative above or left of the first plan."""
        i = (x - self.anchor_x) // STEP + self.region0[0]
        j = (y - self.anchor_y) // STEP + self.region0[1]
        return i // REGION_COLS, j // REGION_ROWS

    def region_origin(self, a, b):
        """Canvas position of the first window of region (a, b). It can lie outside the canvas."""
        return (
            self.anchor_x + (a * REGION_COLS - self.region0[0]) * STEP,
            self.anchor_y + (b * REGION_ROWS - self.region0[1]) * STEP,
        )

    def region_windows(self, a, b):
        """Origins of the windows of region (a, b) that lie inside the canvas, row by row."""
        x0, y0 = self.region_origin(a, b)
        for j in range(REGION_ROWS):
            for i in range(REGION_COLS):
                x, y = x0 + i * STEP, y0 + j * STEP
                if x >= 0 and y >= 0 and x + WIN <= self.width and y + WIN <= self.height:
                    yield x, y

    def region_box(self, a, b):
        """Canvas rectangle holding every window of region (a, b)."""
        x0, y0 = self.region_origin(a, b)
        x1 = min(x0 + REGION_COLS * STEP + (WIN - STEP), self.width)
        y1 = min(y0 + REGION_ROWS * STEP + (WIN - STEP), self.height)
        return max(x0, 0), max(y0, 0), x1, y1

    def regions(self):
        a0, b0 = self.region_of(self.gx0, self.gy0)
        a1, b1 = self.region_of(self.gx0 + (self.grid_cols - 1) * STEP, self.gy0 + (self.grid_rows - 1) * STEP)
        for b in range(b0, b1 + 1):
            for a in range(a0, a1 + 1):
                yield a, b

    def origin_shot(self):
        return {"col": self.cmin, "row": self.rmax}

    def shift_from(self, origin):
        """Pixels to add to a position counted from another canvas corner (an "originShot")."""
        return (origin["col"] - self.cmin) * SHOT, (self.rmax - origin["row"]) * SHOT


def old_windows(layout):
    """Windows of the canvas drawn earlier on this grid, in whole-canvas pixels: drawn files and water windows."""
    drawn, water = {}, set()
    if not layout.reuse:
        return drawn, water
    for path in sorted(glob.glob(os.path.join(ROOT, "diffusion", "blocks", layout.reuse, "band-*", "block.json"))):
        block = json.load(open(path, encoding="utf-8"))
        folder = os.path.dirname(path)
        ox = layout.old_x + block["offset"]["x"]
        oy = layout.old_y + block["offset"]["y"]
        for entry in block["windows"]:
            drawn[(entry["x"] + ox, entry["y"] + oy)] = os.path.join(folder, "windows", f"w_{entry['x']}_{entry['y']}.png")
        for entry in block["waterWindows"]:
            water.add((entry["x"] + ox, entry["y"] + oy))
    return drawn, water


def region_blocks(map_dir, layout=None):
    """Planned regions of a whole-city map: their block.json with the folder added.

    With a layout, "offset" is given in that layout's canvas, also for regions planned when the
    canvas was smaller.
    """
    blocks = []
    for path in sorted(glob.glob(os.path.join(map_dir, "region-*", "block.json"))):
        block = json.load(open(path, encoding="utf-8"))
        block["dir"] = os.path.dirname(path)
        if layout is not None:
            if "originShot" not in block:
                raise SystemExit(f"{path} has no originShot: it cannot be placed in a canvas that has grown")
            dx, dy = layout.shift_from(block["originShot"])
            block["offset"] = {"x": block["offset"]["x"] + dx, "y": block["offset"]["y"] + dy}
        blocks.append(block)
    return blocks


def rebase_blocks(map_dir, layout):
    """Write every planned region's offset into the canvas of this layout. Returns how many files changed."""
    changed = 0
    for path in sorted(glob.glob(os.path.join(map_dir, "region-*", "block.json"))):
        block = json.load(open(path, encoding="utf-8"))
        if "originShot" not in block:
            raise SystemExit(f"{path} has no originShot: it cannot be placed in a canvas that has grown")
        same_corner = block["originShot"] == layout.origin_shot()
        if same_corner and block.get("canvasWidth") == layout.width and block.get("canvasHeight") == layout.height:
            continue
        dx, dy = layout.shift_from(block["originShot"])
        block["offset"] = {"x": block["offset"]["x"] + dx, "y": block["offset"]["y"] + dy}
        block["originShot"] = layout.origin_shot()
        block["canvasWidth"], block["canvasHeight"] = layout.width, layout.height
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(block, handle, indent=1)
        changed += 1
    return changed
