"""Keep only the windows of a fix that lie on a filled shot edge: the others get "now": "keep"."""
import json, os, shutil, sys
sys.path.insert(0, os.path.join(os.getcwd(), "scripts"))
from mapgrid import SHOT, Layout
fix_dir = sys.argv[1]
block_path = os.path.join(fix_dir, "block.json")
if not os.path.exists(os.path.join(fix_dir, "block-as-planned.json")):
    shutil.copyfile(block_path, os.path.join(fix_dir, "block-as-planned.json"))
block = json.load(open(block_path, encoding="utf-8"))
layout = Layout(block["shotsFile"])
gaps = []  # canvas rectangles that were filled
for col, row in block["fixedShots"]:
    meta = json.load(open(os.path.join(block["fixedGridDir"], f"shot_{col}_{row}.json"), encoding="utf-8"))
    sx, sy = layout.shot_origin(col, row)
    for side, found in meta["edgeFilled"].items():
        assert side in ("left", "right"), side
        x0 = sx if side == "left" else sx + SHOT - found["deepest"]
        for first, last in found["runs"]:
            gaps.append((x0, sy + first, x0 + found["deepest"], sy + last + 1, (col, row)))
win = block["window"]
count = {"draw": 0, "keep": 0, "water": 0}
per_shot = {}
for entry in block["windows"]:
    x, y = entry["x"], entry["y"]
    hit = [g for g in gaps if g[0] < x + win and g[2] > x and g[1] < y + win and g[3] > y]
    if entry["now"] == "draw" and not hit:
        entry["now"] = "keep"
    count[entry["now"]] += 1
    if entry["now"] == "draw":
        for shot in sorted({g[4] for g in hit}):
            per_shot[shot] = per_shot.get(shot, 0) + 1
json.dump(block, open(block_path, "w", encoding="utf-8"), indent=1)
print(f"{len(gaps)} filled runs; windows: {count['draw']} to draw, {count['keep']} kept as they are, {count['water']} water")
print("windows to draw per shot:", ", ".join(f"{c},{r}: {n}" for (c, r), n in sorted(per_shot.items())))
missing = [s for s in map(tuple, block["fixedShots"]) if s not in per_shot]
print("shots whose filled edge lies in no drawn window:", missing)
