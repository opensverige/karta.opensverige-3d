"""verify_live.py -- the tiles in the viewer against what was checked before the full blend. Reads only.

A  my single-chunk tiles of 19:06-19:14 against the live top level, byte for byte
B  the pyramid: number of tiles per map against a full pyramid, oldest and newest file
C  lower levels: tiles made again from the four above them as level_row does, byte for byte
D  my trial squares (new fill, PNG) against the live top level
"""
import io
import math
import os
import random
import sys
import time

import numpy as np
from PIL import Image

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
SCRATCH = r"C:\Users\<user>\AppData\Local\Temp\claude\54f3c1e162f7af18\dd4542aa-0c06-483c-bff8-664f225b868e\scratchpad\water2"  # the trial tiles and squares of 11 Nov 19:00-19:14
TILE = 256
BACKGROUND = None
sys.path.insert(0, os.path.join(ROOT, "diffusion"))
import blend_map as bm  # noqa: E402

MAPS = {
    "first": (os.path.join(ROOT, "tiles", "stockholm-kommun_files"), 155648, 77824),
    "north": (os.path.join(ROOT, "tiles", "stockholm-norr_files"), 147456, 71680),
}


def same_bytes(mine_dir, live_dir, label):
    same = differ = absent = 0
    worst = []
    for name in os.listdir(mine_dir):
        if not name.endswith(".jpg"):
            continue
        live = os.path.join(live_dir, name)
        if not os.path.exists(live):
            absent += 1
            continue
        a, b = open(os.path.join(mine_dir, name), "rb").read(), open(live, "rb").read()
        if a == b:
            same += 1
        else:
            differ += 1
            d = np.abs(np.asarray(Image.open(io.BytesIO(a)).convert("RGB"), dtype=np.int16) - np.asarray(Image.open(io.BytesIO(b)).convert("RGB"), dtype=np.int16)).max(axis=2)
            worst.append((int((d > 30).sum()), float(d.mean()), name))
    print(f"A {label}: {same} byte for byte the same, {differ} differ, {absent} not in the live folder")
    if worst:
        worst.sort(reverse=True)
        print("   differing tiles, px over 30 levels / mean difference / tile: " + "; ".join(f"{a} / {b:.2f} / {c}" for a, b, c in worst[:8]))
        chunks = sorted({(int(n.split("_")[0]) // 16, int(n.split("_")[1].split(".")[0]) // 16) for _, _, n in worst})
        print(f"   chunks with differing tiles: {chunks}")


def pyramid(which):
    folder, width, height = MAPS[which]
    expect, total, oldest, newest = 0, 0, 1e18, 0
    lw, lh = width, height
    top = max(int(v) for v in os.listdir(folder))
    lines = []
    for level in range(top, -1, -1):
        want = math.ceil(lw / TILE) * math.ceil(lh / TILE)
        have = 0
        with os.scandir(os.path.join(folder, str(level))) as it:
            for entry in it:
                if entry.name.endswith(".jpg"):
                    have += 1
                    m = entry.stat().st_mtime
                    oldest, newest = min(oldest, m), max(newest, m)
        expect += want
        total += have
        if want != have:
            lines.append(f"level {level}: {have} of {want}")
        lw, lh = max(1, math.ceil(lw / 2)), max(1, math.ceil(lh / 2))
    stamp = lambda t: time.strftime("%H:%M:%S", time.localtime(t))
    print(f"B {which}: top level {top}, {total} tiles, a full pyramid has {expect}; oldest file {stamp(oldest)}, newest {stamp(newest)}" + ("; " + ", ".join(lines) if lines else "; every level full"))


def lower(which, per_level):
    folder, width, height = MAPS[which]
    background = tuple(int(v) for v in bm.BACKGROUND)
    top = max(int(v) for v in os.listdir(folder))
    rng = random.Random(7)
    lw, lh = width, height
    same = differ = 0
    bad = []
    for level in range(top - 1, -1, -1):
        pw, ph = lw, lh
        lw, lh = max(1, math.ceil(pw / 2)), max(1, math.ceil(ph / 2))
        above, here = os.path.join(folder, str(level + 1)), os.path.join(folder, str(level))
        cols, rows = math.ceil(lw / TILE), math.ceil(lh / TILE)
        every = [(tx, ty) for ty in range(rows) for tx in range(cols)]
        for tx, ty in every if len(every) <= per_level else rng.sample(every, per_level):
            mw, mh = min(2 * TILE, pw - 2 * tx * TILE), min(2 * TILE, ph - 2 * ty * TILE)
            mosaic = Image.new("RGB", (mw, mh), background)
            for dy in (0, 1):
                for dx in (0, 1):
                    child = os.path.join(above, f"{2 * tx + dx}_{2 * ty + dy}.jpg")
                    if os.path.exists(child):
                        mosaic.paste(Image.open(child), (dx * TILE, dy * TILE))
            tile = mosaic.resize((max(1, math.ceil(mw / 2)), max(1, math.ceil(mh / 2))), Image.Resampling.BOX)
            buffer = io.BytesIO()
            tile.save(buffer, "JPEG", quality=90, subsampling=0)
            if buffer.getvalue() == open(os.path.join(here, f"{tx}_{ty}.jpg"), "rb").read():
                same += 1
            else:
                differ += 1
                bad.append(f"{level}/{tx}_{ty}")
    print(f"C {which}: {same + differ} lower-level tiles made again from the level above ({per_level} per level at random, whole levels where they have fewer): {same} byte for byte the same, {differ} differ" + (" " + " ".join(bad[:10]) if bad else ""))


def cut(folder, x, y, w, h):
    pic = Image.new("RGB", (w, h))
    for ty in range(y // TILE, (y + h - 1) // TILE + 1):
        for tx in range(x // TILE, (x + w - 1) // TILE + 1):
            path = os.path.join(folder, f"{tx}_{ty}.jpg")
            if os.path.exists(path):
                pic.paste(Image.open(path).convert("RGB"), (tx * TILE - x, ty * TILE - y))
    return pic


def squares():
    live = os.path.join(MAPS["first"][0], "18")
    rows = []
    for folder, shift in (("blend-first", 0), ("blend-e4", 26624)):
        for name in sorted(os.listdir(os.path.join(SCRATCH, folder))):
            if not name.endswith("-vote3.png"):
                continue
            x, y = (int(v) for v in name[1:].split("-")[0].split("_"))
            y += shift
            trial = np.asarray(Image.open(os.path.join(SCRATCH, folder, name)).convert("RGB"), dtype=np.int16)
            morning = np.asarray(Image.open(os.path.join(SCRATCH, folder, name.replace("vote3", "today"))).convert("RGB"), dtype=np.int16)
            now = np.asarray(cut(live, x, y, trial.shape[1], trial.shape[0]), dtype=np.int16)
            d_new = np.abs(now - trial).max(axis=2)
            d_old = np.abs(now - morning).max(axis=2)
            changed = np.abs(trial - morning).max(axis=2) > 30
            rows.append((name.split("-")[0], x, y, int((d_new > 30).sum()), float(d_new.mean()), int((d_old > 30).sum()), int(changed.sum()), int((changed & (d_new <= 30)).sum())))
    print("D first map, 1024 px squares: live tiles against my trial of the new fill and against the morning's fill")
    print("   square (corner in today's canvas): px over 30 levels from the new-fill trial, mean difference; px over 30 from the morning's fill; of the px where trial and morning differ, how many the live tiles have the trial's way")
    for name, x, y, a, m, b, c, e in rows:
        print(f"   {name} ({x},{y}): {a} px, {m:.2f}; {b} px; {e} of {c}")
    print(f"   sum over {len(rows)} squares: {sum(r[3] for r in rows)} px from the trial, {sum(r[5] for r in rows)} px from the morning's fill; {sum(r[7] for r in rows)} of {sum(r[6] for r in rows)} changed px follow the trial")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "ABCD"
    if "A" in what:
        same_bytes(os.path.join(SCRATCH, "tiles-vote"), os.path.join(MAPS["first"][0], "18"), "first map, 7 chunks blended one by one 19:06-19:09")
        same_bytes(os.path.join(SCRATCH, "trial-main", "t_files", "18"), os.path.join(MAPS["first"][0], "18"), "first map, one chunk through main() 19:14")
        same_bytes(os.path.join(SCRATCH, "tiles-north-vote"), os.path.join(MAPS["north"][0], "18"), "north map, one chunk 19:07 (the draw was not finished then)")
    if "B" in what:
        pyramid("first")
        pyramid("north")
    if "C" in what:
        lower("first", 150)
        lower("north", 150)
    if "D" in what:
        squares()
