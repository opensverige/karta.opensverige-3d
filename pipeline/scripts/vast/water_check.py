"""Histogram of the heights of dark blue cells, and an overview of the east part with the mask."""
import json, os, sys
from multiprocessing import Pool
import numpy as np
from PIL import Image, ImageDraw
ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "diffusion")); sys.path.insert(0, os.path.join(ROOT, "scripts"))
import blend_map as bm
from mapgrid import Layout
Image.MAX_IMAGE_PIXELS = None
if __name__ == "__main__":
    name, shots, out = sys.argv[1], sys.argv[2], sys.argv[3]
    layout = Layout(shots)
    map_dir = os.path.join(ROOT, "diffusion", "blocks", name)
    with Pool(4, initializer=bm.init_worker, initargs=(map_dir, "", layout.width, layout.height, layout.grid_dir, layout.cmin, layout.rmax, True)) as pool:
        colour, height, covered = bm.small_maps(layout, pool)
    rgb = np.asarray(colour, dtype=np.int16); h = np.asarray(height)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    dark = (b > r + 6) & (b > g - 4) & ((r + g + b) / 3 < 95) & (np.asarray(covered) > 0)
    counts = np.bincount(h[dark].ravel(), minlength=80)
    print("dark blue cells by height (m): " + " ".join(f"{i}:{int(c/1000)}k" for i, c in enumerate(counts) if c > 20000))
    # the same per third of the canvas width
    w = h.shape[1]
    for k in range(3):
        part = slice(k * w // 3, (k + 1) * w // 3)
        c = np.bincount(h[:, part][dark[:, part]].ravel(), minlength=80)
        print(f"  third {k}: " + " ".join(f"{i}:{int(v/1000)}k" for i, v in enumerate(c) if v > 20000))
    np.save(out + "-height.npy", h); np.save(out + "-dark.npy", dark)
    colour.save(out + "-colour.png")
