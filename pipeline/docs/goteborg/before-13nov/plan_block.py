"""Put grid shots together into one block, find the open water, and list the redraw windows.

usage: python scripts/plan_block.py <name> <col> <row> <cols> <rows>

Reads   renderer/output/grid/shot_<c>_<r>-color.png and -height.png
Writes  diffusion/blocks/<name>/color.png      the colour canvas, shots side by side
        diffusion/blocks/<name>/height.png     metres above the ellipsoid, one grey level per metre
        diffusion/blocks/<name>/water.png      255 where the canvas is water
        diffusion/blocks/<name>/block.json     grid position, windows to draw, windows that are water
        diffusion/blocks/<name>/plan-preview.jpg

Water is what is dark blue in the colour canvas, lies at the water level, and is part of a body
at least 40 m across. A window that is almost all water is not sent to the model: on such
windows the model paints forests and streets. Those windows are filled with a water colour when
the block is blended.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

Image.MAX_IMAGE_PIXELS = None

ROOT = os.environ.get("SIMCITY_ROOT", r"C:\Users\<user>\Documents\SimCIty-AIkarta")
SHOT = 2048
MPP = 0.25
WIN = 1024
STEP = 768
WATER_WINDOW_SHARE = 0.92  # at or above this share of water a window is not drawn
MASK_SCALE = 8  # the mask is worked out at 1/8 size: one cell is 2 m


def origins(length):
    points = list(range(0, max(length - WIN, 0) + 1, STEP))
    last = max(length - WIN, 0)
    if points[-1] != last:
        points.append(last)
    return points


def pool(mask, size, grow):
    plane = mask.float()[None, None]
    pad = size // 2
    if grow:
        return F.max_pool2d(plane, size, stride=1, padding=pad)[0, 0] > 0.5
    return (-F.max_pool2d(-plane, size, stride=1, padding=pad))[0, 0] > 0.5


def water_cells(rgb_small, height_small):
    """Water as a boolean array at 1/8 size, from colour and height already at that size."""
    rgb = torch.from_numpy(np.ascontiguousarray(rgb_small, dtype=np.float32))
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    dark_blue = (blue > red + 6) & (blue > green - 4) & ((red + green + blue) / 3 < 95)
    low = np.asarray(height_small, dtype=np.float32)
    # the water level is the most common height among the dark blue cells
    values = low[dark_blue.numpy()]
    if values.size == 0:
        return np.zeros(low.shape, dtype=bool), None
    level = float(np.bincount(values.round().astype(np.int64)).argmax())
    at_level = torch.from_numpy(np.abs(low - level) <= 4.0)
    water = dark_blue & at_level
    water = pool(pool(water, 3, True), 3, False)  # close pinholes
    body = pool(pool(water, 21, False), 21, True)  # keep bodies at least about 40 m across
    water = water & pool(body, 9, True)
    return water.numpy(), level


def water_mask(color, height):
    small = color.resize((color.width // MASK_SCALE, color.height // MASK_SCALE), Image.Resampling.BOX)
    low = height.resize((height.width // MASK_SCALE, height.height // MASK_SCALE), Image.Resampling.BOX)
    water, level = water_cells(np.asarray(small), np.asarray(low))
    mask = Image.fromarray((water * 255).astype(np.uint8), "L")
    return mask.resize(color.size, Image.Resampling.NEAREST), level


def main():
    if len(sys.argv) != 6:
        raise SystemExit("usage: plan_block.py <name> <col> <row> <cols> <rows>")
    name = sys.argv[1]
    col, row, cols, rows = (int(value) for value in sys.argv[2:6])
    # SIMCITY_GRID_DIR points at the shots of another grid (renderer/output/grid-north)
    grid_dir = os.environ.get("SIMCITY_GRID_DIR") or os.path.join(ROOT, "renderer", "output", "grid")
    out_dir = os.path.join(ROOT, "diffusion", "blocks", name)
    os.makedirs(out_dir, exist_ok=True)
    width, height_px = cols * SHOT, rows * SHOT
    color = Image.new("RGB", (width, height_px))
    height = Image.new("L", (width, height_px))
    not_loaded = []
    for r in range(rows):
        for c in range(cols):
            shot = f"shot_{col + c}_{row + r}"
            meta = json.load(open(os.path.join(grid_dir, shot + ".json"), encoding="utf-8"))
            if not meta.get("loaded"):
                not_loaded.append(shot)
            # row grows up the picture, so the highest row is at the top of the canvas
            x, y = c * SHOT, (rows - 1 - r) * SHOT
            color.paste(Image.open(os.path.join(grid_dir, shot + "-color.png")).convert("RGB"), (x, y))
            height.paste(Image.open(os.path.join(grid_dir, shot + "-height.png")).convert("L"), (x, y))
    if not_loaded:
        raise SystemExit("shots with unfinished tiles: " + " ".join(not_loaded))
    color.save(os.path.join(out_dir, "color.png"))
    height.save(os.path.join(out_dir, "height.png"))
    mask, level = water_mask(color, height)
    mask.save(os.path.join(out_dir, "water.png"))
    water = np.asarray(mask, dtype=np.float32) / 255.0

    draw, skip = [], []
    for y in origins(height_px):
        for x in origins(width):
            share = float(water[y : y + WIN, x : x + WIN].mean())
            entry = {"x": x, "y": y, "water": round(share, 3)}
            (skip if share >= WATER_WINDOW_SHARE else draw).append(entry)
    size_m = SHOT * MPP
    block = {
        "name": name,
        "grid": "stockholm-grid-1",
        "col": col,
        "row": row,
        "cols": cols,
        "rows": rows,
        "width": width,
        "height": height_px,
        "metersPerPixel": MPP,
        "imagePlaneMeters": {
            "xMin": col * size_m,
            "xMax": (col + cols) * size_m,
            "yMin": row * size_m,
            "yMax": (row + rows) * size_m,
        },
        "window": WIN,
        "step": STEP,
        "waterLevelMeters": level,
        "waterShare": round(float(water.mean()), 4),
        "waterWindowShare": WATER_WINDOW_SHARE,
        "windows": draw,
        "waterWindows": skip,
    }
    with open(os.path.join(out_dir, "block.json"), "w", encoding="utf-8") as handle:
        json.dump(block, handle, indent=1)

    # preview: colour canvas with the water mask tinted and the skipped windows outlined
    scale = 2048 / width
    preview = color.resize((2048, int(height_px * scale)), Image.Resampling.BOX)
    tint = Image.new("RGB", preview.size, (255, 0, 200))
    alpha = mask.resize(preview.size, Image.Resampling.BOX).point(lambda value: int(value * 0.35))
    preview = Image.composite(tint, preview, alpha)
    from PIL import ImageDraw

    pen = ImageDraw.Draw(preview)
    for entry in skip:
        x0, y0 = entry["x"] * scale, entry["y"] * scale
        pen.rectangle((x0 + 3, y0 + 3, x0 + WIN * scale - 3, y0 + WIN * scale - 3), outline=(255, 255, 0), width=3)
    preview.save(os.path.join(out_dir, "plan-preview.jpg"), quality=86)
    print(
        f"block {name} {width}x{height_px} water level {level} m water share {block['waterShare']:.3f} "
        f"windows to draw {len(draw)} water windows {len(skip)}"
    )


if __name__ == "__main__":
    main()
