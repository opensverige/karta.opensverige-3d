"""Make the picture of a pixel map that lies on the flat map of Sweden: viewer/opensverige/oar/<map id>.webp.

usage: python scripts/make_opensverige_island.py [map id ...]      (default: the first map of viewer/maps.json)

The prototype viewer/opensverige.html opens on the flat map the site has today, and the pixel
city is seen on it as an island: the whole pixel map as one small picture, laid on the ground
where the city is (viewer/opensverige/dyk.js). When the flat map is tilted to the pixel map's
angle, that picture is the pixel map itself at a coarse level, so the two can be faded into each
other without anything moving.

The picture is one coarse level of the map's tiles, joined, at most 4,096 pixels wide. Outside the drawn city it is
transparent, with the soft edge the viewer itself has: the alpha is the inverse of the blurred
surroundings (viewer/life/<map id>-outside.png, scripts/make_edge_fade.py), so run this again
after that script.

Reads   viewer/maps.json, tiles/<map>.dzi and one level of tiles/<map>_files/, viewer/life/<map id>-outside.png and .json
Writes  viewer/opensverige/oar/<map id>.webp, <map id>-kant.png (the city's soft edge alone, as alpha;
        the page cuts the live pixel map along it so the flat map shows around the city) and
        <map id>.json (the sizes). Make it for every map the prototype can open: norr nordost.

Standard library and Pillow only.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys

from PIL import Image, ImageChops

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VIEWER = os.path.join(ROOT, "viewer")
OUT = os.path.join(VIEWER, "opensverige", "oar")
WIDEST = 4096   # pixels: what every phone's graphics can hold as one picture


def make(entry):
    stem = os.path.splitext(os.path.basename(entry["dzi"]))[0]
    text = open(os.path.join(ROOT, "tiles", stem + ".dzi"), encoding="utf-8").read()
    width, height = int(re.search(r'Width="(\d+)"', text).group(1)), int(re.search(r'Height="(\d+)"', text).group(1))
    size, kind = int(re.search(r'TileSize="(\d+)"', text).group(1)), re.search(r'Format="(\w+)"', text).group(1)
    top = math.ceil(math.log2(max(width, height)))
    level = top - math.floor(math.log2(width / WIDEST))   # the coarsest level that is at least that wide
    scale = 2 ** (top - level)
    w, h = math.ceil(width / scale), math.ceil(height / scale)

    picture = Image.new("RGB", (w, h))
    folder = os.path.join(ROOT, "tiles", stem + "_files", str(level))
    for name in os.listdir(folder):
        if not name.endswith("." + kind):
            continue
        c, r = name.split(".")[0].split("_")
        with Image.open(os.path.join(folder, name)) as tile:
            picture.paste(tile.convert("RGB"), (int(c) * size, int(r) * size))

    # transparent where the viewer shows the blurred surroundings instead of the map
    meta = json.load(open(os.path.join(VIEWER, "life", entry["id"] + "-outside.json"), encoding="utf-8"))
    with Image.open(os.path.join(VIEWER, "life", entry["id"] + "-outside.png")) as outside:
        k = outside.width / (meta["x1"] - meta["x0"])
        box = ((0 - meta["x0"]) * k, (0 - meta["y0"]) * k, (width - meta["x0"]) * k, (height - meta["y0"]) * k)
        alpha = outside.getchannel("A").resize((w, h), Image.BICUBIC, box=box)
        # the same edge by itself, coarse: the page cuts the live pixel map along it (dyk.js)
        mw, mh = round(box[2] - box[0]), round(box[3] - box[1])
        mask = Image.new("RGBA", (mw, mh), (255, 255, 255, 0))
        mask.putalpha(ImageChops.invert(outside.getchannel("A").resize((mw, mh), Image.BICUBIC, box=box)))
    picture.putalpha(ImageChops.invert(alpha))
    if w > WIDEST:
        w, h = WIDEST, round(h * WIDEST / w)
        picture = picture.resize((w, h), Image.LANCZOS)

    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, entry["id"] + ".webp")
    picture.save(path, "WEBP", quality=84, method=5)
    mask.save(os.path.join(OUT, entry["id"] + "-kant.png"), optimize=True)
    with open(os.path.join(OUT, entry["id"] + ".json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump({"map": entry["id"], "picture": "opensverige/oar/" + entry["id"] + ".webp", "width": width, "height": height,
                   "pictureWidth": w, "pictureHeight": h, "level": level,
                   "mask": "opensverige/oar/" + entry["id"] + "-kant.png", "maskWidth": mw, "maskHeight": mh}, handle)
    print(f"{entry['id']}: level {level}, {w} x {h}, {os.path.getsize(path) / 1e6:.2f} MB; edge {mw} x {mh}")


def main():
    config = json.load(open(os.path.join(VIEWER, "maps.json"), encoding="utf-8"))
    wanted = sys.argv[1:] or [config["maps"][0]["id"]]
    for entry in config["maps"]:
        if entry["id"] in wanted:
            make(entry)


if __name__ == "__main__":
    main()
