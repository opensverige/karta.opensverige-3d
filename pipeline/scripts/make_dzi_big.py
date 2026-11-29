"""Build an OpenSeadragon Deep Zoom pyramid from one very large PNG. CPU only.

usage: python scripts/make_dzi_big.py <source png> <out .dzi> [jpg|png]

Same layout as scripts/make_dzi.py (256 px tiles, no overlap). Each level is made from the level
above it instead of from the full picture, so a 600 megapixel map takes minutes, not hours.
Tiles are JPEG at quality 90 by default: PNG tiles of a map this size are several gigabytes.
"""
from __future__ import annotations

import math
import os
import sys

from PIL import Image

Image.MAX_IMAGE_PIXELS = None
TILE = 256


def main():
    if len(sys.argv) < 3:
        raise SystemExit("usage: make_dzi_big.py <source png> <out .dzi> [jpg|png]")
    src, dzi_path = sys.argv[1], sys.argv[2]
    fmt = sys.argv[3] if len(sys.argv) > 3 else "jpg"
    image = Image.open(src).convert("RGB")
    width, height = image.size
    top = math.ceil(math.log2(max(width, height)))
    folder = dzi_path[: -len(".dzi")] + "_files"
    count = 0
    for level in range(top, -1, -1):
        lw, lh = image.size
        level_dir = os.path.join(folder, str(level))
        os.makedirs(level_dir, exist_ok=True)
        for row in range(math.ceil(lh / TILE)):
            for col in range(math.ceil(lw / TILE)):
                box = (col * TILE, row * TILE, min((col + 1) * TILE, lw), min((row + 1) * TILE, lh))
                tile = image.crop(box)
                path = os.path.join(level_dir, f"{col}_{row}.{fmt}")
                if fmt == "jpg":
                    tile.save(path, quality=90, subsampling=0)
                else:
                    tile.save(path)
                count += 1
        print(f"level {level} {lw}x{lh}", flush=True)
        if level > 0:
            image = image.resize((max(1, math.ceil(lw / 2)), max(1, math.ceil(lh / 2))), Image.Resampling.BOX)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Image xmlns="http://schemas.microsoft.com/deepzoom/2008"\n'
        f'  Format="{fmt}" Overlap="0" TileSize="{TILE}">\n'
        f'  <Size Width="{width}" Height="{height}"/>\n'
        "</Image>\n"
    )
    with open(dzi_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(xml)
    print(f"wrote {dzi_path} tiles {count}", flush=True)


if __name__ == "__main__":
    main()
