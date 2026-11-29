"""Share of pale pixels per 2 m cell of the canvas, from the full-size shots: docs/<map>/small-pale.png.

usage: python docs/malmo/pale_share.py [malmo | goteborg]
A pontoon 2 m wide with white boats along it is lost in the mean colour of a 2 m cell of dark water, so the
1/8 colour map cannot find it. A full-size pixel is "pale" when it is light (grey over 150), not blue (blue
at most 12 over red) and not green (green at most 6 over red): white hulls, grey planks, concrete, gravel.
The file holds the share of such pixels in each 8 x 8 px cell, 0 to 255.
"""
import os
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from mapgrid import Layout, SHOT  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
CELL = SHOT // 8


def share(job):
    grid_dir, col, row = job
    rgb = np.asarray(Image.open(os.path.join(grid_dir, f"shot_{col}_{row}-color.png")).convert("RGB"), dtype=np.int16)
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    pale = ((red + green + blue) > 450) & (blue <= red + 12) & (green <= red + 6)
    cells = pale.reshape(CELL, 8, CELL, 8).mean(axis=(1, 3))
    return col, row, (cells * 255).round().astype(np.uint8).tobytes()


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "malmo"
    layout = Layout(os.path.join(ROOT, "renderer", "boundary", name, f"{name}-shots-north.json"))
    out = Image.new("L", (layout.width // 8, layout.height // 8))
    jobs = [(layout.grid_dir, col, row) for col, row in sorted(layout.shots) if os.path.exists(os.path.join(layout.grid_dir, f"shot_{col}_{row}-color.png"))]
    with Pool(6) as pool:
        for col, row, data in pool.imap_unordered(share, jobs, chunksize=4):
            x, y = layout.shot_origin(col, row)
            out.paste(Image.frombytes("L", (CELL, CELL), data), (x // 8, y // 8))
    path = os.path.join(ROOT, "docs", name, "small-pale.png")
    out.save(path, compress_level=3)
    print("written", path, len(jobs), "shots")


if __name__ == "__main__":
    main()
