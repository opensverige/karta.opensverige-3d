"""Malmö: what lies as small "land" inside the blend's sea mask, to tell seaweed from piers and islets.

usage: python docs/malmo/sea_holes.py            (writes docs/malmo/sea-holes.json and a sheet of pictures)

The trial blend of Västra hamnen (13 Nov 13:03) showed patches of seaweed in the shallows drawn as green
islets: they are darker and greener than the sea, so the mask leaves them out. This lists every group of
cells that is not water in diffusion/blocks/malmo-norr/water-small.png and is cut off from the mainland
(smaller than 1 km2), with its size, its height over the water around it and its colour, and puts the
largest on a sheet (colour image, mask edge in red) for the eye.

The 1/8 colour and height maps of the canvas are made here from the shots and kept in
docs/malmo/small-colour.png and small-height.png.
"""
import json
import os
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "diffusion"))
from mapgrid import Layout, SHOT  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
MAP_DIR = os.path.join(ROOT, "diffusion", "blocks", "malmo-norr")
SHOTS = os.path.join(ROOT, "renderer", "boundary", "malmo", "malmo-shots-north.json")
OUT = os.path.join(ROOT, "docs", "malmo")
SCALE = 8
CELL = SHOT // SCALE


def small(job):
    grid_dir, col, row = job
    colour = Image.open(os.path.join(grid_dir, f"shot_{col}_{row}-color.png")).convert("RGB").resize((CELL, CELL), Image.Resampling.BOX)
    height = Image.open(os.path.join(grid_dir, f"shot_{col}_{row}-height.png")).convert("L").resize((CELL, CELL), Image.Resampling.BOX)
    return col, row, colour.tobytes(), height.tobytes()


def small_maps(layout):
    colour_path, height_path = os.path.join(OUT, "small-colour.png"), os.path.join(OUT, "small-height.png")
    if os.path.exists(colour_path) and os.path.exists(height_path):
        return Image.open(colour_path), Image.open(height_path)
    size = (layout.width // SCALE, layout.height // SCALE)
    colour, height = Image.new("RGB", size), Image.new("L", size)
    jobs = [(layout.grid_dir, col, row) for col, row in sorted(layout.shots)]
    with Pool(6) as pool:
        for col, row, colour_bytes, height_bytes in pool.imap_unordered(small, jobs, chunksize=4):
            x, y = layout.shot_origin(col, row)
            colour.paste(Image.frombytes("RGB", (CELL, CELL), colour_bytes), (x // SCALE, y // SCALE))
            height.paste(Image.frombytes("L", (CELL, CELL), height_bytes), (x // SCALE, y // SCALE))
    colour.save(colour_path, compress_level=3)
    height.save(height_path, compress_level=3)
    return colour, height


def main():
    from blend_map import groups, spread

    layout = Layout(SHOTS)
    colour_small, height_small = small_maps(layout)
    rgb = np.asarray(colour_small, dtype=np.float32)
    high = np.asarray(height_small, dtype=np.float32)
    water = np.asarray(Image.open(os.path.join(MAP_DIR, "water-small.png")).convert("L")) > 127
    level = np.asarray(Image.open(os.path.join(MAP_DIR, "level-small.png")), dtype=np.float32)
    covered = high > 0
    # the water's level carried outwards, so every hole knows the level of the water around it
    around = level.copy()
    for _ in range(40):
        grown = np.asarray(Image.fromarray(around.astype(np.uint8), "L").filter(__import__("PIL.ImageFilter", fromlist=["MaxFilter"]).MaxFilter(5)), dtype=np.float32)
        around = np.where(around > 0, around, grown)
    land = covered & ~water
    # only land near water matters: within 600 m of it
    near = spread(water, 301, True)
    found = []
    for rows, cols in groups(land & near):
        if rows.size > 250000:  # 1 km2: the mainland
            continue
        y0, y1, x0, x1 = int(rows.min()), int(rows.max()) + 1, int(cols.min()), int(cols.max()) + 1
        # cut off from the mainland: no cell of the group may lie at the edge of the 600 m band
        edge = ~near[np.clip(rows - 1, 0, None), cols] | ~near[np.clip(rows + 1, None, land.shape[0] - 1), cols] | ~near[rows, np.clip(cols - 1, 0, None)] | ~near[rows, np.clip(cols + 1, None, land.shape[1] - 1)]
        if edge.any():
            continue
        r, g, b = rgb[rows, cols, 0], rgb[rows, cols, 1], rgb[rows, cols, 2]
        over = high[rows, cols] - around[rows, cols]
        found.append({
            "cells": int(rows.size), "box": [x0, y0, x1, y1],
            "canvas": [int(cols.mean()) * SCALE, int(rows.mean()) * SCALE],
            "over": [round(float(np.percentile(over, q)), 1) for q in (10, 50, 90, 100)],
            "rgb": [round(float(r.mean())), round(float(g.mean())), round(float(b.mean()))],
            "grey": round(float((r + g + b).mean() / 3)),
            "std": round(float(((r + g + b) / 3).std()), 1),
        })
    found.sort(key=lambda entry: -entry["cells"])
    with open(os.path.join(OUT, "sea-holes.json"), "w", encoding="utf-8") as handle:
        json.dump(found, handle, indent=0)
    print(len(found), "groups of land inside the water; cells in all", sum(entry["cells"] for entry in found))
    for entry in found[:60]:
        print(entry)
    # a sheet of the 48 largest: the colour image at 1/8 with the mask's edge in red
    edge = water & ~spread(water, 3, False)
    tiles = []
    for index, entry in enumerate(found[:48]):
        x0, y0, x1, y1 = entry["box"]
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        half = max(64, (max(x1 - x0, y1 - y0) * 3) // 4)
        box = (max(cx - half, 0), max(cy - half, 0), min(cx + half, rgb.shape[1]), min(cy + half, rgb.shape[0]))
        part = np.asarray(colour_small.crop(box)).copy()
        part[edge[box[1] : box[3], box[0] : box[2]]] = (255, 0, 0)
        tile = Image.fromarray(part).resize((256, 256), Image.Resampling.LANCZOS)
        ImageDraw.Draw(tile).text((4, 4), f"{index}: {entry['cells']} c, over {entry['over'][1]}/{entry['over'][2]} m, {entry['rgb']}", fill=(255, 255, 0))
        tiles.append(tile)
    if tiles:
        per_row = 8
        sheet = Image.new("RGB", (per_row * 256, ((len(tiles) + per_row - 1) // per_row) * 256))
        for index, tile in enumerate(tiles):
            sheet.paste(tile, ((index % per_row) * 256, (index // per_row) * 256))
        sheet.save(os.path.join(OUT, "sea-holes.jpg"), quality=88)
        print("sheet written")


if __name__ == "__main__":
    main()
