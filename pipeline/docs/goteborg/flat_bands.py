"""Look for a flat band along a side of a Gothenburg shot: rows (or columns) at the edge that are one colour from end to end.

usage: python docs/goteborg/flat_bands.py <out json> [workers]

On 13 Nov the shots of row -7 had such a band along the bottom, 22 % of the shot in the west and thinner
eastwards; the thin ones passed the check of smooth land. Per shot and side: how many rows or columns, counted
from the edge, have a grey value that varies by less than 1.5 levels (standard deviation) along the row. Open
sea is not that flat in a photograph; the coarse blue of the far west is, and is listed too. Read-only.
"""
import json
import os
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
GRID = os.path.join(ROOT, "renderer", "output", "grid-goteborg-north")


def look(shot):
    col, row = shot
    grey = np.asarray(Image.open(os.path.join(GRID, f"shot_{col}_{row}-color.png")).convert("L"), dtype=np.float32)
    out = {}
    for side, view in (("bottom", grey[::-1]), ("top", grey), ("left", grey.T), ("right", grey.T[::-1])):
        flat = view[:700].std(axis=1) < 1.5
        depth = int(np.argmin(flat)) if not flat.all() else 700
        if depth >= 6:
            out[side] = depth
    return col, row, out


if __name__ == "__main__":
    shots = [tuple(s) for s in json.load(open(os.path.join(ROOT, "renderer", "boundary", "goteborg", "goteborg-shots-north.json")))["shots"]]
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    found = []
    with Pool(workers) as pool:
        for col, row, sides in pool.imap_unordered(look, shots, chunksize=16):
            if sides:
                found.append({"shot": [col, row], "sides": sides})
    found.sort(key=lambda f: (f["shot"][1], f["shot"][0]))
    json.dump(found, open(sys.argv[1], "w"), indent=0)
    print("shots with a flat band of 6 px or more along a side:", len(found), "of", len(shots))
    rows = {}
    for f in found:
        rows.setdefault(f["shot"][1], []).append((f["shot"][0], f["sides"]))
    for row in sorted(rows, reverse=True):
        print(f"row {row}: " + "; ".join(f"{c}: {s}" for c, s in rows[row][:14]) + (" ..." if len(rows[row]) > 14 else ""))
