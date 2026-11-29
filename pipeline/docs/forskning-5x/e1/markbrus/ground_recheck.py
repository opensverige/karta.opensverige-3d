"""An own check of the ground-noise test (docs/forskning-5x/e1/markbrus): read-only, CPU only.

Per canvas: the pair measure of measure_baseline.py on the side-by-side pairs of the map's windows and
of the windows drawn with the noise fixed to the ground; the mean gradient of the two blended canvases
where one, two and four windows meet; the windows whose noise shift is 0, 0 against the map's; and
the test's "map" blend against the live tiles of the north-up map.
"""
import glob
import os
import sys

import numpy as np
from PIL import Image

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path[:0] = [os.path.join(ROOT, "docs", "forskning-5x")]
import measure_baseline as mb  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
DATA = os.path.join(ROOT, "docs", "forskning-5x", "e1", "markbrus", "data")
LIVE = os.path.join(ROOT, "tiles", "stockholm-norr_files", "18")
ANCHOR = (69632, 34816)
SIZE, WIN, STEP = 3328, 1024, 768


def places(folder):
    out = {}
    for path in glob.glob(os.path.join(folder, "w_*.png")):
        _, x, y = os.path.basename(path)[:-4].split("_")
        out[(int(x), int(y))] = path
    return out


def live_tiles(x0, y0, size):
    pic = Image.new("RGB", (size, size))
    for ty in range(y0 // 256, (y0 + size - 1) // 256 + 1):
        for tx in range(x0 // 256, (x0 + size - 1) // 256 + 1):
            path = os.path.join(LIVE, f"{tx}_{ty}.jpg")
            if os.path.exists(path):
                pic.paste(Image.open(path).convert("RGB"), (tx * 256 - x0, ty * 256 - y0))
    return np.asarray(pic).astype(np.float32)


over = np.zeros(SIZE, bool)
for start in (768, 1536, 2304):
    over[start : start + 256] = True
inner = np.zeros(SIZE, bool)
inner[256 : SIZE - 256] = True
ys, xs = np.meshgrid(over, over, indexing="ij")
iy, ix = np.meshgrid(inner, inner, indexing="ij")
zones = {"one window": ~ys & ~xs & iy & ix, "two meet": (ys ^ xs) & iy & ix, "four meet": ys & xs & iy & ix}

for name in ("hamn", "brygga", "skog", "villor"):
    folder = os.path.join(DATA, name)
    wins = {v: places(os.path.join(folder, v)) for v in ("map", "ground")}
    x0, y0 = min(p[0] for p in wins["map"]), min(p[1] for p in wins["map"])
    # the canvas origin is the first window of the 4 x 4 grid even when that window is water
    xs_all = sorted({p[0] for p in wins["map"]})
    ys_all = sorted({p[1] for p in wins["map"]})
    x0 = min(x0, xs_all[-1] - 3 * STEP)
    y0 = min(y0, ys_all[-1] - 3 * STEP)
    line = [f"{name}: {len(wins['map'])} map windows, {len(wins['ground'])} drawn, origin {x0},{y0}"]
    for v in ("map", "ground"):
        pairs = [(p, wins[v][(x + STEP, y)]) for (x, y), p in sorted(wins[v].items()) if (x + STEP, y) in wins[v]]
        rows = [mb.pair_job(j) for j in pairs]
        line.append(f"  {v}: {len(rows)} pairs, softnessMid {np.mean([r['softnessMid'] for r in rows]):.3f} ({min(r['softnessMid'] for r in rows):.3f}-{max(r['softnessMid'] for r in rows):.3f}), disagree {np.mean([r['disagree'] for r in rows]):.1f}")
    blends = {v: np.asarray(Image.open(os.path.join(folder, f"{v}-blend.png")).convert("RGB")).astype(np.float32) for v in ("map", "ground")}
    same = np.all(blends["map"] == blends["ground"], axis=2)
    grads = {v: mb.grad(mb.luma(blends[v])) for v in blends}
    h, w = grads["map"].shape
    # land: not the fill colour in either version (the fill is the same in both where it lies, so equal px far from land drop out)
    land = np.ones((h, w), bool)
    alpha_path = os.path.join(folder, "map-alpha.png")
    a_map = np.asarray(Image.open(alpha_path).convert("L").resize((SIZE, SIZE), Image.Resampling.BILINEAR))[:h, :w]
    a_gr = np.asarray(Image.open(os.path.join(folder, "ground-alpha.png")).convert("L").resize((SIZE, SIZE), Image.Resampling.BILINEAR))[:h, :w]
    land = (a_map == 0) & (a_gr == 0)
    parts = []
    for zone, mask in zones.items():
        m = mask[:h, :w] & land
        parts.append(f"{zone} {grads['ground'][m].mean() / max(grads['map'][m].mean(), 1e-6):.3f} (map {grads['map'][m].mean():.1f}, n {int(m.sum()) // 1000}k)")
    line.append("  blended canvas, mean gradient on land, ground over map: " + ", ".join(parts))
    line.append(f"  land share of the inner canvas {land[256:-256, 256:-256].mean():.3f}; px equal in both blends {same.mean():.3f}")
    for (x, y), path in sorted(wins["ground"].items()):
        shift = (((x - ANCHOR[0]) // 16) % 64, ((y - ANCHOR[1]) // 16) % 64)
        if shift == (0, 0):
            a = np.asarray(Image.open(path).convert("RGB")).astype(int)
            b = np.asarray(Image.open(wins["map"][(x, y)]).convert("RGB")).astype(int)
            line.append(f"  window {x},{y} has shift 0,0: mean difference from the map's window {np.abs(a - b).mean():.2f} of 255")
    live = live_tiles(x0, y0, SIZE)[:h, :w]
    d = np.abs(live - blends["map"]).mean(axis=2)
    line.append(f"  the test's map blend against the live tiles: mean difference {d[256:-256, 256:-256].mean():.2f} of 255 inside, 99th percentile {np.percentile(d[256:-256, 256:-256], 99):.1f}")
    # a window of the map against its copy in the test
    block_hits = 0
    for (x, y), path in list(sorted(wins["map"].items()))[:3]:
        block_hits += 1
    print("\n".join(line), flush=True)
