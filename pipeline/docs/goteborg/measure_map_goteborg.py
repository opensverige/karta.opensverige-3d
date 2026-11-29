"""The baseline measurements of measure_baseline.py on a map as it is now. CPU only, read-only.

usage: measure_map.py <first|north> <out json> [workers]

Per drawn window, against the colour image of its region: edge correlation, flat share, cells
with drawn detail where the colour image is smooth ("invented") and the other way round ("lost"),
colour shift. Per pair of neighbouring windows (600 at random): how much they disagree where they
overlap and how much sharpness the cross-fade costs. The windows with most invented cells are
listed with their canvas position.
"""
import glob
import json
import os
import random
import sys
from multiprocessing import Pool

import numpy as np

HERE = os.path.join("C:/Users/<user>/Documents/SimCIty-AIkarta", "docs", "forskning-5x", "norr")  # where the original lies
ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path[:0] = [os.path.dirname(HERE), os.path.join(ROOT, "scripts")]
import measure_baseline as mb  # noqa: E402


def main():
    from mapgrid import Layout, region_blocks

    which, out_path = sys.argv[1], sys.argv[2]
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 6
    name, shots = ("goteborg-norr", os.path.join("goteborg", "goteborg-shots-north.json"))  # the Gothenburg copy of norr/measure_map.py: the first argument is not read
    map_dir = os.path.join(ROOT, "diffusion", "blocks", name)
    layout = Layout(os.path.join(ROOT, "renderer", "boundary", shots))
    offsets = {block["name"]: (block["offset"]["x"], block["offset"]["y"]) for block in region_blocks(map_dir, layout)}
    blocks = sorted(glob.glob(os.path.join(map_dir, "region-*", "block.json")))
    if which == "first":
        blocks += sorted(glob.glob(os.path.join(ROOT, "diffusion", "blocks", "innerstad", "band-*", "block.json")))
    blocks = [b for b in blocks if os.path.exists(os.path.join(os.path.dirname(b), "color.png"))]
    random.seed(7)
    rows = []
    with Pool(workers) as pool:
        for part in pool.imap_unordered(mb.block_job, blocks):
            rows.extend(part)
            print(f"windows {len(rows)}", flush=True)
        have = {(r["block"], r["x"], r["y"]): r["path"] for r in rows}
        pairs = [(p, have[(b, x + mb.STEP, y)]) for (b, x, y), p in sorted(have.items()) if (b, x + mb.STEP, y) in have]
        random.shuffle(pairs)
        pair_rows = pool.map(mb.pair_job, pairs[:600], chunksize=8)
    for row in rows:
        ox, oy = offsets.get(row["block"], (None, None))
        row["canvas"] = None if ox is None else [row["x"] + ox, row["y"] + oy]
    land = [r for r in rows if r["water"] < 0.05]
    out = {
        "map": name,
        "blocks": len(blocks),
        "windows": len(rows),
        "landWindows": len(land),
        "edgeCorr": mb.summary([r["edgeCorr"] for r in rows]),
        "edgeCorrLand": mb.summary([r["edgeCorr"] for r in land]),
        "flat8RedrawLand": mb.summary([r["flat8Redraw"] for r in land]),
        "flat8ColourLand": mb.summary([r["flat8Colour"] for r in land]),
        "colourShift": mb.summary([r["colourShift"] for r in rows]),
        "inventedOver2pct": sum(r["invented"] > 0.02 for r in rows),
        "inventedOver5pct": sum(r["invented"] > 0.05 for r in rows),
        "inventedOver10pct": sum(r["invented"] > 0.10 for r in rows),
        "lostOver2pct": sum(r["lost"] > 0.02 for r in rows),
        "lostOver10pct": sum(r["lost"] > 0.10 for r in rows),
        "edgeCorrUnder30": sum(r["edgeCorr"] < 0.30 for r in rows),
        "edgeCorrUnder40": sum(r["edgeCorr"] < 0.40 for r in rows),
        "pairs": len(pair_rows),
        "pairDisagree": mb.summary([r["disagree"] for r in pair_rows]),
        "pairSoftnessMid": mb.summary([r["softnessMid"] for r in pair_rows]),
        "pairEdgeVsCentre": mb.summary([r["edgeVsCentre"] for r in pair_rows]),
        "inventedList": sorted((r for r in rows if r["invented"] > 0.02), key=lambda r: -r["invented"]),
        "lowCorrList": sorted((r for r in rows if r["edgeCorr"] < 0.30), key=lambda r: r["edgeCorr"]),
    }
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(out, handle, indent=1)
    with open(out_path[:-5] + "-rows.json", "w", encoding="utf-8") as handle:
        json.dump(rows, handle)
    for key in ("map", "blocks", "windows", "landWindows", "edgeCorr", "edgeCorrLand", "flat8RedrawLand", "flat8ColourLand", "colourShift", "inventedOver2pct", "inventedOver5pct", "inventedOver10pct", "lostOver2pct", "lostOver10pct", "edgeCorrUnder30", "edgeCorrUnder40", "pairDisagree", "pairSoftnessMid", "pairEdgeVsCentre"):
        print(key, out[key], flush=True)


if __name__ == "__main__":
    main()
