"""Count grid shots whose outermost column or row has no ground (height 0) where the next one in has.

usage: edge_slivers.py <first|north> [out json]

Read-only. A shot's height PNG reads 0 where the renderer drew no ground and the colour PNG shows the
backdrop there. Found 11 Nov on the north map at the border of shots 4,-1 and 5,-1: one column, 905 rows.
Per shot and side: the number of px along that side with height 0 while the px 8 further in is not 0,
and how many columns or rows deep the gap goes at most.
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))


def look(path):
    high = np.asarray(Image.open(path).convert("L"))
    found = {}
    sides = {"left": high, "right": high[:, ::-1], "top": high.T, "bottom": high.T[:, ::-1]}
    for side, view in sides.items():
        gap = (view[:, 0] == 0) & (view[:, 8] > 0)
        if gap.sum() >= 20:
            deep = int((view[gap][:, :8] == 0).sum(axis=1).max())
            found[side] = [int(gap.sum()), deep]
    return os.path.basename(path), found


def main():
    from mapgrid import Layout

    which = sys.argv[1]
    layout = Layout(os.path.join(ROOT, "renderer", "boundary", "stockholm-shots.json" if which == "first" else "stockholm-shots-north.json"))
    paths = sorted(os.path.join(layout.grid_dir, n) for n in os.listdir(layout.grid_dir) if n.endswith("-height.png"))
    with ProcessPoolExecutor(4) as pool:
        rows = [(name, found) for name, found in pool.map(look, paths, chunksize=16) if found]
    total = {}
    for name, found in rows:
        for side, (count, deep) in found.items():
            entry = total.setdefault(side, [0, 0, 0])
            entry[0] += 1
            entry[1] += count
            entry[2] = max(entry[2], deep)
    print(f"{which}: {len(paths)} height shots in {layout.grid_dir}, {len(rows)} with a side without ground on 20 px or more")
    for side, (shots, px, deep) in sorted(total.items()):
        print(f"  {side}: {shots} shots, {px} px along the side in all, at most {deep} px deep")
    rows.sort(key=lambda row: -max(v[0] for v in row[1].values()))
    for name, found in rows[:12]:
        print("  " + name + ": " + ", ".join(f"{side} {count} px, {deep} deep" for side, (count, deep) in found.items()))
    if len(sys.argv) > 2:
        with open(sys.argv[2], "w", encoding="utf-8") as handle:
            json.dump(dict(rows), handle, indent=0)


if __name__ == "__main__":
    main()
