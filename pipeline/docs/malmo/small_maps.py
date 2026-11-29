"""The 1/8 colour and height maps of a city's canvas, from the shots: docs/<map>/small-colour.png, small-height.png.

usage: python docs/malmo/small_maps.py [malmo | goteborg]
As diffusion/blend_map.py small_maps() makes them for its water mask (box mean of each 8 x 8 px), kept as
files so that the mask can be looked at and mended without a blend run.
"""
import os
import sys
from multiprocessing import Pool

from PIL import Image

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from mapgrid import Layout, SHOT  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
CELL = SHOT // 8


def small(job):
    grid_dir, col, row = job
    colour = Image.open(os.path.join(grid_dir, f"shot_{col}_{row}-color.png")).convert("RGB").resize((CELL, CELL), Image.Resampling.BOX)
    height = Image.open(os.path.join(grid_dir, f"shot_{col}_{row}-height.png")).convert("L").resize((CELL, CELL), Image.Resampling.BOX)
    return col, row, colour.tobytes(), height.tobytes()


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "malmo"
    layout = Layout(os.path.join(ROOT, "renderer", "boundary", name, f"{name}-shots-north.json"))
    size = (layout.width // 8, layout.height // 8)
    colour, height = Image.new("RGB", size), Image.new("L", size)
    jobs = [(layout.grid_dir, col, row) for col, row in sorted(layout.shots) if os.path.exists(os.path.join(layout.grid_dir, f"shot_{col}_{row}.json"))]
    with Pool(5) as pool:
        for col, row, colour_bytes, height_bytes in pool.imap_unordered(small, jobs, chunksize=4):
            x, y = layout.shot_origin(col, row)
            colour.paste(Image.frombytes("RGB", (CELL, CELL), colour_bytes), (x // 8, y // 8))
            height.paste(Image.frombytes("L", (CELL, CELL), height_bytes), (x // 8, y // 8))
    colour.save(os.path.join(ROOT, "docs", name, "small-colour.png"), compress_level=3)
    height.save(os.path.join(ROOT, "docs", name, "small-height.png"), compress_level=3)
    print("written for", name, len(jobs), "shots", size)


if __name__ == "__main__":
    main()
