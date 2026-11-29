"""An own check of the E1 numbers: read-only, CPU only.

The pair measure of measure_baseline.py on the six side-by-side pairs of each run, and the mean
gradient of each blended canvas where one, two and four windows meet, against the map's way.
"""
import os
import sys

import numpy as np
from PIL import Image

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path[:0] = [os.path.join(ROOT, "docs", "forskning-5x")]
import measure_baseline as mb  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
DATA = os.path.join(ROOT, "docs", "forskning-5x", "e1", "data")
RUNS = ["baseline", "baseline-tiled-noise", "joint-tiled", "baseline-canvas-noise", "joint"]
POS = [0, 768, 1536]

over = np.zeros(2560, bool)
over[768:1024] = True
over[1536:1792] = True
core = np.zeros(2560, bool)  # the middle 64 px of each overlap
core[864:928] = True
core[1632:1696] = True
ys, xs = np.meshgrid(over, over, indexing="ij")
cy, cx = np.meshgrid(core, core, indexing="ij")
zones = {
    "one window": ~ys & ~xs,
    "two meet": ys ^ xs,
    "four meet": ys & xs,
    "two meet, middle 64 px": (cy & ~xs) | (cx & ~ys),
}

energy = {}
for run in RUNS:
    folder = os.path.join(DATA, run)
    pairs = [(os.path.join(folder, f"w_{x}_{y}.png"), os.path.join(folder, f"w_{x + 768}_{y}.png")) for y in POS for x in POS[:2]]
    rows = [mb.pair_job(p) for p in pairs]
    g = mb.grad(mb.luma(np.asarray(Image.open(os.path.join(folder, "canvas.png")).convert("RGB")).astype(np.float32)))
    energy[run] = {name: float(g[mask[: g.shape[0], : g.shape[1]]].mean()) for name, mask in zones.items()}
    print(f"{run}: softnessMid {np.mean([r['softnessMid'] for r in rows]):.3f} ({min(r['softnessMid'] for r in rows):.3f}-{max(r['softnessMid'] for r in rows):.3f}), disagree {np.mean([r['disagree'] for r in rows]):.1f}, canvas {g.shape}")
print()
print("mean gradient of the blended canvas, in times the map's way (baseline):")
for run in RUNS[1:]:
    print(f"  {run}: " + ", ".join(f"{name} {energy[run][name] / energy['baseline'][name]:.3f}" for name in zones))
print("the map's way, absolute: " + ", ".join(f"{name} {energy['baseline'][name]:.2f}" for name in zones))
a = np.asarray(Image.open(os.path.join(DATA, "baseline", "w_0_0.png")))
b = np.asarray(Image.open(os.path.join(DATA, "baseline-tiled-noise", "w_0_0.png")))
print("first window, map's way against tiled noise: identical" if np.array_equal(a, b) else f"first window differs, mean {np.abs(a.astype(int) - b).mean():.3f}")
live = os.path.join(ROOT, "diffusion", "blocks", "stockholm-norr", "region-0--1", "windows")
for x, y in ((0, 768), (768, 1536)):
    path = os.path.join(live, f"w_{x}_{y}.png")
    if os.path.exists(path):
        m = np.asarray(Image.open(path).convert("RGB")).astype(int)
        t = np.asarray(Image.open(os.path.join(DATA, "baseline", f"w_{x}_{y - 768}.png")).convert("RGB")).astype(int)
        print(f"map window {x},{y} against the test's own drawing of it: mean difference {np.abs(m - t).mean():.2f} of 255")
    else:
        print("no map window at", path)
