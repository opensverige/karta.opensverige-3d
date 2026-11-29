"""Shared by the scripts of the trial "one region per direction drawn with run_block.py --ground-noise".

Two trial regions, copied out of the maps into folders of their own under docs/forskning-5x/e1/regionprov/
(no plan, dispatcher or blend looks there: they glob diffusion/blocks/<map>/region-* and diffusion/blocks/innerstad/band-*):

  norr    region-0-0 of the north-up map (diffusion/blocks/stockholm-norr): Centralen's tracks, Riddarholmen,
          Strömmen with its bridges, the quays of Skeppsbron, Blasieholmen and Strandvägen, Skeppsholmen, Djurgården
  forsta  region-2-8 of the first direction's map (diffusion/blocks/stockholm): Västberga's industry and the
          railway yard beside it, villas, bays of Mälaren

A trial folder holds block.json and color.png as the map's region has them (copied), windows/ drawn here by
diffusion/run_block.py --ground-noise, and map/ with copies of the map's own windows of the region.
Reads the maps' folders. Writes only under docs/forskning-5x/e1/regionprov/.
"""
from __future__ import annotations

import json
import os
import shutil
import sys

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
E1 = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(E1)))
sys.path[:0] = [os.path.join(E1, "markbrus"), E1, os.path.dirname(E1), os.path.join(ROOT, "diffusion"), os.path.join(ROOT, "scripts")]
import ground_lib as gl  # noqa: E402  blend_rect(), gpu_use()
from mapgrid import STEP, WIN, Layout, region_blocks  # noqa: E402

bm = gl.bm
OVER = WIN - STEP
CELL, PERIOD = 16, 64
TRIALS = {
    "norr": {"map": "stockholm-norr", "shots": "stockholm-shots-north.json", "region": "region-0-0", "what": "norr upp: Centralen, Riddarholmen, Strömmen, Strandvägen, Skeppsholmen, Djurgården"},
    "forsta": {"map": "stockholm", "shots": "stockholm-shots.json", "region": "region-2-8", "what": "första riktningen: Västberga industriområde med bangård, villor, Mälarvikar"},
}
VERSIONS = ("map", "ground")  # the map's own windows, and the windows drawn here with --ground-noise


class Trial:
    def __init__(self, name):
        spec = TRIALS[name]
        self.name, self.what = name, spec["what"]
        self.map_dir = os.path.join(ROOT, "diffusion", "blocks", spec["map"])
        self.shots = os.path.join(ROOT, "renderer", "boundary", spec["shots"])
        self.layout = Layout(self.shots)
        self.source = os.path.join(self.map_dir, spec["region"])
        self.dir = os.path.join(HERE, f"prov-{name}")
        placed = [b for b in region_blocks(self.map_dir, self.layout) if b["name"] == spec["region"]][0]
        self.x0, self.y0 = placed["offset"]["x"], placed["offset"]["y"]  # the region's corner in today's canvas
        self.width, self.height = placed["width"], placed["height"]
        self.cols, self.rows = (self.width - OVER) // STEP, (self.height - OVER) // STEP
        self.windows = {(e["x"] + self.x0, e["y"] + self.y0): (e["x"], e["y"]) for e in placed["windows"]}
        self.water_windows = [(e["x"] + self.x0, e["y"] + self.y0) for e in placed["waterWindows"]]

    def box(self):
        return self.x0, self.y0, self.x0 + self.width, self.y0 + self.height

    def shift(self, x, y):
        """The window's place in the noise pattern, in cells, counted from the anchor of the window grid."""
        return ((x - self.layout.anchor_x) // CELL) % PERIOD, ((y - self.layout.anchor_y) // CELL) % PERIOD

    def path(self, version, x, y):
        lx, ly = self.windows[(x, y)]
        return os.path.join(self.dir, "map" if version == "map" else "windows", f"w_{lx}_{ly}.png")

    def load(self, version, places=None):
        return {p: np.asarray(Image.open(self.path(version, *p)).convert("RGB"), dtype=np.float32) for p in (places or self.windows)}

    def drawn(self):
        return [p for p in self.windows if os.path.exists(self.path("ground", *p))]

    def prepare(self):
        """Copy block.json, color.png and the map's windows of the region into the trial folder."""
        os.makedirs(os.path.join(self.dir, "map"), exist_ok=True)
        for name in ("block.json", "color.png"):
            if not os.path.exists(os.path.join(self.dir, name)):
                shutil.copyfile(os.path.join(self.source, name), os.path.join(self.dir, name))
        for lx, ly in self.windows.values():
            target = os.path.join(self.dir, "map", f"w_{lx}_{ly}.png")
            if not os.path.exists(target):
                shutil.copyfile(os.path.join(self.source, "windows", f"w_{lx}_{ly}.png"), target)

    def colour(self):
        return Image.open(os.path.join(self.dir, "color.png")).convert("RGB")

    def state(self):
        """The state blend_map.blend_chunk() works from for this trial's map, read from the map folder as it stands."""
        bm._state.clear()
        bm.init_worker(self.map_dir, None, self.layout.width, self.layout.height, self.layout.grid_dir, self.layout.cmin, self.layout.rmax, False, True)
        return bm.chunk_state()

    def water_small(self):
        return np.asarray(Image.open(os.path.join(self.map_dir, "water-small.png"))) > 0


def run_block_shift(block, entry):
    """A window's place in the noise as diffusion/run_block.py --ground-noise works it out: from block.json alone."""
    return ((block["offset"]["x"] + entry["x"]) // CELL) % PERIOD, ((block["offset"]["y"] + entry["y"]) // CELL) % PERIOD
