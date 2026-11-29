"""Add shots that were looked at by eye to the checked list.

usage: python docs/goteborg/approve_shots.py all | <c,r> [<c,r> ...]
"all" takes every shot of goteborg-rerender.json (the ones the last check held back).
"""
import json
import os
import sys

B = r"C:\Users\<user>\Documents\SimCIty-AIkarta\renderer\boundary\goteborg"
checked_path = os.path.join(B, "goteborg-checked.json")
checked = {tuple(s) for s in json.load(open(checked_path))["shots"]}
if sys.argv[1] == "all":
    add = [tuple(s) for s in json.load(open(os.path.join(B, "goteborg-rerender.json")))["shots"]]
else:
    add = [tuple(map(int, a.split(","))) for a in sys.argv[1:]]
checked |= set(add)
log = os.path.join(B, "goteborg-approved-by-eye.json")
seen = json.load(open(log)) if os.path.exists(log) else []
json.dump(sorted(set(map(tuple, seen)) | set(add)), open(log, "w"))
json.dump({"grid": "goteborg-grid-north", "shots": sorted(list(s) for s in checked)}, open(checked_path, "w"))
print("approved", len(add), "checked in all", len(checked))
