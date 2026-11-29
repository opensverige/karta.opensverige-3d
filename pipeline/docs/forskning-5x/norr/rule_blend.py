"""Blend small squares of the north map four ways and put them side by side: old fill, today's test, the rule, the rule with the model's vote.

usage: rule_blend.py <out dir> <name:x,y> [more]     x,y is the centre of a 1024 px square in the north canvas

Read-only on the project. The blend is the one of diffusion/blend_map.py (same weights, light
windows, old fill, water fill with its texture), done for a square instead of a chunk. Windows come
from diffusion/blocks/stockholm-norr, and from prov-norr where the map has none yet.
Writes <name>.png per way in the out dir, sheet-<n>.jpg (render, today's test, rule, vote; the middle
512 px) and prints how much each way fills.
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(ROOT, "diffusion"), os.path.join(ROOT, "scripts"), HERE]
import blend_map as bm  # noqa: E402
import fine_rule as fr  # noqa: E402
from mapgrid import WIN, Layout, region_blocks  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
MAP = os.path.join(ROOT, "diffusion", "blocks", "stockholm-norr")
SHOTS = os.path.join(ROOT, "renderer", "boundary", "stockholm-shots-north.json")
SIZE = 1024
WAYS = ("old", "today", "rule", "vote", "vote2", "vote3")


def main():
    global MAP, SHOTS
    first = "--first" in sys.argv  # the first direction (diffusion/blocks/stockholm) instead of north up
    if first:
        sys.argv.remove("--first")
        MAP = os.path.join(ROOT, "diffusion", "blocks", "stockholm")
        SHOTS = os.path.join(ROOT, "renderer", "boundary", "stockholm-shots.json")
    out_dir = sys.argv[1]
    os.makedirs(out_dir, exist_ok=True)
    sites = []
    for text in sys.argv[2:]:
        name, where = text.split(":")
        sites.append((name,) + tuple(int(v) for v in where.split(",")))
    layout = Layout(SHOTS)
    state = dict(map_dir=MAP, width=layout.width, height=layout.height, grid_dir=layout.grid_dir, cmin=layout.cmin, rmax=layout.rmax)
    for key in ("deep", "level", "water"):
        image = Image.open(os.path.join(MAP, f"{key}-small.png"))
        image.load()
        state[key] = image
    water_small = np.asarray(state["water"]) > 0
    windows = {}
    if first:
        from mapgrid import old_windows

        windows.update(old_windows(layout)[0])
    for block in ([] if first else json.load(open(os.path.join(HERE, "north-blocks.json"), encoding="utf-8"))) + region_blocks(MAP, layout):
        for entry in block["windows"]:
            path = os.path.join(block["dir"], "windows", f"w_{entry['x']}_{entry['y']}.png")
            if os.path.exists(path):
                windows[(entry["x"] + block["offset"]["x"], entry["y"] + block["offset"]["y"])] = path
    weight = bm.window_weight()
    rows = []
    for name, cx, cy in sites:
        x0, y0 = cx - SIZE // 2, cy - SIZE // 2
        x1, y1 = x0 + SIZE, y0 + SIZE
        acc = np.zeros((SIZE, SIZE, 3), dtype=np.float32)
        wsum = np.zeros((SIZE, SIZE, 1), dtype=np.float32)
        for (wx, wy), path in windows.items():
            if wx < x1 and wx + WIN > x0 and wy < y1 and wy + WIN > y0:
                share = float(water_small[wy // 8 : (wy + WIN) // 8, wx // 8 : (wx + WIN) // 8].mean())
                light = float(np.clip((bm.LIGHT_FROM - share) / bm.LIGHT_SPAN, bm.LIGHT_MIN, 1.0))
                pixels = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)
                ax, bx, ay, by = max(wx, x0), min(wx + WIN, x1), max(wy, y0), min(wy + WIN, y1)
                part = weight[ay - wy : by - wy, ax - wx : bx - wx] * light
                acc[ay - y0 : by - y0, ax - x0 : bx - x0] += pixels[ay - wy : by - wy, ax - wx : bx - wx] * part
                wsum[ay - y0 : by - y0, ax - x0 : bx - x0] += part
        drawn = wsum[..., 0] > 0
        if drawn.mean() < 0.999:
            print(f"{name}: only {drawn.mean() * 100:.0f}% of the square is drawn yet, skipped")
            continue
        image = acc / np.maximum(wsum, 1e-6)
        deep = bm.upsample(state["deep"], x0, y0, x1, y1, Image.Resampling.BILINEAR).astype(np.float32) / 255.0
        fill = bm.WATER_COLOUR[None, None, :] + bm.water_texture(SIZE, SIZE, x0, y0)[..., None]
        today_alpha, zone = fr.fine_alpha_vote(state, x0, y0, x1, y1)
        alphas = {"old": deep}
        zone2 = 0.0
        if today_alpha is None:
            alphas.update(today=deep, rule=deep, vote=deep, vote2=deep, vote3=deep)
        else:
            alphas["today"] = np.maximum(deep, bm.fine_alpha(state, x0, y0, x1, y1))
            alphas["rule"] = np.maximum(deep, fr.fine_alpha(state, x0, y0, x1, y1))
            alphas["vote"] = np.maximum(deep, today_alpha * (1.0 - zone * (1.0 - fr.model_water(image))))
            fr.ALL_NEAR_TALL = True
            all_alpha, all_zone = fr.fine_alpha_vote(state, x0, y0, x1, y1)
            fr.ALL_NEAR_TALL = False
            alphas["vote2"] = np.maximum(deep, all_alpha * (1.0 - all_zone * (1.0 - fr.model_water(image))))
            joined_alpha, joined_zone = fr.fine_alpha_connected(state, x0, y0, x1, y1)
            alphas["vote3"] = np.maximum(deep, joined_alpha * (1.0 - joined_zone * (1.0 - fr.model_water(image))))
            zone2 = float(joined_zone.mean())
        colour = bm.shots_canvas(state, x0, y0, x1, y1, "color", "RGB", (x0, y0, x1, y1))
        pictures = {"render": colour}
        for way in WAYS:
            alpha = alphas[way][..., None]
            out = np.clip(np.rint(image * (1.0 - alpha) + fill * alpha), 0, 255).astype(np.uint8)
            pictures[way] = Image.fromarray(out, "RGB")
            pictures[way].save(os.path.join(out_dir, f"{name}-{way}.png"))
        colour.save(os.path.join(out_dir, f"{name}-render.png"))
        Image.fromarray(np.clip(image, 0, 255).astype(np.uint8), "RGB").save(os.path.join(out_dir, f"{name}-model.png"))
        filled = {way: float(alphas[way].mean()) for way in WAYS}
        print(f"{name} ({cx},{cy}): filled share old {filled['old']:.3f}, today {filled['today']:.3f}, rule {filled['rule']:.3f}, vote {filled['vote']:.3f}, vote2 {filled['vote2']:.3f}, vote3 {filled['vote3']:.3f} (its zone {zone2:.3f})"
              + ("" if zone is None else f"; zone the model decides {float(zone.mean()):.3f}, of which it fills {float((zone * fr.model_water(image)).sum() / max(zone.sum(), 1)):.2f}"))
        rows.append((name, pictures))
    box = (256, 256, 768, 768)
    for s in range(0, len(rows), 4):
        page = Image.new("RGB", (4 * 388 - 4, len(rows[s : s + 4]) * 388 - 4), (255, 255, 255))
        for r, (name, pictures) in enumerate(rows[s : s + 4]):
            for k, way in enumerate(("render", "today", "rule", "vote")):
                page.paste(pictures[way].crop(box).resize((384, 384), Image.Resampling.LANCZOS), (k * 388, r * 388))
            ImageDraw.Draw(page).text((4, r * 388 + 4), name, fill=(255, 255, 255))
        page.save(os.path.join(out_dir, f"sheet-{s // 4}.jpg"), quality=92)


if __name__ == "__main__":
    main()
