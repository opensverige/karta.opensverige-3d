"""Take windows out of a region's water windows and put them in a folder of their own to be drawn.

usage: python docs/goteborg/restore_water_windows.py <region> <x,y> [<x,y> ...]   (x, y as in the region's block.json)
Writes diffusion/blocks/goteborg-norr/<region>-add<n>/ with block.json and color.png; the dispatcher takes it as a new region.
"""
import json
import os
import shutil
import sys

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from mapgrid import Layout  # noqa: E402
from plan_regions import paste_region  # noqa: E402

M = os.path.join(ROOT, "diffusion", "blocks", "goteborg-norr")
region = sys.argv[1]
wanted = {tuple(map(int, a.split(","))) for a in sys.argv[2:]}
src = os.path.join(M, region)
block = json.load(open(os.path.join(src, "block.json"), encoding="utf-8"))
moved = [e for e in block["waterWindows"] if (e["x"], e["y"]) in wanted]
if len(moved) != len(wanted):
    raise SystemExit(f"{region}: {len(moved)} of {len(wanted)} are water windows there")
number = 1
while os.path.exists(os.path.join(M, f"{region}-add{number}", "block.json")):
    number += 1
dst = os.path.join(M, f"{region}-add{number}")
os.makedirs(dst, exist_ok=True)
if os.path.exists(os.path.join(src, "color.png")):
    shutil.copyfile(os.path.join(src, "color.png"), os.path.join(dst, "color.png"))
else:
    layout = Layout(os.path.join(ROOT, "renderer", "boundary", "goteborg", "goteborg-shots-north.json"))
    x0, y0 = block["offset"]["x"], block["offset"]["y"]
    paste_region(layout, (x0, y0, x0 + block["width"], y0 + block["height"]), "color", "RGB", layout.shots).save(os.path.join(dst, "color.png"), compress_level=4)
add = dict(block)
add["name"] = f"{region}-add{number}"
add["windows"] = moved
add["waterWindows"] = []
block["waterWindows"] = [e for e in block["waterWindows"] if (e["x"], e["y"]) not in wanted]
tmp = os.path.join(src, "block.json.tmp")
json.dump(block, open(tmp, "w", encoding="utf-8"), indent=1)
os.replace(tmp, os.path.join(src, "block.json"))
json.dump(add, open(os.path.join(dst, "block.json"), "w", encoding="utf-8"), indent=1)
print(f"{region}: {len(moved)} windows to {os.path.basename(dst)}; water windows left {len(block['waterWindows'])}")
