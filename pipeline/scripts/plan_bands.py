"""Cut a large canvas of grid shots into bands, one band per card.

usage: python scripts/plan_bands.py <name> <col> <row> <cols> <rows> <rows per band> <band>

  <rows per band>   window rows in each band from the top, for example 8,8,8,3
  <band>            which band to write, counted from 0; "info" only prints the layout

The canvas is cols x rows shots. Redraw windows lie on one grid for the whole canvas (1024 px on a
768 px step), so windows of neighbouring bands overlap like windows inside a band do.
A band can be planned as soon as the shots it covers are rendered.

Writes diffusion/blocks/<name>/band-<k>/ with color.png, height.png, water.png and block.json,
the same layout diffusion/run_block.py reads. block.json also holds "offset", the place of the
band in the canvas, which diffusion/blend_canvas.py uses.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plan_block import MPP, ROOT, SHOT, STEP, WATER_WINDOW_SHARE, WIN, origins, water_mask  # noqa: E402

Image.MAX_IMAGE_PIXELS = None


def layout(cols, rows, per_band):
    width, height = cols * SHOT, rows * SHOT
    xs, ys = origins(width), origins(height)
    if sum(per_band) != len(ys):
        raise SystemExit(f"rows per band must add up to {len(ys)} window rows")
    bands, start = [], 0
    for count in per_band:
        band_ys = ys[start : start + count]
        bands.append({"ys": band_ys, "y0": band_ys[0], "y1": band_ys[-1] + WIN})
        start += count
    return width, height, xs, ys, bands


def main():
    if len(sys.argv) != 8:
        raise SystemExit("usage: plan_bands.py <name> <col> <row> <cols> <rows> <rows per band> <band|info>")
    name = sys.argv[1]
    col, row, cols, rows = (int(value) for value in sys.argv[2:6])
    per_band = [int(value) for value in sys.argv[6].split(",")]
    width, height, xs, ys, bands = layout(cols, rows, per_band)
    if sys.argv[7] == "info":
        print(f"canvas {width}x{height} window columns {len(xs)} window rows {len(ys)}")
        for index, band in enumerate(bands):
            first, last = band["y0"] // SHOT, (band["y1"] - 1) // SHOT
            print(
                f"band {index}: canvas rows {band['y0']}-{band['y1']} window rows {len(band['ys'])} "
                f"windows {len(band['ys']) * len(xs)} needs shot rows {row + rows - 1 - first} down to {row + rows - 1 - last}"
            )
        return
    index = int(sys.argv[7])
    band = bands[index]
    y0, y1 = band["y0"], band["y1"]
    grid_dir = os.path.join(ROOT, "renderer", "output", "grid")
    out_dir = os.path.join(ROOT, "diffusion", "blocks", name, f"band-{index}")
    os.makedirs(out_dir, exist_ok=True)
    color = Image.new("RGB", (width, y1 - y0))
    height_img = Image.new("L", (width, y1 - y0))
    for shot_row in range(y0 // SHOT, (y1 - 1) // SHOT + 1):  # 0 is the top row of the canvas
        grid_row = row + rows - 1 - shot_row
        for c in range(cols):
            shot = f"shot_{col + c}_{grid_row}"
            meta_path = os.path.join(grid_dir, shot + ".json")
            if not os.path.exists(meta_path):
                raise SystemExit(f"{shot} is not rendered yet")
            if not json.load(open(meta_path, encoding="utf-8")).get("loaded"):
                raise SystemExit(f"{shot} has unfinished tiles")
            place = (c * SHOT, shot_row * SHOT - y0)
            color.paste(Image.open(os.path.join(grid_dir, shot + "-color.png")).convert("RGB"), place)
            height_img.paste(Image.open(os.path.join(grid_dir, shot + "-height.png")).convert("L"), place)
    color.save(os.path.join(out_dir, "color.png"), compress_level=6)
    height_img.save(os.path.join(out_dir, "height.png"))
    mask, level = water_mask(color, height_img)
    mask.save(os.path.join(out_dir, "water.png"))
    water = np.asarray(mask, dtype=np.float32) / 255.0
    draw, skip = [], []
    for gy in band["ys"]:
        for x in xs:
            y = gy - y0
            share = float(water[y : y + WIN, x : x + WIN].mean())
            entry = {"x": x, "y": y, "water": round(share, 3)}
            (skip if share >= WATER_WINDOW_SHARE else draw).append(entry)
    size_m = SHOT * MPP
    block = {
        "name": f"{name}-band-{index}",
        "canvas": name,
        "grid": "stockholm-grid-1",
        "col": col,
        "row": row,
        "cols": cols,
        "rows": rows,
        "canvasWidth": width,
        "canvasHeight": height,
        "offset": {"x": 0, "y": y0},
        "width": width,
        "height": y1 - y0,
        "metersPerPixel": MPP,
        "imagePlaneMeters": {
            "xMin": col * size_m,
            "xMax": (col + cols) * size_m,
            "yMin": (row + rows) * size_m - y1 * MPP,
            "yMax": (row + rows) * size_m - y0 * MPP,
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
    size = os.path.getsize(os.path.join(out_dir, "color.png"))
    print(
        f"band {index} {width}x{y1 - y0} at y {y0} colour {size // 1048576} MB water level {level} "
        f"water share {block['waterShare']:.3f} windows to draw {len(draw)} water windows {len(skip)}"
    )


if __name__ == "__main__":
    main()
