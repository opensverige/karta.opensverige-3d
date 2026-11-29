"""Build an OpenSeadragon Deep Zoom pyramid from one PNG. CPU only."""
from __future__ import annotations

import math
import os
import sys
from PIL import Image

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
TILE = 256
OVERLAP = 0


def max_level(width: int, height: int) -> int:
    return math.ceil(math.log2(max(width, height)))


def level_size(width: int, height: int, level: int, top: int) -> tuple[int, int]:
    scale = 2 ** (top - level)
    return max(1, math.ceil(width / scale)), max(1, math.ceil(height / scale))


def write_dzi(src: str, dzi_path: str) -> None:
    image = Image.open(src).convert("RGB")
    width, height = image.size
    top = max_level(width, height)
    folder = dzi_path[: -len(".dzi")] + "_files"
    os.makedirs(folder, exist_ok=True)
    for level in range(top + 1):
        lw, lh = level_size(width, height, level, top)
        resized = image.resize((lw, lh), Image.Resampling.BOX)
        level_dir = os.path.join(folder, str(level))
        os.makedirs(level_dir, exist_ok=True)
        cols = math.ceil(lw / TILE)
        rows = math.ceil(lh / TILE)
        for row in range(rows):
            for col in range(cols):
                left = col * TILE
                upper = row * TILE
                crop = resized.crop((left, upper, min(left + TILE, lw), min(upper + TILE, lh)))
                crop.save(os.path.join(level_dir, f"{col}_{row}.png"))
        print(f"level {level} {lw}x{lh}", flush=True)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Image xmlns="http://schemas.microsoft.com/deepzoom/2008"\n'
        '  Format="png" Overlap="0" TileSize="256">\n'
        f'  <Size Width="{width}" Height="{height}"/>\n'
        "</Image>\n"
    )
    with open(dzi_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(xml)
    print(f"wrote {dzi_path}", flush=True)


def main() -> None:
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "diffusion", "out", "gamla-stan-full-stitch.png")
    dzi = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "tiles", "gamla-stan.dzi")
    os.makedirs(os.path.dirname(dzi), exist_ok=True)
    write_dzi(src, dzi)


if __name__ == "__main__":
    main()
