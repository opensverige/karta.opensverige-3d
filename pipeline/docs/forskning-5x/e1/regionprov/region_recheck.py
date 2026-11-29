"""An own check of the region trial (docs/forskning-5x/e1/regionprov): read-only, CPU only.

1. The option test: the saved windows of the seven runs compared as arrays.
2. Every planned window of both maps, the inner-city bands and the fix folders: the place in the noise
   that run_block.py / run_fix.py work out from block.json alone against the place counted from the
   anchor of the window grid in today's canvas.
3. Per trial region: the pair measure of measure_baseline.py on the side-by-side pairs, the mean gradient
   of the two blended regions where one, two and four windows meet (land only), and the windows whose
   noise shift is 0, 0 against the map's.
"""
import glob
import json
import os
import sys

import numpy as np
from PIL import Image

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path[:0] = [os.path.join(ROOT, "docs", "forskning-5x"), os.path.join(ROOT, "scripts")]
import measure_baseline as mb  # noqa: E402
from mapgrid import Layout, old_windows, region_blocks  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
TRIAL = os.path.join(ROOT, "docs", "forskning-5x", "e1", "regionprov")
WIN, STEP = 1024, 768


def arr(path):
    return np.asarray(Image.open(path).convert("RGB")).astype(np.int16)


def same(a, b):
    a, b = arr(a), arr(b)
    return "the same array" if np.array_equal(a, b) else f"DIFFERENT, mean {np.abs(a - b).mean():.2f} of 255"


def option_test():
    t = os.path.join(TRIAL, "optiontest")
    print("1. the option test")
    for name in sorted(os.listdir(t)):
        folder = os.path.join(t, name)
        if os.path.isdir(folder):
            print("  ", name, sorted(os.path.basename(p) for p in glob.glob(os.path.join(folder, "windows", "*.png"))))
    morning = os.path.join(ROOT, "docs", "forskning-5x", "e1", "markbrus", "data", "hamn")
    # block folders list the windows from the block offset 84224,36352; fix folders in canvas pixels
    for (bx, by), (cx, cy) in (((0, 0), (84224, 36352)), ((768, 1536), (84992, 37888))):
        b = lambda run: os.path.join(t, run, "windows", f"w_{bx}_{by}.png")  # noqa: E731
        f = lambda run: os.path.join(t, run, "windows", f"w_{cx}_{cy}.png")  # noqa: E731
        shift = ((cx // 16) % 64, (cy // 16) % 64)
        print(f"   window {cx},{cy} shift {shift}:")
        print("     run_block as it was / as it is, option off:", same(b("block-before"), b("block-off")))
        print("     run_fix as it was / as it is, option off:  ", same(f("fix-before"), f("fix-off")))
        print("     run_block option on / option off:           ", same(b("block-on"), b("block-off")))
        print("     run_block env / flag:                       ", same(b("block-env"), b("block-on")))
        print("     run_fix on / run_block on:                  ", same(f("fix-on"), b("block-on")))
        print("     run_block on / the morning's ground window: ", same(b("block-on"), os.path.join(morning, "ground", f"w_{cx}_{cy}.png")))
        print("     run_block off / the map's window:           ", same(b("block-off"), os.path.join(morning, "map", f"w_{cx}_{cy}.png")))


def places():
    print("2. the place in the noise of every planned window")
    total = 0
    for map_name, shots in (("stockholm-norr", "stockholm-shots-north.json"), ("stockholm", "stockholm-shots.json")):
        layout = Layout(os.path.join(ROOT, "renderer", "boundary", shots))
        ax, ay = layout.anchor_x, layout.anchor_y
        map_dir = os.path.join(ROOT, "diffusion", "blocks", map_name)
        placed = {os.path.normpath(b["dir"]): b for b in region_blocks(map_dir, layout)}
        ok = bad = off16 = offgrid = 0
        shifts = {}
        for path in sorted(glob.glob(os.path.join(map_dir, "region-*", "block.json"))):
            raw = json.load(open(path, encoding="utf-8"))
            if "offset" not in raw:
                print("   NO OFFSET:", path)
                continue
            where = placed[os.path.normpath(os.path.dirname(path))]["offset"]
            for e in raw["windows"]:
                mx, my = raw["offset"]["x"] + e["x"], raw["offset"]["y"] + e["y"]  # as run_block.py counts
                off16 += bool(mx % 16 or my % 16)
                mine = ((mx // 16) % 64, (my // 16) % 64)
                x, y = where["x"] + e["x"], where["y"] + e["y"]  # where the blend puts it today
                theirs = (((x - ax) // 16) % 64, ((y - ay) // 16) % 64)
                offgrid += bool((x - ax) % STEP or (y - ay) % STEP)
                ok += mine == theirs
                bad += mine != theirs
                shifts[mine] = shifts.get(mine, 0) + 1
        total += ok + bad
        print(f"   {map_name}: region windows {ok + bad}, same place {ok}, another {bad}, not on whole cells {off16}, off the window grid {offgrid}, "
              f"shifts {len(shifts)}, with shift 0,0: {shifts.get((0, 0), 0)}; anchor {ax},{ay} (mod 1024: {ax % 1024},{ay % 1024})")
        if layout.reuse:
            drawn, _ = old_windows(layout)
            ok = bad = zero = 0
            by_file = {os.path.normpath(p): place for place, p in drawn.items()}
            for path in sorted(glob.glob(os.path.join(ROOT, "diffusion", "blocks", layout.reuse, "band-*", "block.json"))):
                raw = json.load(open(path, encoding="utf-8"))
                if "offset" not in raw:
                    print("   NO OFFSET:", path)
                    continue
                for e in raw["windows"]:
                    mine = (((raw["offset"]["x"] + e["x"]) // 16) % 64, ((raw["offset"]["y"] + e["y"]) // 16) % 64)
                    x, y = by_file[os.path.normpath(os.path.join(os.path.dirname(path), "windows", f"w_{e['x']}_{e['y']}.png"))]
                    theirs = (((x - ax) // 16) % 64, ((y - ay) // 16) % 64)
                    ok += mine == theirs
                    bad += mine != theirs
                    zero += mine == (0, 0)
            total += ok + bad
            print(f"   {map_name}: inner-city band windows {ok + bad}, same place {ok}, another {bad}, with shift 0,0: {zero}")
        for path in sorted(glob.glob(os.path.join(ROOT, "diffusion", "blocks", f"{map_name}-fix-*", "block.json"))):
            raw = json.load(open(path, encoding="utf-8"))
            ok = bad = off16 = 0
            for e in raw["windows"]:
                off16 += bool(e["x"] % 16 or e["y"] % 16)
                mine = ((e["x"] // 16) % 64, (e["y"] // 16) % 64)
                theirs = (((e["x"] - ax) // 16) % 64, ((e["y"] - ay) // 16) % 64)
                ok += mine == theirs
                bad += mine != theirs
            print(f"   {os.path.basename(os.path.dirname(path))}: fix windows {ok + bad}, same place {ok}, another {bad}, not on whole cells {off16}; keys of a window: {sorted(raw['windows'][0])}")
    print(f"   windows in the plans of both maps: {total}")


def region(name):
    folder = os.path.join(TRIAL, name)
    block = json.load(open(os.path.join(folder, "block.json"), encoding="utf-8"))
    ox, oy = block["offset"]["x"], block["offset"]["y"]
    wins = {}
    for v, sub in (("map", "map"), ("ground", "windows")):
        wins[v] = {}
        for path in glob.glob(os.path.join(folder, sub, "w_*.png")):
            _, x, y = os.path.basename(path)[:-4].split("_")
            wins[v][(int(x), int(y))] = path
    print(f"3. {name}: {block['name']} of {block['grid']}, offset {ox},{oy}, {len(block['windows'])} planned, {len(wins['map'])} map windows, {len(wins['ground'])} drawn")
    listed = {(e["x"], e["y"]) for e in block["windows"]}
    print(f"   drawn windows not in the plan: {len(set(wins['ground']) - listed)}, planned and not drawn: {len(listed - set(wins['ground']))}")
    for v in ("map", "ground"):
        pairs = [(p, wins[v][(x + STEP, y)]) for (x, y), p in sorted(wins[v].items()) if (x + STEP, y) in wins[v]]
        rows = [mb.pair_job(j) for j in pairs]
        s = np.array([r["softnessMid"] for r in rows])
        print(f"   {v}: {len(rows)} side-by-side pairs (water not left out), softnessMid {s.mean():.3f} ({s.min():.3f}-{s.max():.3f}), under 0.90: {int((s < 0.90).sum())}, disagree {np.mean([r['disagree'] for r in rows]):.1f}")
    blends = {v: np.asarray(Image.open(os.path.join(folder, f"{v}-blend.png")).convert("RGB")).astype(np.float32) for v in ("map", "ground")}
    h, w = blends["map"].shape[:2]
    grads = {v: mb.grad(mb.luma(blends[v])) for v in blends}
    gh, gw = grads["map"].shape
    alphas = [np.asarray(Image.open(os.path.join(folder, f"{v}-alpha.png")).convert("L").resize((w, h), Image.Resampling.BILINEAR))[:gh, :gw] for v in ("map", "ground")]
    land = (alphas[0] == 0) & (alphas[1] == 0)
    # how many of the region's own windows cover each pixel
    cover = np.zeros((h, w), np.uint8)
    for (x, y) in wins["ground"]:
        cover[y : y + WIN, x : x + WIN] += 1
    cover = cover[:gh, :gw]
    inner = np.zeros((gh, gw), bool)
    inner[256 : gh - 256, 256 : gw - 256] = True
    parts = []
    for label, n in (("one window", 1), ("two meet", 2), ("four meet", 4)):
        m = (cover == n) & land & inner
        parts.append(f"{label} {grads['ground'][m].mean() / max(grads['map'][m].mean(), 1e-6):.3f} (n {int(m.sum()) // 1000}k)")
    print("   blended region, mean gradient on land inside the outer 256 px, new over map: " + ", ".join(parts))
    print(f"   blend {w} x {h}; land share inside {land[inner].mean():.3f}")
    zero, rest = [], []
    for (x, y), path in sorted(wins["ground"].items()):
        d = float(np.abs(arr(path) - arr(wins["map"][(x, y)])).mean())
        if (((ox + x) // 16) % 64, ((oy + y) // 16) % 64) == (0, 0):
            zero.append(d)
        else:
            rest.append(d)
    print(f"   windows with shift 0,0 against the map's: {len(zero)} windows, {min(zero):.2f} to {max(zero):.2f} of 255; the others {np.mean(rest):.1f} ({min(rest):.1f}-{max(rest):.1f})")


if __name__ == "__main__":
    what = sys.argv[1:] or ["option", "places", "prov-norr", "prov-forsta"]
    for item in what:
        if item == "option":
            option_test()
        elif item == "places":
            places()
        else:
            region(item)
        sys.stdout.flush()
