"""Malmö: close the holes in the blend's sea mask that are seaweed, rippled shallows or bumps in Google's sea.

usage: python docs/malmo/fill_sea_holes.py            (lists what would be closed and writes two sheets)
       python docs/malmo/fill_sea_holes.py --apply    (writes the mask files; the old ones are kept beside them)

Why: the trial blend of Västra hamnen (13 Nov 13:03) had a row of green "islets" in the sea north of
Daniaparken. They are seaweed on a sunken reef: at the water's level, darker and greener than the sea, so the
mask left them out, the model drew them as land and the fill went around them. docs/malmo/sea_holes.py lists
every group of land cut off inside the mask (153 groups, 2 ha in all); the sheet docs/malmo/sea-holes.jpg was
looked at group by group. Closed here are the groups with nothing over 2 m above the water around them and
- the sea's own dark blue (bumps in Google's coarse surface far out), or
- greener than red by 4 or more of 255 (weed and the teal shallows; every jetty, islet, pontoon and stone
  bank on the sheet is grey, sand or brown: red at least as high as green), or
- dark and smooth (two patches of red-brown weed in open water).
Everything else stays land: the islet with the beacon, the curved jetty at Ribersborg, pontoons, pier ends.

With --apply: water-small.png gets the closed groups, and level-small.png and deep-small.png are made again
from it exactly as diffusion/blend_map.py makes them (checked first: made from the untouched mask they must
come out equal to the files of 12:14, or nothing is written). The blend is then run with --reuse-mask.
"""
import json
import os
import shutil
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "diffusion"))
sys.path.insert(0, os.path.join(ROOT, "docs", "malmo"))
import blend_map as bm  # noqa: E402
import sea_holes  # noqa: E402
from mapgrid import Layout  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
MAP_DIR = sea_holes.MAP_DIR
OUT = sea_holes.OUT


def level_and_deep(water, height_small):
    """level-small and deep-small from a water mask, as main() of diffusion/blend_map.py has them for a
    grid with "seaGrow"."""
    level = Image.fromarray(np.where(water, np.asarray(height_small), 255).astype(np.uint8), "L").filter(ImageFilter.MinFilter(5))
    level = Image.fromarray(np.where(np.asarray(level) == 255, 0, np.asarray(level)).astype(np.uint8), "L")
    mask = Image.fromarray((water * 255).astype(np.uint8), "L")
    pull = bm.SHORE_PULL_BACK // bm.MASK_SCALE
    solid = mask.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))
    deep = solid.filter(ImageFilter.MinFilter(2 * pull + 1)).filter(ImageFilter.GaussianBlur(bm.FEATHER / bm.MASK_SCALE))
    return level, mask, deep


def sheet(colour_small, water, picked, name):
    edge = water & ~bm.spread(water, 3, False)
    tiles = []
    for index, entry in enumerate(picked[:96]):
        rows, cols = entry["rows"], entry["cols"]
        cx, cy = int(cols.mean()), int(rows.mean())
        half = max(48, int(max(np.ptp(cols), np.ptp(rows))))
        box = (max(cx - half, 0), max(cy - half, 0), min(cx + half, water.shape[1]), min(cy + half, water.shape[0]))
        part = np.asarray(colour_small.crop(box)).copy()
        part[edge[box[1] : box[3], box[0] : box[2]]] = (255, 0, 0)
        inside = (rows >= box[1]) & (rows < box[3]) & (cols >= box[0]) & (cols < box[2])
        ring = np.zeros(part.shape[:2], dtype=bool)
        ring[rows[inside] - box[1], cols[inside] - box[0]] = True
        ring &= ~bm.spread(ring, 3, False)
        part[ring] = (255, 255, 0)
        tile = Image.fromarray(part).resize((224, 224), Image.Resampling.LANCZOS)
        ImageDraw.Draw(tile).text((3, 3), f"{entry['index']}: {rows.size} c, max {entry['over_max']:.0f} m, {entry['rgb']}, std {entry['std']:.0f}", fill=(255, 255, 255))
        tiles.append(tile)
    if not tiles:
        return
    per_row = 8
    out = Image.new("RGB", (per_row * 224, ((len(tiles) + per_row - 1) // per_row) * 224))
    for index, tile in enumerate(tiles):
        out.paste(tile, ((index % per_row) * 224, (index // per_row) * 224))
    out.save(os.path.join(OUT, name), quality=88)


def main():
    layout = Layout(sea_holes.SHOTS)
    colour_small, height_small = sea_holes.small_maps(layout)
    rgb = np.asarray(colour_small, dtype=np.float32)
    high = np.asarray(height_small, dtype=np.float32)
    water = np.asarray(Image.open(os.path.join(MAP_DIR, "water-small.png")).convert("L")) > 127
    level = np.asarray(Image.open(os.path.join(MAP_DIR, "level-small.png")), dtype=np.float32)
    around = level.copy()
    for _ in range(40):
        grown = np.asarray(Image.fromarray(around.astype(np.uint8), "L").filter(ImageFilter.MaxFilter(5)), dtype=np.float32)
        around = np.where(around > 0, around, grown)
    covered = high > 0
    land = covered & ~water
    near = bm.spread(water, 301, True)
    last_row, last_col = land.shape[0] - 1, land.shape[1] - 1
    close, keep = [], []
    index = 0
    for rows, cols in bm.groups(land & near):
        if rows.size > 250000:
            continue
        edge = ~near[np.clip(rows - 1, 0, None), cols] | ~near[np.clip(rows + 1, None, last_row), cols] | ~near[rows, np.clip(cols - 1, 0, None)] | ~near[rows, np.clip(cols + 1, None, last_col)]
        if edge.any():
            continue
        r, g, b = float(rgb[rows, cols, 0].mean()), float(rgb[rows, cols, 1].mean()), float(rgb[rows, cols, 2].mean())
        grey = (rgb[rows, cols, 0] + rgb[rows, cols, 1] + rgb[rows, cols, 2]) / 3
        over_max = float((high[rows, cols] - around[rows, cols]).max())
        std = float(grey.std())
        entry = {"index": index, "rows": rows, "cols": cols, "over_max": over_max, "rgb": [round(r), round(g), round(b)], "std": std}
        index += 1
        sea_blue = b - r > 25
        weed = g - r >= 4 and std < 22
        dark_smooth = float(grey.mean()) < 90 and std < 6
        (close if over_max <= 2 and (sea_blue or weed or dark_smooth) else keep).append(entry)
    close.sort(key=lambda entry: -entry["rows"].size)
    keep.sort(key=lambda entry: -entry["rows"].size)
    print(f"{len(close)} groups to close ({sum(e['rows'].size for e in close)} cells), {len(keep)} kept as land ({sum(e['rows'].size for e in keep)} cells)")
    sheet(colour_small, water, close, "sea-holes-stangs.jpg")
    sheet(colour_small, water, keep, "sea-holes-behalls.jpg")
    if "--apply" not in sys.argv:
        return
    # the files of 12:14 must come out of the untouched mask, or this script does not know how they are made
    level_old, _, deep_old = level_and_deep(water, height_small)
    same_level = np.array_equal(np.asarray(level_old), np.asarray(Image.open(os.path.join(MAP_DIR, "level-small.png"))))
    same_deep = np.array_equal(np.asarray(deep_old), np.asarray(Image.open(os.path.join(MAP_DIR, "deep-small.png"))))
    print("made again from the untouched mask: level equal", same_level, "deep equal", same_deep)
    if not (same_level and same_deep):
        raise SystemExit("not equal: nothing written")
    new = water.copy()
    for entry in close:
        new[entry["rows"], entry["cols"]] = True
    level_new, mask_new, deep_new = level_and_deep(new, height_small)
    for name in ("water-small.png", "level-small.png", "deep-small.png"):
        kept = os.path.join(MAP_DIR, name.replace(".png", "-before-holes.png"))
        if not os.path.exists(kept):
            shutil.copy2(os.path.join(MAP_DIR, name), kept)
    mask_new.save(os.path.join(MAP_DIR, "water-small.png"))
    level_new.save(os.path.join(MAP_DIR, "level-small.png"), compress_level=3)
    deep_new.save(os.path.join(MAP_DIR, "deep-small.png"), compress_level=3)
    with open(os.path.join(OUT, "sea-holes-closed.json"), "w", encoding="utf-8") as handle:
        json.dump([{"cells": int(e["rows"].size), "canvas": [int(e["cols"].mean()) * 8, int(e["rows"].mean()) * 8], "rgb": e["rgb"]} for e in close], handle, indent=0)
    print(f"written: water {int(water.sum())} -> {int(new.sum())} cells; deep cells over half {int((np.asarray(deep_old) > 127).sum())} -> {int((np.asarray(deep_new) > 127).sum())}")


if __name__ == "__main__":
    main()
