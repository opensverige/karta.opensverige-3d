"""Build, from the water mask that lies in the map folder, the files the blend's edits of 09:15 on 13 Nov need,
without working the whole mask out again (20 minutes): the same formulas as diffusion/blend_map.py main().

usage: python docs/goteborg/make_zones.py
Writes into diffusion/blocks/goteborg-norr: glint-small.png (the zone where the mask is taken as it stands:
the glint zone as it was, and the mask's water within 16 m of a calm cell), murky-wide-small.png (within 80 m
of a calm cell) and deep-small.png (the pull-back, with pinholes closed first). The files as they were get the
suffix -0843.
"""
import os
import shutil
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageFilter

Image.MAX_IMAGE_PIXELS = None
ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path[:0] = [os.path.join(ROOT, "diffusion"), os.path.join(ROOT, "scripts")]
import blend_map as bm  # noqa: E402
from mapgrid import Layout  # noqa: E402
from plan_block import calm_cells  # noqa: E402

M = os.path.join(ROOT, "diffusion", "blocks", "goteborg-norr")

if __name__ == "__main__":
    layout = Layout(os.path.join(ROOT, "renderer", "boundary", "goteborg", "goteborg-shots-north.json"))
    for name in ("glint-small.png", "deep-small.png"):
        keep = os.path.join(M, name.replace(".png", "-0843.png"))
        if not os.path.exists(keep):
            shutil.copyfile(os.path.join(M, name), keep)
    water = np.asarray(Image.open(os.path.join(M, "water-small.png"))) > 127
    with Pool(6, initializer=bm.init_worker, initargs=(M, None, layout.width, layout.height, layout.grid_dir, layout.cmin, layout.rmax, False, True, layout.sea_grow)) as pool:
        colour_small, height_small, _ = bm.small_maps(layout, pool)
    rgb_all = np.asarray(colour_small)
    low_all = np.asarray(height_small, dtype=np.float32)
    rows, cols = water.shape
    calm = np.zeros((rows, cols), dtype=bool)
    block, margin = 2048, 40
    for y0 in range(0, rows, block):
        for x0 in range(0, cols, block):
            y1, x1 = min(y0 + block, rows), min(x0 + block, cols)
            ay0, ax0, ay1, ax1 = max(y0 - margin, 0), max(x0 - margin, 0), min(y1 + margin, rows), min(x1 + margin, cols)
            low = low_all[ay0:ay1, ax0:ax1]
            if not (low > 0).any():
                continue
            part = calm_cells(rgb_all[ay0:ay1, ax0:ax1].astype(np.float32), low, float(layout.sea_grow))
            calm[y0:y1, x0:x1] = part[y0 - ay0 : y1 - ay0, x0 - ax0 : x1 - ax0]
    calm &= water
    zone = (np.asarray(Image.open(os.path.join(M, "glint-small-0843.png"))) > 127) | (water & bm.spread(calm, 17, True))
    Image.fromarray((zone * 255).astype(np.uint8), "L").save(os.path.join(M, "glint-small.png"), compress_level=3)
    Image.fromarray((bm.spread(calm, 81, True) * 255).astype(np.uint8), "L").save(os.path.join(M, "murky-wide-small.png"), compress_level=3)
    mask_small = Image.fromarray((water * 255).astype(np.uint8), "L")
    pull = bm.SHORE_PULL_BACK // bm.MASK_SCALE
    solid = mask_small.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))
    deep = solid.filter(ImageFilter.MinFilter(2 * pull + 1)).filter(ImageFilter.GaussianBlur(bm.FEATHER / bm.MASK_SCALE))
    deep.save(os.path.join(M, "deep-small.png"), compress_level=3)
    old = np.asarray(Image.open(os.path.join(M, "deep-small-0843.png"))) > 127
    print("calm cells", int(calm.sum()), f"({calm.sum() * 4 / 1e6:.2f} km2) | zone cells", int(zone.sum()), "| deep over half: before", int(old.sum()), "now", int((np.asarray(deep) > 127).sum()))
    # where the calm cells lie, in chunks of 4096 px
    cells = sorted({(int(x) * 8 // 4096, int(y) * 8 // 4096) for y, x in zip(*np.nonzero(calm[::8, ::8]))})
    print("chunks (x, y) with calm cells:", cells)
