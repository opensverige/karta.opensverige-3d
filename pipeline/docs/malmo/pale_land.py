"""Malmö: pale things standing in the water mask that are not water: pontoons and boats, the bridge, gravel.

usage: python docs/malmo/pale_land.py show <out.jpg> <cx> <cy> <half> [...]   pieces of the 1/8 map, the cells in red
       python docs/malmo/pale_land.py windows                                 water windows of the plan that hold them
       python docs/malmo/pale_land.py apply                                   take them out of the blend's mask files

Why (13 Nov, seen before Malmö's blend, and in Gothenburg's finished map at Långedrag): for a grid with
"seaGrow" the water rules take water of other colours at the water's own level, which was meant for grey river
water and white sun glint. Pontoons with their boats, the low end of the Öresund bridge and a gravel yard in
the north harbour are pale and stand at the water's level too, so they are in the mask, and the blend's deep
fill (everything further than 24 m from the mask's edge) paints them over. Malmö's shots have no sun glint
(glint-small.png is empty).

A "pale land" cell (2 m): light (grey over 120), warm or neutral (red at least 3 over green; the pale rippled
shallows south of the bridge are greener than red) and not blue; or a cell a fifth of whose full-size pixels
are pale (docs/malmo/pale_share.py: boats and pontoons are thinner than a cell). It must be part of a group
of at least 6 such cells after pinholes are closed (a single bright cell is a wave or a buoy).

apply: the cells are taken out of water-small.png; level-small.png is made again from that; deep-small.png is
made again so that the deep fill also stays 24 m off every such cell. Inside those 24 m the blend's test of
the full-size pixels decides, with the model's own drawing where the shots cannot tell (as along any shore).
The files before are kept as *-before-pale.png.
"""
import json
import os
import shutil
import sys

import numpy as np
from PIL import Image, ImageFilter

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "diffusion"))
import blend_map as bm  # noqa: E402
from mapgrid import Layout, WIN  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
MAP = os.environ.get("PALE_MAP", "malmo")
MAP_DIR = os.path.join(ROOT, "diffusion", "blocks", f"{MAP}-norr")
DOCS = os.path.join(ROOT, "docs", MAP)
SHOTS = os.path.join(ROOT, "renderer", "boundary", MAP, f"{MAP}-shots-north.json")
# Malmö: groups of 6 cells, a fifth of the cell pale. Gothenburg (PALE_MIN_GROUP=12 PALE_SHARE=102): its rippled
# grey sea west of Hisingen has wave crests that are pale pixels, a fifth of a cell here and there, so there
# two fifths are asked for and larger groups.
MIN_GROUP = int(os.environ.get("PALE_MIN_GROUP", "6"))
SHARE = int(os.environ.get("PALE_SHARE", "51"))  # of 255


def pale_cells(rgb, water, glint=None):
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    grey = (red + green + blue) / 3
    pale = water & (grey > 120) & (red >= green + 3) & (blue <= red + 8)
    # ... or a fifth of the cell's full-size pixels are pale (docs/malmo/pale_share.py): a pontoon 2 m wide with
    # white boats along it is lost in the mean colour of a cell of dark water
    share = np.asarray(Image.open(os.path.join(DOCS, "small-pale.png")))
    pale |= water & (share >= SHARE)
    if glint is not None:
        pale &= ~glint
    joined = bm.spread(bm.spread(pale, 3, True), 3, False)
    keep = np.zeros(pale.shape, dtype=bool)
    for rows, cols in bm.groups(joined):
        if rows.size >= MIN_GROUP:
            keep[rows, cols] = True
    return pale & keep


def load():
    colour = Image.open(os.path.join(DOCS, "small-colour.png"))
    height = Image.open(os.path.join(DOCS, "small-height.png"))
    first = os.path.join(MAP_DIR, "water-small-before-pale.png")
    water = np.asarray(Image.open(first if os.path.exists(first) and "apply" not in sys.argv else os.path.join(MAP_DIR, "water-small.png")).convert("L")) > 127
    glint = None
    wide = os.path.join(MAP_DIR, "glint-wide-small.png")
    if os.path.exists(wide):
        glint = np.asarray(Image.open(wide)) > 0
        if not glint.any():
            glint = None
    return colour, height, water, glint


def main():
    colour, height, water, glint = load()
    rgb = np.asarray(colour, dtype=np.float32)
    hard = pale_cells(rgb, water, glint)
    print(f"pale land in the mask: {int(hard.sum())} cells ({hard.sum() * 4 / 10000:.1f} ha) of {int(water.sum())} water cells")
    what = sys.argv[1]
    if what == "show":
        args = [int(v) for v in sys.argv[3:]]
        rows = []
        for cx, cy, half in zip(args[0::3], args[1::3], args[2::3]):
            box = (max(cx - half, 0), max(cy - half, 0), min(cx + half, water.shape[1]), min(cy + half, water.shape[0]))
            part = np.asarray(colour.crop(box)).astype(np.float32)
            over = part.copy()
            mask = water[box[1] : box[3], box[0] : box[2]]
            over[mask] = over[mask] * 0.6 + np.array([40, 90, 255], dtype=np.float32) * 0.4
            over[hard[box[1] : box[3], box[0] : box[2]]] = (255, 0, 0)
            rows.append(Image.fromarray(np.concatenate([part, over], axis=1).astype(np.uint8)).resize((1400, 700), Image.Resampling.NEAREST))
        sheet = Image.new("RGB", (1400, 700 * len(rows)))
        for index, row in enumerate(rows):
            sheet.paste(row, (0, 700 * index))
        sheet.save(sys.argv[2], quality=88)
    elif what == "windows":
        layout = Layout(SHOTS)
        found = []
        import mapgrid

        for block in mapgrid.region_blocks(MAP_DIR, layout):
            ox, oy = block["offset"]["x"], block["offset"]["y"]
            for entry in block.get("waterWindows", []):
                x, y = entry["x"] + ox, entry["y"] + oy
                count = int(hard[y // 8 : (y + WIN) // 8, x // 8 : (x + WIN) // 8].sum())
                if count:
                    found.append({"region": os.path.basename(block["dir"]), "x": entry["x"], "y": entry["y"], "cx": x, "cy": y, "cells": count})
        found.sort(key=lambda f: -f["cells"])
        with open(os.path.join(DOCS, "pale-water-windows.json"), "w", encoding="utf-8") as handle:
            json.dump(found, handle, indent=0)
        for limit in (1, 6, 12, 25, 50, 100):
            print(f"  water windows with at least {limit} pale cells: {sum(f['cells'] >= limit for f in found)}")
        for f in found[:40]:
            print("  ", f)
    elif what == "apply":
        for name in ("water-small.png", "level-small.png", "deep-small.png"):
            kept = os.path.join(MAP_DIR, name.replace(".png", "-before-pale.png"))
            if not os.path.exists(kept):
                shutil.copy2(os.path.join(MAP_DIR, name), kept)
        new = water & ~hard
        level = Image.fromarray(np.where(new, np.asarray(height), 255).astype(np.uint8), "L").filter(ImageFilter.MinFilter(5))
        level = Image.fromarray(np.where(np.asarray(level) == 255, 0, np.asarray(level)).astype(np.uint8), "L")
        mask = Image.fromarray((new * 255).astype(np.uint8), "L")
        pull = bm.SHORE_PULL_BACK // bm.MASK_SCALE
        solid = np.asarray(mask.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))) > 127
        solid &= ~hard  # the closing of pinholes must not close over a pontoon
        deep = Image.fromarray((solid * 255).astype(np.uint8), "L").filter(ImageFilter.MinFilter(2 * pull + 1)).filter(ImageFilter.GaussianBlur(bm.FEATHER / bm.MASK_SCALE))
        old_deep = np.asarray(Image.open(os.path.join(MAP_DIR, "deep-small.png")))
        mask.save(os.path.join(MAP_DIR, "water-small.png"))
        level.save(os.path.join(MAP_DIR, "level-small.png"), compress_level=3)
        deep.save(os.path.join(MAP_DIR, "deep-small.png"), compress_level=3)
        print(f"written: water {int(water.sum())} -> {int(new.sum())} cells; deep over half {int((old_deep > 127).sum())} -> {int((np.asarray(deep) > 127).sum())} cells")


if __name__ == "__main__":
    main()
