"""E4, step 4: can the neighbours supply the land? Blend the footprint of each flagged window three ways.

  now       the weights of diffusion/blend_map.py
  nowfill   the same, then the water fill laid to the shore with the fine mask
  ctx       windows that are mostly water count for little where another window covers the same
            ground, then the fill to the shore
"""
import glob, json, os, sys
import numpy as np
from PIL import Image, ImageFilter
ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "docs", "forskning-5x"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mapgrid import WIN, STEP, Layout
from measure_baseline import corr, grad, luma
from e4_prepare import MARGIN, WATER_COLOUR, fine_mask, from_shots, spread, water_texture

Image.MAX_IMAGE_PIXELS = None

def window_weight():
    edge = (WIN - 512) // 2
    ramp = np.linspace(0.0, 1.0, edge + 1, dtype=np.float32)[1:]
    line = np.ones(WIN, dtype=np.float32)
    line[:edge] = ramp
    line[-edge:] = ramp[::-1]
    return np.maximum(line[:, None] * line[None, :], 1e-3)[:, :, None]

def main():
    rows = json.load(open(sys.argv[1]))
    tests = [w for w in json.load(open(sys.argv[2])) if w["kind"] == "flagged"]
    out_root = sys.argv[3]
    layout = Layout(os.path.join(ROOT, "renderer", "boundary", "stockholm-shots.json"))
    small = Image.open(os.path.join(ROOT, "diffusion", "blocks", "stockholm", "water-small.png")).convert("L")
    off = {}
    for p in glob.glob(os.path.join(ROOT, "diffusion", "blocks", "stockholm", "region-*", "block.json")):
        b = json.load(open(p, encoding="utf-8")); off[b["name"]] = (b["offset"]["x"], b["offset"]["y"])
    for p in glob.glob(os.path.join(ROOT, "diffusion", "blocks", "innerstad", "band-*", "block.json")):
        b = json.load(open(p, encoding="utf-8")); off[b["name"]] = (layout.old_x + b["offset"]["x"], layout.old_y + b["offset"]["y"])
    where = {(off[r["block"]][0] + r["x"], off[r["block"]][1] + r["y"]): r["path"] for r in rows if r["block"] in off}

    def mask_for(x, y, m):
        x0, y0 = max(x - m, 0), max(y - m, 0)
        x1, y1 = min(x + WIN + m, layout.width), min(y + WIN + m, layout.height)
        colour = from_shots(layout, x0, y0, x1, y1, "color", "RGB")
        height = from_shots(layout, x0, y0, x1, y1, "height", "L")
        part = small.crop((x0 // 8, y0 // 8, -(-x1 // 8), -(-y1 // 8)))
        part = part.resize((part.width * 8, part.height * 8), Image.Resampling.NEAREST)
        left, top = x0 - (x0 // 8) * 8, y0 - (y0 // 8) * 8
        coarse = np.asarray(part.crop((left, top, left + (x1 - x0), top + (y1 - y0)))) > 127
        water, _ = fine_mask(colour, height, coarse)
        box = (x - x0, y - y0, x - x0 + WIN, y - y0 + WIN)
        inner = spread(water, 5, False)
        alpha = np.asarray(Image.fromarray((inner * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.5)).crop(box), dtype=np.float32)[..., None] / 255.0
        return np.asarray(colour.crop(box)), water[box[1]:box[3], box[0]:box[2]], alpha

    weight = window_weight()
    summary = {"now": [], "nowfill": [], "ctx": []}
    for t in tests:
        x, y = t["x"], t["y"]
        colour, water, alpha = mask_for(x, y, MARGIN)
        acc = {"now": np.zeros((WIN, WIN, 3), np.float32), "ctx": np.zeros((WIN, WIN, 3), np.float32)}
        wsum = {"now": np.zeros((WIN, WIN, 1), np.float32), "ctx": np.zeros((WIN, WIN, 1), np.float32)}
        shares = {}
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                wx, wy = x + a * STEP, y + b * STEP
                if (wx, wy) not in where:
                    continue
                pic = np.asarray(Image.open(where[(wx, wy)]).convert("RGB"), dtype=np.float32)
                _, wwater, _ = mask_for(wx, wy, 32)
                share = float(wwater.mean())
                shares[(a, b)] = round(share, 2)
                factor = float(np.clip((0.95 - share) / 0.25, 0.02, 1.0))
                ax, bx = max(wx, x), min(wx + WIN, x + WIN)
                ay, by = max(wy, y), min(wy + WIN, y + WIN)
                src = (slice(ay - wy, by - wy), slice(ax - wx, bx - wx))
                dst = (slice(ay - y, by - y), slice(ax - x, bx - x))
                acc["now"][dst] += pic[src] * weight[src]
                wsum["now"][dst] += weight[src]
                acc["ctx"][dst] += pic[src] * weight[src] * factor
                wsum["ctx"][dst] += weight[src] * factor
        fill = WATER_COLOUR[None, None, :] + water_texture(WIN, WIN, x, y)[..., None]
        now = acc["now"] / np.maximum(wsum["now"], 1e-6)
        ctx = acc["ctx"] / np.maximum(wsum["ctx"], 1e-6)
        pics = {"now": now, "nowfill": now * (1 - alpha) + fill * alpha, "ctx": ctx * (1 - alpha) + fill * alpha}
        small_l = lambda v: luma(v.astype(np.float32)).reshape(256, 4, 256, 4).mean(axis=(1, 3))
        land = water.reshape(256, 4, 256, 4).mean(axis=(1, 3)) < 0.1
        gc = grad(small_l(colour))
        centre = np.zeros((WIN, WIN), bool); centre[256:768, 256:768] = True
        land_px = ~water
        line = f"{x:6d} {y:6d} water {water.mean():.2f} land in the middle 512 px {float((land_px & centre).sum()) / max(int(land_px.sum()), 1):.2f} neighbours {len(shares) - 1} |"
        for n, p in pics.items():
            lc = corr(grad(small_l(p))[land], gc[land]) if land.sum() > 200 else float("nan")
            summary[n].append(lc)
            line += f" {n} {lc:.2f}"
        print(line, flush=True)
        page = Image.new("RGB", (4 * 408 - 8, 400), (255, 255, 255))
        for k, a in enumerate((colour, pics["now"], pics["nowfill"], pics["ctx"])):
            page.paste(Image.fromarray(np.clip(np.rint(a), 0, 255).astype(np.uint8)).resize((400, 400), Image.Resampling.LANCZOS), (k * 408, 0))
        page.save(os.path.join(out_root, f"blend-{x}-{y}.jpg"), quality=88)
    for n, v in summary.items():
        print(n, "mean land edge correlation", round(float(np.nanmean(v)), 3))

if __name__ == "__main__":
    main()
