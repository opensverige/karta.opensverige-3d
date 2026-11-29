"""Mend the flat band at the bottom of the shots of one row with the same ground from shots rendered a quarter shot lower.

usage: python docs/goteborg/mend_row_band.py <row> [--dry-run]

On 13 Nov every Gothenburg shot of row -7 came out with its bottom 22 % as one flat, untextured surface
at a wrong height (96 to 190 m); rendering again gave the same, and the rows above and below are whole. The
same ground rendered from shots a quarter shot lower (renderer/output/grid-goteborg-north-shift/shot_<c>_<row - 0.25>)
is whole. A shot a quarter lower shows the first shot's rows 512 to 2047 as its rows 0 to 1535.
This puts rows 1280 to 2047 of the first shot (the bottom 768 px, the band and a margin) in from the shifted shot,
colour and height, after checking that the two agree on the rows above that. The shot as it was goes to
renderer/output/grid-goteborg-north-before-rowmend/.
"""
import glob
import json
import os
import shutil
import sys

import numpy as np
from PIL import Image

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
GRID = os.path.join(ROOT, "renderer", "output", "grid-goteborg-north")
SHIFT = GRID + "-shift"
KEEP = GRID + "-before-rowmend"
row = int(sys.argv[1])
dry = "--dry-run" in sys.argv
CUT = 1280  # first row of the shot that is replaced
os.makedirs(KEEP, exist_ok=True)
done = 0
for path in sorted(glob.glob(os.path.join(SHIFT, f"shot_*_{row - 0.25}.json"))):
    col = int(os.path.basename(path).split("_")[1])
    base = os.path.join(GRID, f"shot_{col}_{row}")
    low = path[: -len(".json")]
    if not os.path.exists(base + ".json"):
        continue
    meta = json.load(open(base + ".json", encoding="utf-8"))
    if meta.get("bandMended"):
        continue
    if not json.load(open(path, encoding="utf-8")).get("loaded"):
        print(f"shot {col},{row}: the shifted shot is not loaded, left alone")
        continue
    colour_a, colour_b = Image.open(base + "-color.png"), Image.open(low + "-color.png")
    height_a, height_b = Image.open(base + "-height.png"), Image.open(low + "-height.png")
    ca, cb = np.array(colour_a), np.array(colour_b)
    ha, hb = np.array(height_a), np.array(height_b)
    # agreement where both are whole: the first shot's rows 512..1100 against the shifted shot's rows 0..588
    same = float(np.abs(ca[512:1100].astype(np.int16) - cb[0:588].astype(np.int16)).mean())
    high_a = ha[..., 0] if ha.ndim == 3 else ha
    high_b = hb[..., 0] if hb.ndim == 3 else hb
    band_before = float(np.abs(np.diff(ca[CUT + 200 :].astype(np.int16).mean(axis=2), axis=1)).mean())
    band_after = float(np.abs(np.diff(cb[CUT - 512 + 200 : 1536].astype(np.int16).mean(axis=2), axis=1)).mean())
    print(f"shot {col},{row}: colour differs {same:.2f} of 255 where both are whole; grain in the band {band_before:.2f} -> {band_after:.2f}; "
          f"height in the band {float(high_a[CUT + 200:].mean()):.0f} -> {float(high_b[CUT - 512 + 200:1536].mean()):.0f} m", flush=True)
    if same > 6.0:
        print("   the two shots do not agree, left alone")
        continue
    if dry:
        continue
    for suffix in ("-color.png", "-height.png", ".json"):
        if not os.path.exists(os.path.join(KEEP, os.path.basename(base) + suffix)):
            shutil.copyfile(base + suffix, os.path.join(KEEP, os.path.basename(base) + suffix))
    ca[CUT:] = cb[CUT - 512 : 1536]
    ha[CUT:] = hb[CUT - 512 : 1536]
    Image.fromarray(ca, colour_a.mode).save(base + "-color.png")
    Image.fromarray(ha, height_a.mode).save(base + "-height.png")
    meta["bandMended"] = {"from": os.path.basename(low), "rows": [CUT, 2047]}
    with open(base + ".json", "w", encoding="utf-8") as handle:
        handle.write(json.dumps(meta, indent=2) + "\n")
    done += 1
print(f"mended {done} shots of row {row}")
