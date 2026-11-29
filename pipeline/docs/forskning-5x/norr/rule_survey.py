"""What the second candidate (fine_rule.py) takes out of today's water mask, over every shore shot of the north grid.

usage: rule_survey.py <out dir> [sheets of 8, default 6]

Read-only on the project. Counts today's mask, the rule's mask and the smooth-only candidate's, and
lists the patches of 300 px or more that the rule no longer fills. A random draw of them, each with
a chance in proportion to its size, goes on sheets (plain render, and the patch outlined) to be
labelled by eye: is what the rule leaves unfilled land, or water?
"""
import json
import os
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path[:0] = [os.path.join(ROOT, "diffusion"), os.path.join(ROOT, "scripts"), os.path.dirname(os.path.abspath(__file__))]
Image.MAX_IMAGE_PIXELS = None
MAP = os.path.join(ROOT, "diffusion", "blocks", "stockholm-norr")
SHOTS = os.path.join(ROOT, "renderer", "boundary", "stockholm-shots-north.json")
MIN_PX = 300
PAD = 64
_maps = {}


def level_map():
    if not _maps:
        image = Image.open(os.path.join(MAP, "level-small.png"))
        image.load()
        _maps["level"] = image
    return _maps["level"]


def picture(grid_dir, cmin, rmax, x0, y0, x1, y1):
    from mapgrid import SHOT

    colour, high = Image.new("RGB", (x1 - x0, y1 - y0)), Image.new("L", (x1 - x0, y1 - y0))
    for sx in range(x0 // SHOT, (x1 - 1) // SHOT + 1):
        for sy in range(y0 // SHOT, (y1 - 1) // SHOT + 1):
            stem = os.path.join(grid_dir, f"shot_{cmin + sx}_{rmax - sy}")
            if os.path.exists(stem + "-color.png"):
                colour.paste(Image.open(stem + "-color.png").convert("RGB"), (sx * SHOT - x0, sy * SHOT - y0))
                high.paste(Image.open(stem + "-height.png").convert("L"), (sx * SHOT - x0, sy * SHOT - y0))
    return colour, np.asarray(high, dtype=np.float32)


def three(grid_dir, cmin, rmax, width, height, x0, y0, x1, y1):
    """Today's mask, the rule's and the smooth-only candidate's on a canvas rectangle, read with a pad around it."""
    import fine_rule as fr

    ax0, ay0, ax1, ay1 = max(x0 - PAD, 0), max(y0 - PAD, 0), min(x1 + PAD, width), min(y1 + PAD, height)
    colour, high = picture(grid_dir, cmin, rmax, ax0, ay0, ax1, ay1)
    level, around = fr.levels(level_map(), ax0, ay0, ax1, ay1)
    base, smooth, shaded = fr.water_parts(colour, high, level, around)
    inner = (slice(y0 - ay0, y1 - ay0), slice(x0 - ax0, x1 - ax0))
    return fr.tidy(base)[inner], fr.tidy(base & ~shaded)[inner], fr.tidy(smooth)[inner], colour.crop((x0 - ax0, y0 - ay0, x1 - ax0, y1 - ay0))


def one(job):
    import blend_map as bm

    grid_dir, cmin, rmax, width, height, col, row, x, y = job
    today, rule, cand, _ = three(grid_dir, cmin, rmax, width, height, x, y, x + 2048, y + 2048)
    out = []
    for rows, cols in bm.groups(today & ~rule):
        if len(rows) >= MIN_PX:
            out.append({"col": col, "row": row, "px": int(len(rows)), "x": x + int(cols[len(cols) // 2]), "y": y + int(rows[len(rows) // 2])})
    counts = [int(today.sum()), int(rule.sum()), int(cand.sum()), int((today & ~rule).sum()), int((rule & ~today).sum()), int((today & ~cand).sum()), int((rule & ~cand).sum())]
    return counts, out


def main():
    import blend_map as bm
    from mapgrid import Layout

    out_dir = sys.argv[1]
    sheets = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    os.makedirs(out_dir, exist_ok=True)
    layout = Layout(SHOTS)
    water = np.asarray(Image.open(os.path.join(MAP, "water-small.png"))) > 0
    common = (layout.grid_dir, layout.cmin, layout.rmax, layout.width, layout.height)
    jobs = []
    for col, row in sorted(layout.shots):
        if not os.path.exists(os.path.join(layout.grid_dir, f"shot_{col}_{row}.json")):
            continue
        x, y = layout.shot_origin(col, row)
        share = float(water[y // 8 : y // 8 + 256, x // 8 : x // 8 + 256].mean())
        if 0.02 < share < 0.95:
            jobs.append(common + (col, row, x, y))
    totals, regions = np.zeros(7, dtype=np.int64), []
    with Pool(6) as pool:
        for counts, found in pool.imap_unordered(one, jobs, chunksize=2):
            totals += np.array(counts)
            regions += found
    names = ["today", "rule", "smooth only", "today not rule", "rule not today", "today not smooth only", "rule not smooth only"]
    print(f"shots {len(jobs)}")
    for name, value in zip(names, totals):
        print(f"  {name:22s} {int(value):11d} px")
    print(f"  the rule takes out {totals[3] / totals[0] * 100:.2f}% of today's mask; of what the smooth-only candidate took out, it keeps {totals[6] / max(totals[5], 1) * 100:.1f}%")
    px = np.array([r["px"] for r in regions], dtype=np.float64)
    print(f"  patches of {MIN_PX} px or more taken out: {len(regions)} with {int(px.sum())} px; median {int(np.median(px))} px, largest {int(px.max())} px")
    rng = np.random.default_rng(23)
    pick = rng.choice(len(regions), min(sheets * 8, len(regions)), replace=False, p=px / px.sum())
    chosen = [regions[i] for i in pick]
    size, zoom = 256, 1.5
    cell = int(size * zoom)
    for n, region in enumerate(chosen):
        region["id"] = n
        region["crop"] = [min(max(region["x"] - size // 2, 0), layout.width - size), min(max(region["y"] - size // 2, 0), layout.height - size), size]
    with open(os.path.join(out_dir, "removed.json"), "w", encoding="utf-8") as handle:
        json.dump({"totals": dict(zip(names, (int(v) for v in totals))), "patches": len(regions), "chosen": chosen}, handle, indent=1)
    for s in range(0, len(chosen), 8):
        page = Image.new("RGB", (4 * cell + 12, 4 * (cell + 4)), (255, 255, 255))
        for k, region in enumerate(chosen[s : s + 8]):
            x0, y0, _ = region["crop"]
            today, rule, cand, colour = three(*common, x0, y0, x0 + size, y0 + size)
            mine = today & ~rule
            big = colour.resize((cell, cell), Image.Resampling.LANCZOS)
            area = np.asarray(Image.fromarray((mine * 255).astype(np.uint8)).resize((cell, cell), Image.Resampling.NEAREST)) > 0
            ring = area & ~bm.spread(area, 3, False)
            pixels = np.asarray(big).copy()
            pixels[ring] = (255, 230, 0)
            px0, py0 = (k % 2) * (2 * cell + 12), (k // 2) * (cell + 4)
            page.paste(big, (px0, py0))
            page.paste(Image.fromarray(pixels), (px0 + cell, py0))
            ImageDraw.Draw(page).text((px0 + 4, py0 + 4), f"{region['id']}  {region['px']} px", fill=(255, 255, 255))
        page.save(os.path.join(out_dir, f"removed-{s // 8}.jpg"), quality=90)
    print(f"{len(chosen)} chosen, sheets in {out_dir}")


if __name__ == "__main__":
    main()
