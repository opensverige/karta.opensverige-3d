"""Colour and texture of sure water, of dark blue ground that cannot be water, and of the band by the shore.

usage: shore_stats.py <out .npz> [shots to sample, default 140]

Read-only. North grid shots and the 1/8 maps of diffusion/blocks/stockholm-norr.

Three classes of pixels, sampled at random per shot:
  W  sure water: the old fill is full there (24 m or more inside the 1/8 mask's shore)
  L  sure land that looks like water: dark blue by today's colour test, 8 m or more above the sea
     level, no water of the mask within two cells (shadow on streets, dark roofs)
  S  the band in question: passes today's whole test (near the mask, dark blue, at the level) and
     is not in W
"""
import os
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageFilter

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path[:0] = [os.path.join(ROOT, "diffusion"), os.path.join(ROOT, "scripts")]
Image.MAX_IMAGE_PIXELS = None
MAP = os.path.join(ROOT, "diffusion", "blocks", "stockholm-norr")
SHOTS = os.path.join(ROOT, "renderer", "boundary", "stockholm-shots-north.json")
PER_CLASS = 3000
SEA = 24.0

_maps = {}


def maps():
    if not _maps:
        for key in ("water", "deep", "level"):
            image = Image.open(os.path.join(MAP, f"{key}-small.png"))
            image.load()
            _maps[key] = image
    return _maps


def local_std(grey, size):
    import torch
    import torch.nn.functional as F

    plane = torch.from_numpy(np.ascontiguousarray(grey))[None, None]
    mean = F.avg_pool2d(plane, size, 1, size // 2, count_include_pad=False)
    square = F.avg_pool2d(plane * plane, size, 1, size // 2, count_include_pad=False)
    return torch.sqrt(torch.clamp(square - mean * mean, min=0))[0, 0].numpy()


def one(job):
    grid_dir, col, row, x, y, seed = job
    small = maps()
    box = (x // 8, y // 8, x // 8 + 256, y // 8 + 256)
    up = lambda key: np.asarray(small[key].crop(box).resize((2048, 2048), Image.Resampling.NEAREST))
    water, deep, level = up("water") > 0, up("deep"), up("level").astype(np.float32)
    colour = Image.open(os.path.join(grid_dir, f"shot_{col}_{row}-color.png")).convert("RGB")
    high = np.asarray(Image.open(os.path.join(grid_dir, f"shot_{col}_{row}-height.png")).convert("L"), dtype=np.float32)
    raw = np.asarray(colour, dtype=np.float32)
    rough = local_std(raw.mean(axis=2), 9)
    rgb = np.asarray(colour.filter(ImageFilter.BoxBlur(1)), dtype=np.float32)
    wide = np.asarray(colour.filter(ImageFilter.BoxBlur(4)), dtype=np.float32)
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    dark_blue = (blue > red + 6) & (blue > green - 4) & ((red + green + blue) / 3 < 95)
    near = level > 0
    today = near & dark_blue & (np.abs(high - level) <= 3.0)
    classes = {
        "W": deep >= 250,
        "L": dark_blue & ~near & ~water & (high >= SEA + 8),
        "S": today & (deep < 250),
    }
    rng = np.random.default_rng(seed)
    out = []
    for tag, mask in classes.items():
        ys, xs = np.nonzero(mask)
        if len(ys) == 0:
            continue
        pick = rng.choice(len(ys), min(PER_CLASS, len(ys)), replace=False)
        ys, xs = ys[pick], xs[pick]
        rows = np.column_stack([
            np.full(len(ys), "WLS".index(tag)), np.full(len(ys), col), np.full(len(ys), row), xs, ys,
            rgb[ys, xs], wide[ys, xs], rough[ys, xs], high[ys, xs], level[ys, xs], dark_blue[ys, xs], np.full(len(ys), mask.sum()),
        ]).astype(np.float32)
        out.append(rows)
    return np.concatenate(out) if out else None


def main():
    from mapgrid import Layout

    layout = Layout(SHOTS)
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 140
    water = np.asarray(Image.open(os.path.join(MAP, "water-small.png"))) > 0
    shore = []
    for col, row in sorted(layout.shots):
        if not os.path.exists(os.path.join(layout.grid_dir, f"shot_{col}_{row}.json")):
            continue
        x, y = layout.shot_origin(col, row)
        share = float(water[y // 8 : y // 8 + 256, x // 8 : x // 8 + 256].mean())
        if 0.05 < share < 0.9:
            shore.append((col, row, x, y))
    rng = np.random.default_rng(11)
    chosen = [shore[i] for i in rng.choice(len(shore), min(count, len(shore)), replace=False)]
    print(f"shore shots {len(shore)}, sampled {len(chosen)}", flush=True)
    jobs = [(layout.grid_dir, col, row, x, y, 1000 + n) for n, (col, row, x, y) in enumerate(chosen)]
    with Pool(6) as pool:
        parts = [part for part in pool.imap_unordered(one, jobs, chunksize=2) if part is not None]
    table = np.concatenate(parts)
    np.savez_compressed(sys.argv[1], table=table, columns=np.array(
        ["cls", "col", "row", "x", "y", "r", "g", "b", "wr", "wg", "wb", "std9", "high", "level", "darkblue", "classpx"]))
    for k, tag in enumerate("WLS"):
        print(tag, int((table[:, 0] == k).sum()), "samples")


if __name__ == "__main__":
    main()
