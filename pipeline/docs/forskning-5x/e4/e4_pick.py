"""Pick the E4 test windows: the water-heavy flagged ones, the kept one, and controls that are fine today."""
import glob, json, os, sys
ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from mapgrid import Layout
rows = json.load(open(sys.argv[1]))
layout = Layout(os.path.join(ROOT, "renderer", "boundary", "stockholm-shots.json"))
off = {}
for p in glob.glob(os.path.join(ROOT, "diffusion", "blocks", "stockholm", "region-*", "block.json")):
    b = json.load(open(p, encoding="utf-8")); off[b["name"]] = (b["offset"]["x"], b["offset"]["y"])
for p in glob.glob(os.path.join(ROOT, "diffusion", "blocks", "innerstad", "band-*", "block.json")):
    b = json.load(open(p, encoding="utf-8")); off[b["name"]] = (layout.old_x + b["offset"]["x"], layout.old_y + b["offset"]["y"])
by = {(r["block"], r["x"], r["y"]): r for r in rows}
want = [("region-2-7", 16896, 0), ("region-1-6", 26112, 768), ("innerstad-band-0", 13056, 0), ("innerstad-band-0", 17664, 1536), ("innerstad-band-0", 14592, 768), ("region-0-11", 16128, 768), ("region-3-1", 3072, 2304), ("region-3-1", 2304, 0), ("region-2-12", 0, 768)]
out = []
for key in want:
    r = by.get(key)
    if r is None:
        print("missing", key); continue
    out.append({"kind": "flagged", "block": key[0], "x": off[key[0]][0] + key[1], "y": off[key[0]][1] + key[2], "file": os.path.relpath(r["path"], ROOT).replace(os.sep, "/"), "water": r["water"], "invented": round(r["invented"], 3)})
# controls: shore windows that follow the colour image well today, busy ones first
ok = [r for r in rows if 0.25 <= r["water"] <= 0.7 and r["invented"] < 0.002 and r["lost"] < 0.002 and r["edgeCorr"] > 0.72]
ok.sort(key=lambda r: -r["energyColour"])
seen = set()
for r in ok:
    cell = (off[r["block"]][0] + r["x"]) // 8192, (off[r["block"]][1] + r["y"]) // 8192
    if cell in seen: continue
    seen.add(cell)
    out.append({"kind": "control", "block": r["block"], "x": off[r["block"]][0] + r["x"], "y": off[r["block"]][1] + r["y"], "file": os.path.relpath(r["path"], ROOT).replace(os.sep, "/"), "water": r["water"], "invented": round(r["invented"], 3)})
    if sum(o["kind"] == "control" for o in out) == 4: break
json.dump(out, open(sys.argv[2], "w"), indent=1)
for o in out: print(o)
