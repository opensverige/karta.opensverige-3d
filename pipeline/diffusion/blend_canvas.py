"""Blend the bands of a large canvas into one map and fill the open water. CPU only.

usage: python diffusion/blend_canvas.py <canvas dir> [--allow-missing]

  <canvas dir>   diffusion/blocks/<name>, holding band-0, band-1, ... from scripts/plan_bands.py

Reads   band-*/block.json and band-*/windows/w_<x>_<y>.png, and the grid shots for the water mask
Writes  redraw.png, redraw-preview.jpg, water-small.png and blend.json in the canvas dir

Works through the canvas in strips so a 600 megapixel map fits in memory. The water mask is made
once for the whole canvas at 1/8 size from the grid shots, so it is the same in every band.
"""
from __future__ import annotations

import glob
import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
from plan_block import MASK_SCALE, ROOT, SHOT, water_cells  # noqa: E402

Image.MAX_IMAGE_PIXELS = None

SHORE_PULL_BACK = 96  # px, 24 m
FEATHER = 24  # px
STRIP = 2048
WATER_COLOUR = np.array([0.0, 78.0, 111.0], dtype=np.float32)  # measured on the test block


def window_weight(win):
    edge = (win - 512) // 2
    ramp = np.linspace(0.0, 1.0, edge + 1, dtype=np.float32)[1:]
    line = np.ones(win, dtype=np.float32)
    line[:edge] = ramp
    line[-edge:] = ramp[::-1]
    return np.maximum(line[:, None] * line[None, :], 1e-3)[:, :, None]


def water_texture(height, width, x0, y0):
    ys = ((np.arange(height, dtype=np.int64) + y0) // 4)[:, None]
    xs = ((np.arange(width, dtype=np.int64) + x0) // 4)[None, :]
    mixed = (xs * 73856093) ^ (ys * 19349663)
    return ((mixed & 255).astype(np.float32) / 255.0 - 0.5) * 5.0


def small_canvas(meta, suffix, mode):
    """The whole canvas at 1/8 size, pasted from the grid shots."""
    cols, rows, col, row = meta["cols"], meta["rows"], meta["col"], meta["row"]
    cell = SHOT // MASK_SCALE
    out = Image.new(mode, (cols * cell, rows * cell))
    grid_dir = os.path.join(ROOT, "renderer", "output", "grid")
    for r in range(rows):
        for c in range(cols):
            shot = Image.open(os.path.join(grid_dir, f"shot_{col + c}_{row + rows - 1 - r}-{suffix}.png")).convert(mode)
            out.paste(shot.resize((cell, cell), Image.Resampling.BOX), (c * cell, r * cell))
    return out


def main():
    args = [value for value in sys.argv[1:] if not value.startswith("--")]
    allow_missing = "--allow-missing" in sys.argv
    if not args:
        raise SystemExit("usage: blend_canvas.py <canvas dir> [--allow-missing]")
    canvas_dir = args[0]
    bands = []
    for path in sorted(glob.glob(os.path.join(canvas_dir, "band-*", "block.json"))):
        block = json.load(open(path, encoding="utf-8"))
        block["dir"] = os.path.dirname(path)
        bands.append(block)
    if not bands:
        raise SystemExit("no bands found")
    meta = bands[0]
    width, height, win = meta["canvasWidth"], meta["canvasHeight"], meta["window"]
    covered = sorted((band["offset"]["y"], band["offset"]["y"] + band["height"]) for band in bands)
    if covered[0][0] != 0 or covered[-1][1] != height or any(a[1] < b[0] for a, b in zip(covered, covered[1:])):
        if not allow_missing:
            raise SystemExit(f"bands do not cover the canvas: {covered}")

    windows, missing, water_windows = [], [], 0
    for band in bands:
        water_windows += len(band["waterWindows"])
        for entry in band["windows"]:
            path = os.path.join(band["dir"], "windows", f"w_{entry['x']}_{entry['y']}.png")
            place = (entry["x"] + band["offset"]["x"], entry["y"] + band["offset"]["y"])
            if os.path.exists(path):
                windows.append((place[0], place[1], path))
            else:
                missing.append(f"{place[0]},{place[1]}")
    if missing and not allow_missing:
        raise SystemExit(f"{len(missing)} windows are not drawn yet: " + " ".join(missing[:12]))
    print(f"canvas {width}x{height} bands {len(bands)} windows {len(windows)} missing {len(missing)}", flush=True)

    # one water mask for the whole canvas
    water, level = water_cells(np.asarray(small_canvas(meta, "color", "RGB")), np.asarray(small_canvas(meta, "height", "L")))
    mask_small = Image.fromarray((water * 255).astype(np.uint8), "L")
    mask_small.save(os.path.join(canvas_dir, "water-small.png"))
    pull = SHORE_PULL_BACK // MASK_SCALE
    deep_small = mask_small.filter(ImageFilter.MinFilter(2 * pull + 1)).filter(ImageFilter.GaussianBlur(FEATHER / MASK_SCALE))
    alpha_full = np.asarray(deep_small.resize((width, height), Image.Resampling.BILINEAR))
    print(f"water level {level} m, water share {water.mean():.3f}", flush=True)

    out = np.zeros((height, width, 3), dtype=np.uint8)
    weight = window_weight(win)
    x0 = int(round(meta["col"] * SHOT))
    y0 = -int(round((meta["row"] + meta["rows"]) * SHOT))
    uncovered = 0
    for top in range(0, height, STRIP):
        bottom = min(top + STRIP, height)
        acc = np.zeros((bottom - top, width, 3), dtype=np.float32)
        wsum = np.zeros((bottom - top, width, 1), dtype=np.float32)
        for wx, wy, path in windows:
            if wy + win <= top or wy >= bottom:
                continue
            pixels = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)
            a, b = max(wy, top), min(wy + win, bottom)
            acc[a - top : b - top, wx : wx + win] += pixels[a - wy : b - wy] * weight[a - wy : b - wy]
            wsum[a - top : b - top, wx : wx + win] += weight[a - wy : b - wy]
        drawn = wsum[..., 0] > 0
        uncovered += int((~drawn).sum())
        image = acc / np.maximum(wsum, 1e-6)
        alpha = alpha_full[top:bottom].astype(np.float32)[..., None] / 255.0
        alpha = np.where(drawn[..., None], alpha, 1.0)  # what no window covers is water
        fill = WATER_COLOUR[None, None, :] + water_texture(bottom - top, width, x0, y0 + top)[..., None]
        image = image * (1.0 - alpha) + fill * alpha
        out[top:bottom] = np.clip(np.rint(image), 0, 255).astype(np.uint8)
        print(f"strip {top}-{bottom}", flush=True)
    result = Image.fromarray(out, "RGB")
    out_path = os.path.join(canvas_dir, "redraw.png")
    result.save(out_path, compress_level=3)
    preview = result.copy()
    preview.thumbnail((3072, 3072), Image.Resampling.LANCZOS)
    preview.save(os.path.join(canvas_dir, "redraw-preview.jpg"), quality=88)
    report = {
        "width": width,
        "height": height,
        "windowsDrawn": len(windows),
        "windowsMissing": missing,
        "waterWindows": water_windows,
        "waterLevelMeters": level,
        "waterShare": round(float(water.mean()), 4),
        "uncoveredFilled": round(uncovered / (width * height), 4),
    }
    with open(os.path.join(canvas_dir, "blend.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=1)
    print(f"wrote {out_path} {width}x{height} {os.path.getsize(out_path)}", flush=True)
    print(json.dumps({key: value for key, value in report.items() if key != "windowsMissing"}), flush=True)


if __name__ == "__main__":
    main()
