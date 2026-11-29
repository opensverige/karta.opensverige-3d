"""Where a row of pictures of a still map differ (see try_sajt_blink.cjs).

usage: python docs/prov/blink_diff.py <folder with the pictures>
For every row: how many pixels change between any two pictures in the row, per step, and the
squares of 32 px they lie in. Writes <row>-diff.png: the first picture with the changed pixels in red.
"""
import pathlib
import sys

import numpy as np
from PIL import Image

CELL = 32
folder = pathlib.Path(sys.argv[1])
rows = {}
for p in sorted(folder.glob("*-[0-9][0-9].png")):
    rows.setdefault(p.name.rsplit("-", 1)[0], []).append(p)
for name, files in rows.items():
    frames = np.stack([np.asarray(Image.open(f).convert("RGB"), dtype=np.int16) for f in files])
    spread = (frames.max(axis=0) - frames.min(axis=0)).max(axis=2)
    changed = spread > 24
    steps = [int(((np.abs(frames[i + 1] - frames[i]).max(axis=2)) > 24).sum()) for i in range(len(files) - 1)]
    h, w = changed.shape
    cells = changed[: h // CELL * CELL, : w // CELL * CELL].reshape(h // CELL, CELL, w // CELL, CELL).sum(axis=(1, 3))
    hot = sorted(((int(cells[y, x]), x * CELL, y * CELL) for y, x in zip(*np.nonzero(cells >= 6))), reverse=True)
    print(f"{name}: {int(changed.sum())} px change, per step {steps}, {len(hot)} squares")
    for n, x, y in hot[:16]:
        # in which steps this square changes: a blink comes and goes, a slow load changes once
        when = [i for i in range(len(files) - 1) if (np.abs(frames[i + 1, y:y + CELL, x:x + CELL] - frames[i, y:y + CELL, x:x + CELL]).max(axis=2) > 24).sum() >= 4]
        print(f"    {n:5d} px at {x},{y}  changes in steps {when}")
    if changed.any():
        first = np.asarray(Image.open(files[0]).convert("RGB")).copy()
        first[changed] = (255, 0, 0)
        Image.fromarray(first).save(folder / f"{name}-diff.png")
