"""Shared by the scripts of the test "the recipe's noise fixed to the ground, outside dense city".

Four canvases of 4 x 4 windows each on the north-up map's own window grid (diffusion/blocks/stockholm-norr),
so every window drawn here has a window of the map on exactly the same ground to be held against:

  hamn    Djurgården's south shore: wood down to the water, a marina (north canvas 85,760 38,656), a water window
  brygga  islands east of Nacka: wooded shores with houses, the jetty at 141,312 59,000, two water windows
  skog    Nackareservatet: forest and little else
  villor  Bromma: houses with gardens

The noise. The map starts every window from the same 64 x 64 cells of noise (seed 5074). Here the same
64 x 64 cells are laid as a repeating pattern over the MAP, period 64 cells = 1024 px, and a window gets
the piece under it. The pattern is counted from the corner of the shot the window grid itself is counted
from (the anchor of scripts/mapgrid.py: shot 0,-1 of the north grid, north canvas 69,632 34,816 today).
That corner does not move when the canvas grows, so a window keeps its noise. A window i steps of 768 px
from the anchor gets the noise moved by 48 i cells, which is one of 0, 16, 32, 48 (mod 64) on each axis:
16 different pieces in all, and a 4 x 4 canvas holds each of them once. The window whose shift is 0, 0
starts from the noise the map uses today.

Reads the map folder and the grid shots. Writes only under docs/forskning-5x/e1/markbrus/.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
E1 = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(E1)))
sys.path[:0] = [os.path.join(ROOT, "diffusion"), os.path.join(ROOT, "scripts")]
import blend_map as bm  # noqa: E402  only read and called, never edited
from mapgrid import STEP, WIN, Layout, region_blocks  # noqa: E402

DATA = os.path.join(HERE, "data")
MAP_DIR = os.path.join(ROOT, "diffusion", "blocks", "stockholm-norr")
SHOTS = os.path.join(ROOT, "renderer", "boundary", "stockholm-shots-north.json")
COLS = ROWS = 4
SIZE = STEP * (COLS - 1) + WIN  # 3328
OVER = WIN - STEP  # 256
INNER = (OVER, SIZE - OVER)  # inside this, every window that covers a pixel in the map is one of the canvas's own
CELL = 16  # px per latent cell
PERIOD = 64  # cells: the noise pattern repeats every 1024 px
# name: (first window column, first window row) counted on the map's window grid, and what it is
CANVASES = {
    "hamn": (109, 47, "Djurgårdens södra strand: skog ned till vattnet och en småbåtshamn"),
    "brygga": (181, 75, "öar öster om Nacka: skogsstränder, hus och bryggor"),
    "skog": (132, 65, "Nackareservatet: skog och nästan inget annat"),
    "villor": (55, 46, "Bromma: villor med trädgårdar"),
}
VERSIONS = ("map", "ground")  # the map's own windows, and the windows drawn here


class Canvas:
    """One test canvas: where it lies in the map, its windows, which of them the plan left out as water."""

    def __init__(self, name, layout=None, blocks=None):
        self.name = name
        self.layout = layout or Layout(SHOTS)
        i0, j0, self.what = CANVASES[name]
        self.x0, self.y0 = self.layout.window_origin(i0, j0)
        self.dir = os.path.join(DATA, name)
        drawn, water = {}, set()
        for block in blocks if blocks is not None else region_blocks(MAP_DIR, self.layout):
            ox, oy = block["offset"]["x"], block["offset"]["y"]
            for entry in block["windows"]:
                drawn[(entry["x"] + ox, entry["y"] + oy)] = (block["dir"], entry["x"], entry["y"])
            for entry in block["waterWindows"]:
                water.add((entry["x"] + ox, entry["y"] + oy))
        self.windows = {}  # (map x, map y) -> (region folder, x and y in the region's color.png)
        self.water_windows = []
        for j in range(ROWS):
            for i in range(COLS):
                place = (self.x0 + STEP * i, self.y0 + STEP * j)
                if place in drawn:
                    self.windows[place] = drawn[place]
                elif place in water:
                    self.water_windows.append(place)
                else:
                    raise SystemExit(f"{name}: no window planned at {place}")

    def box(self):
        return self.x0, self.y0, self.x0 + SIZE, self.y0 + SIZE

    def shift(self, x, y):
        """The window's place in the noise pattern, in cells, counted from the anchor of the window grid."""
        return ((x - self.layout.anchor_x) // CELL) % PERIOD, ((y - self.layout.anchor_y) // CELL) % PERIOD

    def path(self, version, x, y):
        return os.path.join(self.dir, version, f"w_{x}_{y}.png")

    def colour_tile(self, x, y):
        return os.path.join(self.dir, "colour", f"c_{x}_{y}.png")

    def load(self, version):
        """The windows of one version as float32 arrays, keyed by their corner in the map canvas."""
        return {place: np.asarray(Image.open(self.path(version, *place)).convert("RGB"), dtype=np.float32) for place in self.windows}

    def colour(self):
        return np.asarray(Image.open(os.path.join(self.dir, "colour.png")).convert("RGB"))


def all_canvases(names=None):
    layout = Layout(SHOTS)
    blocks = region_blocks(MAP_DIR, layout)
    return [Canvas(name, layout, blocks) for name in (names or CANVASES)]


def blend_state():
    """The state blend_map.blend_chunk() works from, read from the map folder as it stands."""
    layout = Layout(SHOTS)
    bm.init_worker(MAP_DIR, None, layout.width, layout.height, layout.grid_dir, layout.cmin, layout.rmax, False, True)
    return bm.chunk_state()


def prepare(canvas, state):
    """Cut what the drawing needs: the colour crop of every window from its region's color.png (as
    run_block.py cuts it), the colour image of the whole canvas from the grid shots, and a copy of
    the map's own windows. Says so when a crop from the region differs from the shots."""
    os.makedirs(os.path.join(canvas.dir, "colour"), exist_ok=True)
    os.makedirs(os.path.join(canvas.dir, "map"), exist_ok=True)
    x0, y0, x1, y1 = canvas.box()
    whole_path = os.path.join(canvas.dir, "colour.png")
    if not os.path.exists(whole_path):
        bm.shots_canvas(state, x0, y0, x1, y1, "color", "RGB", (x0, y0, x1, y1)).save(whole_path)
    whole = np.asarray(Image.open(whole_path).convert("RGB"))
    by_region = {}
    for place, (folder, lx, ly) in canvas.windows.items():
        by_region.setdefault(folder, []).append((place, lx, ly))
    differ = 0
    for folder, entries in by_region.items():
        todo = [e for e in entries if not os.path.exists(canvas.colour_tile(*e[0]))]
        region = Image.open(os.path.join(folder, "color.png")).convert("RGB") if todo else None
        for (x, y), lx, ly in entries:
            if region is not None and not os.path.exists(canvas.colour_tile(x, y)):
                region.crop((lx, ly, lx + WIN, ly + WIN)).save(canvas.colour_tile(x, y))
            tile = np.asarray(Image.open(canvas.colour_tile(x, y)).convert("RGB"))
            if not np.array_equal(tile, whole[y - y0 : y - y0 + WIN, x - x0 : x - x0 + WIN]):
                differ += 1
            target = canvas.path("map", x, y)
            if not os.path.exists(target):
                shutil.copyfile(os.path.join(folder, "windows", f"w_{lx}_{ly}.png"), target)
        del region
    return differ


def gpu_use():
    used, load = (
        int(v)
        for v in subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip().split(",")
    )
    return used, load


def blend_rect(state, windows, water_small, x0, y0, x1, y1):
    """blend_map.blend_chunk() for any rectangle of the map canvas, giving the arrays and writing nothing.

    windows is {(map x, map y): float32 array}. The steps and their order are those of blend_chunk():
    the weights of window_weight(), a window that is mostly water counting little, the fill 24 m out
    (deep-small.png), the fill to the shore with the model's vote where the shots cannot tell, the
    plan's water windows filled whole. ground_blend.py checks it against blend_chunk() itself.
    Returns a dict: out (uint8, what the tiles would hold), model (the windows blended, before any
    fill), alpha (how much of each pixel is fill), shore, doubt and vote (None when no water is near),
    drawn, onlyWater.
    """
    w, h = x1 - x0, y1 - y0
    weight = state["weight"]
    skip_here = bm.upsample(state["skipped"], x0, y0, x1, y1, Image.Resampling.NEAREST) > 0
    acc = np.zeros((h, w, 3), dtype=np.float32)
    wsum = np.zeros((h, w, 1), dtype=np.float32)
    lights = {}
    for (wx, wy), pixels in windows.items():
        if wx >= x1 or wx + WIN <= x0 or wy >= y1 or wy + WIN <= y0:
            continue
        share = float(water_small[wy // bm.MASK_SCALE : (wy + WIN) // bm.MASK_SCALE, wx // bm.MASK_SCALE : (wx + WIN) // bm.MASK_SCALE].mean())
        light = float(np.clip((bm.LIGHT_FROM - share) / bm.LIGHT_SPAN, bm.LIGHT_MIN, 1.0))
        lights[(wx, wy)] = light
        ax, bx = max(wx, x0), min(wx + WIN, x1)
        ay, by = max(wy, y0), min(wy + WIN, y1)
        part = weight[ay - wy : by - wy, ax - wx : bx - wx] * light
        acc[ay - y0 : by - y0, ax - x0 : bx - x0] += pixels[ay - wy : by - wy, ax - wx : bx - wx] * part
        wsum[ay - y0 : by - y0, ax - x0 : bx - x0] += part
    is_drawn = wsum[..., 0] > 0
    image = acc / np.maximum(wsum, 1e-6)
    del acc, wsum
    model = image.copy()
    alpha = bm.upsample(state["deep"], x0, y0, x1, y1, Image.Resampling.BILINEAR).astype(np.float32)[..., None] / 255.0
    shore, doubt = bm.shore_alpha(state, x0, y0, x1, y1)
    vote = None
    before = shore
    if shore is not None:
        vote = bm.model_water(image)
        shore = shore * (1.0 - doubt * (1.0 - vote))
        alpha = np.maximum(alpha, shore[..., None])
    alpha = np.where(is_drawn[..., None], alpha, 0.0)
    fill = bm.WATER_COLOUR[None, None, :] + bm.water_texture(h, w, x0, y0)[..., None]
    image = image * (1.0 - alpha) + fill * alpha
    only_water = ~is_drawn & skip_here
    image[only_water] = fill[only_water]
    outside = ~is_drawn & ~skip_here
    image[outside] = bm.BACKGROUND
    return {
        "out": np.clip(np.rint(image), 0, 255).astype(np.uint8),
        "model": np.clip(np.rint(model), 0, 255).astype(np.uint8),
        "alpha": np.where(only_water, 1.0, alpha[..., 0]).astype(np.float32),
        "shore": before,
        "doubt": doubt,
        "vote": vote,
        "drawn": is_drawn,
        "onlyWater": only_water,
        "lights": lights,
    }
