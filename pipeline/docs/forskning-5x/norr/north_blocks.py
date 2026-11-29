import glob, json, os, re, sys
sys.path.insert(0, r"C:\Users\<user>\Documents\SimCIty-AIkarta\scripts")
from mapgrid import ROOT, Layout
L = Layout(os.path.join(ROOT, "renderer", "boundary", "stockholm-shots-north.json"))
folder = os.path.join(ROOT, "diffusion", "blocks", "prov-norr")
ox, oy = L.shot_origin(0, -1)
wins = []
for p in sorted(glob.glob(os.path.join(folder, "windows", "w_*.png"))):
    x, y = (int(v) for v in re.match(r"w_(\d+)_(\d+)\.png", os.path.basename(p)).groups())
    wins.append({"x": x, "y": y})
on_grid = all((w["x"] + ox - L.gx0) % 768 == 0 and (w["y"] + oy - L.gy0) % 768 == 0 for w in wins)
block = {"name": "prov-norr", "dir": folder, "grid": L.grid, "offset": {"x": ox, "y": oy}, "windows": wins, "waterWindows": []}
json.dump([block], open(sys.argv[1], "w", encoding="utf-8"), indent=1)
xs = [w["x"] + ox for w in wins]; ys = [w["y"] + oy for w in wins]
print("canvas", L.width, L.height, "offset", ox, oy, "windows", len(wins), "on the north window grid:", on_grid)
print("box", min(xs), min(ys), max(xs) + 1024, max(ys) + 1024)
