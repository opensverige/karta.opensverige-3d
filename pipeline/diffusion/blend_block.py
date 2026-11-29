"""Blend the drawn windows of a block into one picture and fill the open water. CPU only.

usage: python diffusion/blend_block.py <block dir> [--allow-missing]

Reads   block.json, water.png and windows/w_<x>_<y>.png
Writes  redraw.png, redraw-preview.jpg and blend.json

Windows overlap by a quarter. Each has full weight across its middle 512 px and ramps to zero at
its edge. Open water (the water mask, pulled back 24 m from every shore, boat and quay) is
painted with one water colour taken from the water the model drew near the shores, so the tone
is the same in every window. Windows that were not drawn because they are all water get the
same fill.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

Image.MAX_IMAGE_PIXELS = None

SHORE_PULL_BACK = 96  # px, 24 m
FEATHER = 24  # px blur on the edge of the fill


def window_weight(win):
    edge = (win - 512) // 2
    ramp = np.linspace(0.0, 1.0, edge + 1, dtype=np.float32)[1:]
    line = np.ones(win, dtype=np.float32)
    line[:edge] = ramp
    line[-edge:] = ramp[::-1]
    return np.maximum(line[:, None] * line[None, :], 1e-3)[:, :, None]


def water_texture(height, width, x0, y0):
    """A faint 4 px dither that depends only on the place on the map, so blocks join."""
    ys = ((np.arange(height, dtype=np.int64) + y0) // 4)[:, None]
    xs = ((np.arange(width, dtype=np.int64) + x0) // 4)[None, :]
    mixed = (xs * 73856093) ^ (ys * 19349663)
    return ((mixed & 255).astype(np.float32) / 255.0 - 0.5) * 5.0


def main():
    args = [value for value in sys.argv[1:] if not value.startswith("--")]
    allow_missing = "--allow-missing" in sys.argv
    if not args:
        raise SystemExit("usage: blend_block.py <block dir> [--allow-missing]")
    block_dir = args[0]
    block = json.load(open(os.path.join(block_dir, "block.json"), encoding="utf-8"))
    width, height, win = block["width"], block["height"], block["window"]
    weight = window_weight(win)
    acc = np.zeros((height, width, 3), dtype=np.float32)
    wsum = np.zeros((height, width, 1), dtype=np.float32)
    missing = []
    for entry in block["windows"]:
        x, y = entry["x"], entry["y"]
        path = os.path.join(block_dir, "windows", f"w_{x}_{y}.png")
        if not os.path.exists(path):
            missing.append(f"{x},{y}")
            continue
        pixels = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)
        acc[y : y + win, x : x + win] += pixels * weight
        wsum[y : y + win, x : x + win] += weight
    if missing and not allow_missing:
        raise SystemExit(f"{len(missing)} windows are not drawn yet: " + " ".join(missing[:12]))
    drawn = wsum[..., 0] > 0
    image = acc / np.maximum(wsum, 1e-6)
    del acc

    mask = Image.open(os.path.join(block_dir, "water.png")).convert("L")
    water = np.asarray(mask) > 127
    # open water: pulled back from every shore, boat and quay
    deep = np.asarray(mask.filter(ImageFilter.MinFilter(9)).resize((width // 8, height // 8), Image.Resampling.BOX)) > 250
    deep_small = Image.fromarray((deep * 255).astype(np.uint8), "L").filter(ImageFilter.MinFilter(2 * (SHORE_PULL_BACK // 8) + 1))
    deep_full = deep_small.resize((width, height), Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(FEATHER))
    alpha = np.asarray(deep_full, dtype=np.float32)[..., None] / 255.0

    # the fill colour: the water the model drew, between the shore band and the open water
    sample = water & drawn & (alpha[..., 0] > 0.5)
    if sample.sum() < 10000:
        sample = water & drawn
    if sample.sum() >= 1000:
        colour = np.median(image[sample][::7], axis=0)
    else:
        colour = np.array([2.0, 67.0, 102.0], dtype=np.float32)
    x0 = int(round(block["imagePlaneMeters"]["xMin"] / block["metersPerPixel"]))
    y0 = -int(round(block["imagePlaneMeters"]["yMax"] / block["metersPerPixel"]))
    fill = colour[None, None, :] + water_texture(height, width, x0, y0)[..., None]

    # everything no window covers is water by construction
    alpha = np.where(drawn[..., None], alpha, 1.0)
    image = image * (1.0 - alpha) + fill * alpha
    out = Image.fromarray(np.clip(np.rint(image), 0, 255).astype(np.uint8), "RGB")
    out_path = os.path.join(block_dir, "redraw.png")
    out.save(out_path)
    preview = out.copy()
    preview.thumbnail((2560, 2560), Image.Resampling.LANCZOS)
    preview.save(os.path.join(block_dir, "redraw-preview.jpg"), quality=88)
    report = {
        "windowsDrawn": len(block["windows"]) - len(missing),
        "windowsMissing": missing,
        "waterWindows": len(block["waterWindows"]),
        "waterColour": [round(float(value), 1) for value in colour],
        "filledShare": round(float((alpha[..., 0] > 0.5).mean()), 4),
        "uncoveredFilled": round(float((~drawn).mean()), 4),
    }
    with open(os.path.join(block_dir, "blend.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=1)
    print(f"wrote {out_path} {width}x{height} {os.path.getsize(out_path)}", flush=True)
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
