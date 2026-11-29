"""Where today's water test and the smooth-render candidate disagree, as connected patches, with sheets to label by eye.

usage: disputed.py <out dir> [sheets of 8, default 6]

Read-only on the project. Per shore shot of the north grid: the mask of today's test and of the
candidate (both as in the blend, before the feather), and the patches today's test fills that the
candidate does not. regions.json lists every patch of 300 px or more; sheet-<n>.jpg shows the chosen
ones, plain render and the same with the patch outlined, 64 m across, enlarged 1.5 times.
"""
import json
import os
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path[:0] = [os.path.join(ROOT, "diffusion"), os.path.join(ROOT, "scripts"), os.path.dirname(os.path.abspath(__file__))]
Image.MAX_IMAGE_PIXELS = None
MAP = os.path.join(ROOT, "diffusion", "blocks", "stockholm-norr")
SHOTS = os.path.join(ROOT, "renderer", "boundary", "stockholm-shots-north.json")
MIN_PX = 300
_maps = {}


def maps():
    if not _maps:
        for key in ("water", "deep", "level"):
            image = Image.open(os.path.join(MAP, f"{key}-small.png"))
            image.load()
            _maps[key] = image
    return _maps


def masks(colour, high, level):
    """Today's mask and the candidate's for one picture, as fine_alpha and fine_candidate make them."""
    import blend_map as bm
    from fine_candidate import GROW, SMOOTH_BOX, SMOOTH_STD, local_std

    rough = local_std(np.asarray(colour, dtype=np.float32).mean(axis=2), SMOOTH_BOX)
    rgb = np.asarray(colour.filter(ImageFilter.BoxBlur(1)), dtype=np.float32)
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    base = (level > 0) & (blue > red + 6) & (blue > green - 4) & ((red + green + blue) / 3 < 95) & (np.abs(high - level) <= bm.FINE_LEVEL_SPAN)
    today = bm.spread(bm.spread(base, 7, True), 7, False)
    today = bm.spread(bm.spread(today, 5, False), 5, True)
    cand = bm.spread(base & (rough < SMOOTH_STD), GROW, True) & base
    cand = bm.spread(bm.spread(cand, 7, True), 7, False) & base | cand
    cand = bm.spread(bm.spread(cand, 5, False), 5, True)
    return base, today, cand, rough


def picture(layout, x0, y0, size):
    """Colour, height and level of a canvas square, read from the shots and the 1/8 level map."""
    import blend_map as bm
    from mapgrid import SHOT

    colour, high = Image.new("RGB", (size, size)), Image.new("L", (size, size))
    for sx in range(x0 // SHOT, (x0 + size - 1) // SHOT + 1):
        for sy in range(y0 // SHOT, (y0 + size - 1) // SHOT + 1):
            stem = os.path.join(layout.grid_dir, f"shot_{layout.cmin + sx}_{layout.rmax - sy}")
            if os.path.exists(stem + "-color.png"):
                colour.paste(Image.open(stem + "-color.png").convert("RGB"), (sx * SHOT - x0, sy * SHOT - y0))
                high.paste(Image.open(stem + "-height.png").convert("L"), (sx * SHOT - x0, sy * SHOT - y0))
    level = bm.upsample(maps()["level"], x0, y0, x0 + size, y0 + size, Image.Resampling.NEAREST).astype(np.float32)
    return colour, np.asarray(high, dtype=np.float32), level


def one(job):
    import blend_map as bm

    grid_dir, col, row, x, y = job
    level = bm.upsample(maps()["level"], x, y, x + 2048, y + 2048, Image.Resampling.NEAREST).astype(np.float32)
    colour = Image.open(os.path.join(grid_dir, f"shot_{col}_{row}-color.png")).convert("RGB")
    high = np.asarray(Image.open(os.path.join(grid_dir, f"shot_{col}_{row}-height.png")).convert("L"), dtype=np.float32)
    base, today, cand, rough = masks(colour, high, level)
    out = []
    for rows, cols in bm.groups(today & ~cand):
        if len(rows) >= MIN_PX:
            out.append({"col": col, "row": row, "px": int(len(rows)), "x": x + int(cols[len(cols) // 2]), "y": y + int(rows[len(rows) // 2]),
                        "std9": round(float(rough[rows, cols].mean()), 2)})
    return col, row, int(today.sum()), int(cand.sum()), out


def main():
    import blend_map as bm
    from mapgrid import Layout

    out_dir = sys.argv[1]
    sheets = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    os.makedirs(out_dir, exist_ok=True)
    layout = Layout(SHOTS)
    water = np.asarray(Image.open(os.path.join(MAP, "water-small.png"))) > 0
    jobs = []
    for col, row in sorted(layout.shots):
        if not os.path.exists(os.path.join(layout.grid_dir, f"shot_{col}_{row}.json")):
            continue
        x, y = layout.shot_origin(col, row)
        share = float(water[y // 8 : y // 8 + 256, x // 8 : x // 8 + 256].mean())
        if 0.02 < share < 0.95:
            jobs.append((layout.grid_dir, col, row, x, y))
    regions, today_px, cand_px = [], 0, 0
    with Pool(6) as pool:
        for col, row, t, c, found in pool.imap_unordered(one, jobs, chunksize=2):
            today_px += t
            cand_px += c
            regions += found
    regions.sort(key=lambda r: (-r["px"], r["col"], r["row"]))
    total = sum(r["px"] for r in regions)
    print(f"shots {len(jobs)}, today's mask {today_px} px, candidate {cand_px} px, patches of {MIN_PX} px or more: {len(regions)} with {total} px")
    # the chosen ones: the largest (at most two per shot), then a random draw of the rest
    chosen, per_shot = [], {}
    for region in regions:
        key = (region["col"], region["row"])
        if per_shot.get(key, 0) < 2 and len(chosen) < sheets * 4:
            chosen.append(region)
            per_shot[key] = per_shot.get(key, 0) + 1
    rest = [r for r in regions if r not in chosen]
    rng = np.random.default_rng(5)
    chosen += [rest[i] for i in rng.choice(len(rest), min(sheets * 4, len(rest)), replace=False)]
    size, zoom = 256, 1.5
    cell = int(size * zoom)
    for n, region in enumerate(chosen):
        region["id"] = n
        region["crop"] = [min(max(region["x"] - size // 2, 0), layout.width - size), min(max(region["y"] - size // 2, 0), layout.height - size), size]
    with open(os.path.join(out_dir, "regions.json"), "w", encoding="utf-8") as handle:
        json.dump({"all": regions, "chosen": chosen}, handle, indent=1)
    for s in range(0, len(chosen), 8):
        page = Image.new("RGB", (4 * cell + 12, 4 * (cell + 4)), (255, 255, 255))
        for k, region in enumerate(chosen[s : s + 8]):
            x0, y0, _ = region["crop"]
            colour, high, level = picture(layout, x0, y0, size)
            base, today, cand, rough = masks(colour, high, level)
            mine = today & ~cand
            big = colour.resize((cell, cell), Image.Resampling.LANCZOS)
            area = np.asarray(Image.fromarray((mine * 255).astype(np.uint8)).resize((cell, cell), Image.Resampling.NEAREST)) > 0
            ring = area & ~bm.spread(area, 3, False)
            pixels = np.asarray(big).copy()
            pixels[ring] = (255, 230, 0)
            px, py = (k % 2) * (2 * cell + 12), (k // 2) * (cell + 4)
            page.paste(big, (px, py))
            page.paste(Image.fromarray(pixels), (px + cell, py))
            ImageDraw.Draw(page).text((px + 4, py + 4), f"{region['id']}  {region['px']} px  std {region['std9']}", fill=(255, 255, 255))
        page.save(os.path.join(out_dir, f"sheet-{s // 8}.jpg"), quality=90)
    print(f"{len(chosen)} chosen, sheets in {out_dir}")


if __name__ == "__main__":
    main()
