"""E4, step 3: measure and lay out. v0 = in the map, v1 = v0 with the fill to the shore,
raw_* = the model's own drawing from a pre-painted input, v2_* = raw_* with the fill to the shore."""
import json, os, sys
import numpy as np
from PIL import Image
sys.path.insert(0, r"C:\Users\<user>\Documents\SimCIty-AIkarta\docs\forskning-5x")
from measure_baseline import corr, grad, luma
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from e4_prepare import WATER_COLOUR, water_texture

def stats(picture, colour, water):
    p = picture.astype(np.float32)
    g = grad(luma(p))
    cell = g.reshape(64, 16, 64, 16).mean(axis=(1, 3))
    wcell = water.reshape(64, 16, 64, 16).mean(axis=(1, 3))
    on_water = wcell > 0.95
    busy = float((cell[on_water] > 6).mean()) if on_water.any() else 0.0
    r, gr, b = p[..., 0], p[..., 1], p[..., 2]
    not_water = (gr > b + 5) | ((r + gr + b) / 3 > 150)
    land_on_water = float(not_water[water].mean()) if water.any() else 0.0
    # how well the land follows the colour image: edges at quarter size, land cells only
    small = lambda v: luma(v.astype(np.float32)).reshape(256, 4, 256, 4).mean(axis=(1, 3))
    ga, gb = grad(small(p)), grad(small(colour))
    land = water.reshape(256, 4, 256, 4).mean(axis=(1, 3)) < 0.1
    land_corr = corr(ga[land], gb[land]) if land.sum() > 200 else float("nan")
    return busy, land_on_water, land_corr

def main():
    windows = json.load(open(sys.argv[1]))
    root = sys.argv[2]
    names = ("v0", "v1", "raw_navy", "raw_fill", "v2_navy", "v2_fill")
    total = {n: [] for n in names}
    for w in windows:
        folder = os.path.join(root, f"{w['x']}_{w['y']}")
        load = lambda n: np.asarray(Image.open(os.path.join(folder, n + ".png")).convert("RGB")) if os.path.exists(os.path.join(folder, n + ".png")) else None
        colour = load("colour")
        alpha = np.asarray(Image.open(os.path.join(folder, "alpha.png")).convert("L"), dtype=np.float32)[..., None] / 255.0
        water = alpha[..., 0] > 0.5
        fill = WATER_COLOUR[None, None, :] + water_texture(1024, 1024, w["x"], w["y"])[..., None]
        pics = {n: load(n) for n in ("v0", "v1", "raw_navy", "raw_fill")}
        for n in ("navy", "fill"):
            if pics["raw_" + n] is not None:
                mixed = pics["raw_" + n].astype(np.float32) * (1 - alpha) + fill * alpha
                pics["v2_" + n] = np.clip(np.rint(mixed), 0, 255).astype(np.uint8)
                Image.fromarray(pics["v2_" + n], "RGB").save(os.path.join(folder, f"v2_{n}.png"))
        line = f"{w['x']:6d} {w['y']:6d} {w['kind']:8s} water {water.mean():.2f} |"
        for n in names:
            if pics.get(n) is None:
                continue
            busy, low, lc = stats(pics[n], colour, water)
            total[n].append((w["kind"], busy, low, lc))
            line += f" {n}: busy {busy:.3f} land-on-water {low:.3f} land corr {lc:.2f} |"
        print(line, flush=True)
        order = [("colour", colour)] + [(n, pics[n]) for n in ("v0", "v1", "raw_fill", "v2_fill") if pics.get(n) is not None]
        page = Image.new("RGB", (len(order) * 408 - 8, 400), (255, 255, 255))
        for k, (_, a) in enumerate(order):
            page.paste(Image.fromarray(a).resize((400, 400), Image.Resampling.LANCZOS), (k * 408, 0))
        page.save(os.path.join(root, f"sheet-{w['kind']}-{w['x']}-{w['y']}.jpg"), quality=88)
    for kind in ("flagged", "control"):
        print(kind)
        for n in names:
            rows = [t for t in total[n] if t[0] == kind]
            if rows:
                print(f"  {n:9s} busy on water {np.mean([t[1] for t in rows]):.3f}  land drawn on water {np.mean([t[2] for t in rows]):.3f}  land edge correlation {np.nanmean([t[3] for t in rows]):.3f}  (n={len(rows)})")

if __name__ == "__main__":
    main()
