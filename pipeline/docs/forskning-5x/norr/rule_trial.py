"""Try rules for the fine water mask on the labelled crops.

usage: rule_trial.py <dir with regions.json> [ids for the sheet]

The rule tried: water is what today's test takes, except rough pixels with something tall close by
(a shadow needs something that casts it). Smooth pixels, and rough ones with nothing tall near, stay.
Printed per crop: how much of the disputed patch (today's test fills it, the smooth-only candidate
does not) each setting still fills. LABELS are from looking at the render (sheets of disputed.py).
"""
import json
import os
import sys

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageDraw, ImageFilter

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path[:0] = [os.path.join(ROOT, "diffusion"), os.path.join(ROOT, "scripts"), os.path.dirname(os.path.abspath(__file__))]
import blend_map as bm  # noqa: E402
from disputed import SHOTS, picture  # noqa: E402
from fine_candidate import GROW, SMOOTH_BOX, SMOOTH_STD, local_std  # noqa: E402
from mapgrid import Layout  # noqa: E402
from patch_features import EXTRA  # noqa: E402

PAD = 128
WATER = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 14, 15, 16, 17, 18, 19, 20, 22, 23, 24, 25, 26, 27, 29, 31, 32, 34, 36, 37, 41, 42, 47]
LAND = [38, 39, 44, 45, 100]
SETTINGS = [(4, 17, 0.0), (4, 33, 0.0), (4, 49, 0.0), (4, 65, 0.0), (4, 33, 0.05), (4, 65, 0.05), (4, 97, 0.05), (6, 33, 0.0), (6, 65, 0.0), (6, 65, 0.05)]


def share(mask, box):
    """Share of True in a box around each pixel, as a row pass and a column pass."""
    plane = torch.from_numpy(np.ascontiguousarray(mask)).float()[None, None]
    plane = F.avg_pool2d(plane, (1, box), 1, (0, box // 2), count_include_pad=False)
    return F.avg_pool2d(plane, (box, 1), 1, (box // 2, 0), count_include_pad=False)[0, 0].numpy()


def parts(colour, high, level):
    rough = local_std(np.asarray(colour, dtype=np.float32).mean(axis=2), SMOOTH_BOX)
    rgb = np.asarray(colour.filter(ImageFilter.BoxBlur(1)), dtype=np.float32)
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    near = level > 0
    base = near & (blue > red + 6) & (blue > green - 4) & ((red + green + blue) / 3 < 95) & (np.abs(high - level) <= bm.FINE_LEVEL_SPAN)
    grown = bm.spread(base & (rough < SMOOTH_STD), GROW, True) & base
    return base, grown


def finish(water):
    water = bm.spread(bm.spread(water, 7, True), 7, False)
    return bm.spread(bm.spread(water, 5, False), 5, True)


def rule(base, grown, high, around, above, box, least):
    """Today's test minus rough pixels with tall things near: more than `least` of a box is `above` metres over the water."""
    tall = (around > 0) & (high - around >= above)
    close = share(tall, box) > least
    return grown | (base & ~close)


def wide_level(level):
    """The water level, carried 48 px out from where the 1/8 map has one, so that ground beside the water can be compared with it."""
    plane = torch.from_numpy(np.ascontiguousarray(level))[None, None]
    plane = F.max_pool2d(plane, (1, 97), 1, (0, 48))
    return np.where(level > 0, level, F.max_pool2d(plane, (97, 1), 1, (48, 0))[0, 0].numpy())


def main():
    folder = sys.argv[1]
    show = [int(v) for v in sys.argv[2].split(",")] if len(sys.argv) > 2 else []
    layout = Layout(SHOTS)
    chosen = json.load(open(os.path.join(folder, "regions.json"), encoding="utf-8"))["chosen"] + EXTRA
    kept = {}
    panels = {}
    for region in chosen:
        x0, y0, size = region["crop"]
        px0, py0 = max(x0 - PAD, 0), max(y0 - PAD, 0)
        big = min(size + 2 * PAD, layout.width - px0, layout.height - py0)
        colour, high, level = picture(layout, px0, py0, big)
        base, grown = parts(colour, high, level)
        inner = (slice(y0 - py0, y0 - py0 + size), slice(x0 - px0, x0 - px0 + size))
        today, cand = finish(base), finish(grown)
        patch = (today & ~cand)[inner]
        if not patch.any():
            continue
        row = []
        results = {}
        around = wide_level(level)
        for setting in SETTINGS:
            water = finish(rule(base, grown, high, around, *setting))
            results[setting] = water
            row.append(float((water[inner] & patch).sum()) / float(patch.sum()))
        kept[region["id"]] = (int(patch.sum()), row)
        if region["id"] in show:
            def tinted(mask):
                pixels = np.asarray(colour, dtype=np.float32)[inner].copy()
                pixels[mask[inner]] = pixels[mask[inner]] * 0.5 + np.array([0.0, 200.0, 255.0]) * 0.5
                return Image.fromarray(pixels.astype(np.uint8))
            panels[region["id"]] = [Image.fromarray(np.asarray(colour)[inner]), tinted(today), tinted(results[SETTINGS[SHEET]]), tinted(cand)]
    print("settings (metres above, box px, least share):", SETTINGS)
    for tag, ids in (("water", WATER), ("land", LAND), ("unclear", [i for i in kept if i not in WATER and i not in LAND])):
        print(tag)
        total = np.zeros(len(SETTINGS))
        area = 0
        for i in ids:
            if i in kept:
                px, row = kept[i]
                print(f"  {i:3d} {px:6d} px  " + " ".join(f"{v:5.2f}" for v in row))
                total += np.array(row) * px
                area += px
        print(f"  all {area:7d} px  " + " ".join(f"{v:5.2f}" for v in total / max(area, 1)))
        print("  mean per crop    " + " ".join(f"{np.mean([kept[i][1][k] for i in ids if i in kept]):5.2f}" for k in range(len(SETTINGS))))
    for s in range(0, len(show), 5):
        ids = [i for i in show[s : s + 5] if i in panels]
        page = Image.new("RGB", (4 * 324, len(ids) * 324), (255, 255, 255))
        for k, i in enumerate(ids):
            for p, img in enumerate(panels[i]):
                page.paste(img.resize((320, 320), Image.Resampling.LANCZOS), (p * 324, k * 324))
            ImageDraw.Draw(page).text((4, k * 324 + 4), str(i), fill=(255, 255, 255))
        page.save(os.path.join(folder, f"rule-{s // 5}.jpg"), quality=90)


SHEET = int(os.environ.get("RULE_SHEET", "5"))

if __name__ == "__main__":
    main()
