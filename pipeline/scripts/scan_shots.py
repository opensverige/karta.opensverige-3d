"""Find grid shots where Google's tiles did not load in full detail.

usage: python scripts/scan_shots.py <shots json> [--new] [--limit 0.05]

Reads   the colour and height pictures of the listed shots (--new: only the list's "new" array)
        from the grid folder the list names (scripts/mapgrid.py)
Prints  every shot whose share of smooth land is over the limit, worst first, and writes the
        same as JSON next to the shots: <grid folder>/scan-<list name>.json

A shot is cut into 64 px cells (16 m). A cell is smooth when the mean step between neighbouring
pixels is under 1.6 grey levels: a tile at a coarse level of detail is blurred like that, while
ground at 0.25 m per pixel has grain even on lawns, roads and roofs. Water is left out: dark blue
cells. The renderer's "loaded" flag does not catch this fault; three such shots were in the map
on 11 Nov (docs/run-log.md, E0).
"""
from __future__ import annotations

import json
import os
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mapgrid import Layout  # noqa: E402

CELL = 64
SMOOTH_STEP = 1.6


def smooth_share(path):
    """Share of a colour picture's cells that are smooth and not water, and the share that is water."""
    rgb = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    grey = (red + green + blue) / 3
    water = (blue > red + 6) & (blue > green - 4) & (grey < 95)
    step = np.zeros_like(grey)
    step[:, 1:] += np.abs(np.diff(grey, axis=1))
    step[1:, :] += np.abs(np.diff(grey, axis=0))
    step /= 2
    rows, cols = grey.shape[0] // CELL, grey.shape[1] // CELL

    def cells(values):
        return values[: rows * CELL, : cols * CELL].reshape(rows, CELL, cols, CELL).mean(axis=(1, 3))

    wet = cells(water.astype(np.float32)) > 0.5
    smooth = (cells(step) < SMOOTH_STEP) & ~wet
    return float(smooth.mean()), float(wet.mean())


def one(job):
    grid_dir, col, row = job
    path = os.path.join(grid_dir, f"shot_{col}_{row}-color.png")
    if not os.path.exists(path):
        return col, row, None, None, None
    smooth, wet = smooth_share(path)
    tiles = json.load(open(os.path.join(grid_dir, f"shot_{col}_{row}.json"), encoding="utf-8")).get("tiles")
    return col, row, smooth, wet, tiles


def main():
    args = [value for value in sys.argv[1:] if not value.startswith("--")]
    limit = 0.05
    if "--limit" in sys.argv:
        limit = float(sys.argv[sys.argv.index("--limit") + 1])
        args.remove(str(sys.argv[sys.argv.index("--limit") + 1]))
    if not args:
        raise SystemExit("usage: scan_shots.py <shots json> [--new] [--limit 0.05]")
    shots_file = os.path.abspath(args[0])
    layout = Layout(shots_file)
    data = json.load(open(shots_file, encoding="utf-8"))
    shots = data["new"] if "--new" in sys.argv else data["shots"]
    with Pool(6) as pool:
        results = pool.map(one, [(layout.grid_dir, col, row) for col, row in shots], chunksize=8)
    missing = [(col, row) for col, row, smooth, _, _ in results if smooth is None]
    found = sorted(((smooth, col, row, wet, tiles) for col, row, smooth, wet, tiles in results if smooth is not None and smooth > limit), reverse=True)
    print(f"{len(results) - len(missing)} shots scanned, {len(missing)} not rendered, {len(found)} over {limit:.2f} smooth land")
    for smooth, col, row, wet, tiles in found:
        print(f"shot_{col}_{row}: smooth land {smooth:.2f} water {wet:.2f} tiles {tiles}")
    out = os.path.join(layout.grid_dir, f"scan-{os.path.splitext(os.path.basename(shots_file))[0]}.json")
    with open(out, "w", encoding="utf-8") as handle:
        json.dump({"limit": limit, "scanned": len(results) - len(missing), "flagged": [{"col": c, "row": r, "smooth": round(s, 3), "water": round(w, 3), "tiles": t} for s, c, r, w, t in found]}, handle, indent=1)


if __name__ == "__main__":
    main()
