"""Make what lies around each map in the viewer: the map's own colours, blurred until no shape is left.

usage: python scripts/make_edge_fade.py [map id ...]      (no id: every map of viewer/maps.json)

A map of another city names its grid in maps.json ("grid": "goteborg-grid-north"); its origin, the
folder of its borders and its western limit are then taken from scripts/make_shot_list.py CITIES.

Reads   viewer/maps.json, each map's .dzi (for its size), its map-preview.jpg from the blend
        (diffusion/blocks/<map>/) and renderer/boundary/*-kommun-raw.json
Writes  viewer/life/<map id>-outside.png and <map id>-outside.json. The picture is 1/128 of the
        map's scale and half a map larger than the map on every side. Its alpha is 0 inside the
        mapped municipalities and rises to 1 over 300 m outside their border. The json gives its
        rectangle in map pixels and the colour it ends in, which the viewer uses as page colour.

Why: the map is cut along whole shots, so its edge was a staircase of 512 m squares against a
dark void. Gustaf did not want dark surfaces, nor a plain fade to them (11 Nov). Now the map goes
over into its own colours: the land and water at its edge are carried outwards (each empty cell
takes the mean of the nearest drawn cells, coarser and coarser the further out) and then blurred.
Nothing in the tiles changes.
"""
from __future__ import annotations

import json
import os
import re
import sys

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_shot_list as shots  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCALE = 128  # one cell is 32 m
FADE_METERS = 300.0
BLUR_CELLS = 14  # about 450 m
DIM = 0.86  # the surroundings are a little darker than the map, so the map stands out
BACKGROUND = np.array([27, 33, 24])
# the folder of a map's blend under diffusion/blocks, where it differs from the name of its tiles
MAP_FOLDER = {"stockholm-kommun": "stockholm"}


def carry_outwards(colour, known):
    """Fill the cells that are not known from the known ones around them, near ones first."""
    levels = [(colour * known, known)]
    while max(levels[-1][0].shape[-2:]) > 1:
        total, weight = levels[-1]
        levels.append((F.avg_pool2d(total, 2, ceil_mode=True), F.avg_pool2d(weight, 2, ceil_mode=True)))
    # the coarsest level is one cell: the mean colour of everything drawn
    filled = (colour * known).sum(dim=(2, 3), keepdim=True) / known.sum().clamp(min=1.0)
    for total, weight in reversed(levels[:-1]):
        coarse = F.interpolate(filled, size=total.shape[-2:], mode="bilinear", align_corners=False)
        own = total / weight.clamp(min=1e-6)
        share = (weight * 4).clamp(max=1.0)  # a cell with little of its own leans on the coarser level
        filled = own * share + coarse * (1 - share)
    return filled


def main():
    config = json.load(open(os.path.join(ROOT, "viewer", "maps.json"), encoding="utf-8"))
    mpp = config["metersPerPixel"]
    out_dir = os.path.join(ROOT, "viewer", "life")
    os.makedirs(out_dir, exist_ok=True)
    wanted = set(sys.argv[1:])
    for entry in config["maps"]:
        if wanted and entry["id"] not in wanted:
            continue
        city = shots.CITIES.get(entry.get("grid", ""), {})
        dzi = open(os.path.join(ROOT, entry["dzi"]), encoding="utf-8").read()
        width, height = (int(v) for v in re.search(r'Width="(\d+)" Height="(\d+)"', dzi).groups())
        tiles = os.path.splitext(os.path.basename(entry["dzi"]))[0]
        preview = Image.open(os.path.join(ROOT, "diffusion", "blocks", MAP_FOLDER.get(tiles, tiles), "map-preview.jpg")).convert("RGB")
        cols, rows = width // SCALE, height // SCALE
        pad = int(round(0.5 * max(cols, rows)))
        size = (cols + 2 * pad, rows + 2 * pad)
        to_plane = shots.projector(float(entry["headingDegrees"]), city.get("origin", shots.ORIGIN))

        def cell(lon, lat):
            x, y = to_plane(lat, lon)
            return ((x - entry["xMeters"]) / mpp / SCALE + pad, (entry["yMeters"] - y) / mpp / SCALE + pad)

        inside = Image.new("L", size, 0)
        pen = ImageDraw.Draw(inside)
        for path in shots.boundary_files(city.get("borders", "")):
            for outer, holes in shots.rings(json.load(open(path, encoding="utf-8"))):
                pen.polygon([cell(lon, lat) for lon, lat in outer], fill=255)
                for hole in holes:
                    pen.polygon([cell(lon, lat) for lon, lat in hole], fill=0)
        if "west" in city:
            # nothing is drawn west of this meridian, so the surroundings begin there
            limit = int(cell(city["west"], city["origin"][0])[0])
            pen.rectangle([0, 0, max(limit, 0), size[1]], fill=0)
        if "clip" in city:
            # only the part of the municipality inside this outline is mapped (make_shot_list.CITIES)
            outline = Image.new("L", size, 0)
            clip_file = os.path.join(ROOT, "renderer", "boundary", city["borders"], city["clip"])
            for outer, _ in shots.rings(json.load(open(clip_file, encoding="utf-8"))):
                ImageDraw.Draw(outline).polygon([cell(lon, lat) for lon, lat in outer], fill=255)
            inside = Image.fromarray(np.minimum(np.asarray(inside), np.asarray(outline)), "L")

        # the map at this scale, and which of its cells are drawn
        small = np.asarray(preview.resize((cols, rows), Image.Resampling.BOX), dtype=np.float32)
        drawn = np.abs(small - BACKGROUND).sum(axis=2) > 24
        colour = np.zeros((size[1], size[0], 3), dtype=np.float32)
        known = np.zeros((size[1], size[0]), dtype=np.float32)
        colour[pad : pad + rows, pad : pad + cols] = small
        known[pad : pad + rows, pad : pad + cols] = drawn
        plane = torch.from_numpy(colour).permute(2, 0, 1)[None]
        filled = carry_outwards(plane, torch.from_numpy(known)[None, None])
        field = Image.fromarray(filled[0].permute(1, 2, 0).clamp(0, 255).byte().numpy(), "RGB").filter(ImageFilter.GaussianBlur(BLUR_CELLS))
        rgb = np.asarray(field, dtype=np.float32) * DIM

        # towards the picture's own edge it settles into one colour, which the page continues
        rim = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
        far = rim.mean(axis=0)
        ys, xs = np.mgrid[0 : size[1], 0 : size[0]]
        near_x = np.clip(np.minimum(xs, size[0] - 1 - xs) / (0.5 * pad), 0.0, 1.0)
        near_y = np.clip(np.minimum(ys, size[1] - 1 - ys) / (0.5 * pad), 0.0, 1.0)
        keep = (near_x * near_x * (3 - 2 * near_x)) * (near_y * near_y * (3 - 2 * near_y))  # smooth, no crease at the corners
        settle = (1.0 - keep)[..., None].astype(np.float32)
        rgb = rgb * (1 - settle) + far * settle

        # alpha: 0 inside the municipalities, 1 from 300 m outside their border
        steps = max(2, int(round(FADE_METERS / (mpp * SCALE))))
        grown = torch.from_numpy((np.asarray(inside) > 0).astype(np.float32))[None, None]
        reached = grown.clone()
        for _ in range(steps):
            grown = F.max_pool2d(grown, 3, stride=1, padding=1)
            reached += grown
        away = 1.0 - reached[0, 0].numpy() / (steps + 1)
        alpha = away * away * (3.0 - 2.0 * away)
        alpha_image = Image.fromarray((alpha * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.0))

        picture = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
        picture.putalpha(alpha_image)
        out = os.path.join(out_dir, f"{entry['id']}-outside.png")
        picture.save(out, optimize=True)
        meta = {
            "x0": -pad * SCALE, "y0": -pad * SCALE, "x1": (cols + pad) * SCALE, "y1": (rows + pad) * SCALE,
            "farColour": "rgb(%d,%d,%d)" % tuple(int(round(v)) for v in far),
        }
        with open(os.path.join(out_dir, f"{entry['id']}-outside.json"), "w", encoding="utf-8") as handle:
            json.dump(meta, handle)
        old = os.path.join(out_dir, f"{entry['id']}-edge.png")
        if os.path.exists(old):
            os.remove(old)
        print(f"{entry['id']}: {size[0]} x {size[1]} cells, {os.path.getsize(out) // 1024} KB, far colour {meta['farColour']}")


if __name__ == "__main__":
    main()
