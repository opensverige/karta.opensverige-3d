"""Shared by the E1 scripts: the test canvas, its colour image, the blend of nine windows.

The canvas is 3 x 3 windows of the north-up map (1024 px on a 768 px step, 2560 x 2560 px) in
region-0--1: Norrmalm around Sveavägen and Adolf Fredriks kyrka, no water. Its windows lie on the
map's own window grid, so they are the same nine windows the map has there.

Reads the region's color.png. Writes only under docs/forskning-5x/e1/.
"""
from __future__ import annotations

import os
import subprocess
import sys

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
DATA = os.path.join(HERE, "data")
MAP = "stockholm-norr"
REGION = "region-0--1"
REGION_DIR = os.path.join(ROOT, "diffusion", "blocks", MAP, REGION)
REGION_X, REGION_Y = 0, 768  # the canvas corner inside the region's color.png
MAP_X, MAP_Y = 69632 + REGION_X, 31744 + REGION_Y  # the same corner in the map's canvas (region offset on 11 Nov)
WIN, STEP = 1024, 768
COLS = ROWS = 3
SIZE = STEP * (COLS - 1) + WIN
ORIGINS = [(STEP * i, STEP * j) for j in range(ROWS) for i in range(COLS)]


def colour_canvas():
    """The colour image of the canvas, cut from the region once and kept in data/colour.png."""
    path = os.path.join(DATA, "colour.png")
    if not os.path.exists(path):
        os.makedirs(DATA, exist_ok=True)
        region = Image.open(os.path.join(REGION_DIR, "color.png")).convert("RGB")
        region.crop((REGION_X, REGION_Y, REGION_X + SIZE, REGION_Y + SIZE)).save(path)
    image = Image.open(path).convert("RGB")
    if image.size != (SIZE, SIZE):
        raise SystemExit(f"{path} is {image.size}")
    return image


def window_weight():
    """The weight of a window in the map's blend, taken from diffusion/blend_map.py itself."""
    sys.path.insert(0, os.path.join(ROOT, "diffusion"))
    import blend_map

    weight = blend_map.window_weight()
    if weight.shape != (WIN, WIN, 1):
        raise SystemExit(f"blend_map.window_weight() is {weight.shape}")
    return weight


def load_windows(folder):
    """The nine windows of a run as float32 arrays, keyed by their corner in the canvas."""
    return {
        (x, y): np.asarray(Image.open(os.path.join(folder, f"w_{x}_{y}.png")).convert("RGB"), dtype=np.float32)
        for x, y in ORIGINS
    }


def blend(windows):
    """Nine windows into one canvas, the way blend_chunk() of blend_map.py does it on land."""
    weight = window_weight()
    acc = np.zeros((SIZE, SIZE, 3), dtype=np.float32)
    wsum = np.zeros((SIZE, SIZE, 1), dtype=np.float32)
    for (x, y), pixels in windows.items():
        acc[y : y + WIN, x : x + WIN] += pixels * weight
        wsum[y : y + WIN, x : x + WIN] += weight
    return np.clip(np.rint(acc / np.maximum(wsum, 1e-6)), 0, 255).astype(np.uint8)


def gpu_must_be_free(limit_mib=3000):
    """Stop when something else is using the card: a game, or the other session drawing."""
    used, load = (
        int(v)
        for v in subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip().split(",")
    )
    print(f"gpu before the run: {used} MiB in use, {load}% busy", flush=True)
    if used > limit_mib or load > 60:
        raise SystemExit("the card is in use; not starting")
