"""Redraw a 2 x 2 group of windows from an open-data colour render on the local card, with the
Stockholm north map's recipe (diffusion/run_block.py, start noise from the seed as the Stockholm
maps were drawn), and put it beside the Google-based colour and the drawn map at the same place.

usage: python rita_och_jamfor.py <x0> <y0> <open colour png> <name> [--no-google]
       x0, y0: canvas pixels of the group's first window; the render covers 1792 x 1792 px from there
"""
from __future__ import annotations

import glob
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "diffusion"))
Image.MAX_IMAGE_PIXELS = None
WIN, STEP, SIZE = 1024, 768, 1792
OFFS = [(0, 0), (STEP, 0), (0, STEP), (STEP, STEP)]


def feather():
    ramp = np.minimum(np.arange(WIN) + 1, np.arange(WIN)[::-1] + 1).astype(np.float32)
    ramp = np.minimum(ramp / 128.0, 1.0)
    return np.outer(ramp, ramp)[..., None]


def blend(windows):
    acc = np.zeros((SIZE, SIZE, 3), np.float32)
    wsum = np.zeros((SIZE, SIZE, 1), np.float32)
    f = feather()
    for (dx, dy), image in zip(OFFS, windows):
        acc[dy:dy + WIN, dx:dx + WIN] += np.asarray(image, np.float32) * f
        wsum[dy:dy + WIN, dx:dx + WIN] += f
    return Image.fromarray(np.clip(acc / np.maximum(wsum, 1e-6), 0, 255).astype(np.uint8))


def google_side(x0, y0):
    """The Google-based colour and the drawn windows of the Stockholm north map at the same place."""
    for path in glob.glob(os.path.join(ROOT, "diffusion", "blocks", "stockholm-norr", "region-*", "block.json")):
        b = json.load(open(path))
        ox, oy = b["offset"]["x"], b["offset"]["y"]
        if ox <= x0 and oy <= y0 and x0 + SIZE <= ox + b["width"] and y0 + SIZE <= oy + b["height"]:
            folder = os.path.dirname(path)
            colour = Image.open(os.path.join(folder, "color.png")).convert("RGB").crop((x0 - ox, y0 - oy, x0 - ox + SIZE, y0 - oy + SIZE))
            drawn = [Image.open(os.path.join(folder, "windows", f"w_{x0 - ox + dx}_{y0 - oy + dy}.png")).convert("RGB") for dx, dy in OFFS]
            return colour, blend(drawn)
    return None, None


def label(image, text):
    out = image.copy()
    d = ImageDraw.Draw(out)
    try:
        font = ImageFont.truetype("arial.ttf", 44)
    except OSError:
        font = ImageFont.load_default()
    d.rectangle([0, 0, 40 + 24 * len(text), 64], fill=(255, 255, 255))
    d.text((16, 8), text, fill=(0, 0, 0), font=font)
    return out


def main():
    x0, y0 = int(sys.argv[1]), int(sys.argv[2])
    source = Image.open(sys.argv[3]).convert("RGB")
    name = sys.argv[4]
    out_dir = os.path.join(HERE, "resultat")
    os.makedirs(out_dir, exist_ok=True)
    import run_block
    import torch
    import time

    pipe = run_block.load_pipe(local_only=True, model=os.environ.get("SIMCITY_MODEL"))
    started = time.time()
    drawn = []
    for dx, dy in OFFS:
        tile = source.crop((dx, dy, dx + WIN, dy + WIN))
        drawn.append(run_block.draw_window(pipe, tile, WIN, True, None))
        print(f"window {len(drawn)}/4 {time.time() - started:.0f}s", flush=True)
    new = blend(drawn)
    new.save(os.path.join(out_dir, f"{name}-oppen-ritad.png"))
    panels = [label(source, "Öppen data: färg"), label(new, "Öppen data: ritad")]
    if "--no-google" not in sys.argv:
        colour, old = google_side(x0, y0)
        if colour is not None:
            panels = [label(colour, "Google: färg"), label(old, "Google: ritad (kartan i dag)")] + panels
    half = [p.resize((SIZE // 2, SIZE // 2), Image.Resampling.LANCZOS) for p in panels]
    cols = 2
    rows = (len(half) + 1) // 2
    sheet = Image.new("RGB", (cols * SIZE // 2 + 8, rows * SIZE // 2 + 8 * (rows - 1)), (255, 255, 255))
    for i, p in enumerate(half):
        sheet.paste(p, ((i % 2) * (SIZE // 2 + 8), (i // 2) * (SIZE // 2 + 8)))
    sheet.save(os.path.join(out_dir, f"{name}-jamforelse.jpg"), quality=90)
    print("saved", name, f"{(time.time() - started) / 4:.0f}s per window", flush=True)


if __name__ == "__main__":
    main()
