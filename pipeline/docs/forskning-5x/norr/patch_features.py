"""What the disputed patches look like in numbers, and what the model drew there.

usage: patch_features.py <dir with regions.json> <ids, comma separated, for the sheet>

Per chosen crop: the pixels today's test fills and the smooth-render candidate does not, their
colour, roughness and height against the water level in the render, and the colour of the model's
own drawing there (the windows of diffusion/blocks/stockholm-norr, blended as in the map, no fill).
Writes features.json and look-<n>.jpg (render, the model's drawing, the patch tinted) in the dir.
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path[:0] = [os.path.join(ROOT, "diffusion"), os.path.join(ROOT, "scripts"), os.path.dirname(os.path.abspath(__file__))]
import blend_map as bm  # noqa: E402
from disputed import MAP, SHOTS, masks, picture  # noqa: E402
from mapgrid import WIN, Layout, region_blocks  # noqa: E402

EXTRA = [{"id": 100, "crop": [72172, 38372, 256], "px": 0, "std9": 0, "note": "the quay west of the railway bridge at Gamla Stan"}]


def all_windows(layout):
    windows = {}
    for block in region_blocks(MAP, layout):
        ox, oy = block["offset"]["x"], block["offset"]["y"]
        for entry in block["windows"]:
            windows[(entry["x"] + ox, entry["y"] + oy)] = os.path.join(block["dir"], "windows", f"w_{entry['x']}_{entry['y']}.png")
    return windows


def drawn(windows, x0, y0, size, weight):
    """The model's drawing of a canvas square, blended from the windows that exist. Also the share covered."""
    acc = np.zeros((size, size, 3), dtype=np.float32)
    wsum = np.zeros((size, size, 1), dtype=np.float32)
    for (wx, wy), path in windows.items():
        if wx < x0 + size and wx + WIN > x0 and wy < y0 + size and wy + WIN > y0 and os.path.exists(path):
            pixels = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)
            ax, bx, ay, by = max(wx, x0), min(wx + WIN, x0 + size), max(wy, y0), min(wy + WIN, y0 + size)
            part = weight[ay - wy : by - wy, ax - wx : bx - wx]
            acc[ay - y0 : by - y0, ax - x0 : bx - x0] += pixels[ay - wy : by - wy, ax - wx : bx - wx] * part
            wsum[ay - y0 : by - y0, ax - x0 : bx - x0] += part
    return acc / np.maximum(wsum, 1e-6), wsum[..., 0] > 0


def main():
    folder = sys.argv[1]
    show = [int(v) for v in sys.argv[2].split(",")] if len(sys.argv) > 2 else []
    layout = Layout(SHOTS)
    windows = all_windows(layout)
    weight = bm.window_weight()
    chosen = json.load(open(os.path.join(folder, "regions.json"), encoding="utf-8"))["chosen"] + EXTRA
    rows, panels = [], {}
    for region in chosen:
        x0, y0, size = region["crop"]
        colour, high, level = picture(layout, x0, y0, size)
        base, today, cand, rough = masks(colour, high, level)
        patch = today & ~cand
        rgb = np.asarray(colour.filter(ImageFilter.BoxBlur(1)), dtype=np.float32)
        model, covered = drawn(windows, x0, y0, size, weight)
        row = {"id": region["id"], "crop": region["crop"], "patchPx": int(patch.sum()), "covered": round(float(covered.mean()), 2)}
        if patch.any():
            step = (high - level)[patch]
            row.update(
                render=[round(float(v), 1) for v in rgb[patch].mean(axis=0)],
                std9=round(float(rough[patch].mean()), 1),
                stdMedian=round(float(np.median(rough[patch])), 1),
                heights={str(k): round(float((step == k).mean()), 2) for k in (-3, -2, -1, 0, 1, 2, 3)},
            )
            if covered[patch].any():
                m = model[patch & covered]
                row["model"] = [round(float(v), 1) for v in m.mean(axis=0)]
                row["modelBlue"] = round(float(((m[:, 2] - m[:, 0] > 50) & (m[:, 1] - m[:, 0] > 25)).mean()), 2)
        if cand.any():
            row["waterRender"] = [round(float(v), 1) for v in rgb[cand].mean(axis=0)]
            row["waterHeights"] = {str(k): round(float(((high - level)[cand] == k).mean()), 2) for k in (-2, -1, 0, 1, 2, 3)}
            if covered[cand].any():
                m = model[cand & covered]
                row["waterModel"] = [round(float(v), 1) for v in m.mean(axis=0)]
                row["waterModelBlue"] = round(float(((m[:, 2] - m[:, 0] > 50) & (m[:, 1] - m[:, 0] > 25)).mean()), 2)
        rows.append(row)
        if region["id"] in show:
            tint = np.asarray(colour, dtype=np.float32).copy()
            tint[patch] = tint[patch] * 0.45 + np.array([255.0, 60.0, 60.0]) * 0.55
            panels[region["id"]] = (colour, Image.fromarray(np.clip(model, 0, 255).astype(np.uint8)), Image.fromarray(tint.astype(np.uint8)))
    with open(os.path.join(folder, "features.json"), "w", encoding="utf-8") as handle:
        json.dump(rows, handle, indent=1)
    for row in rows:
        print(row["id"], row["patchPx"], "render", row.get("render"), "std", row.get("std9"), row.get("stdMedian"), "h", row.get("heights"),
              "| model", row.get("model"), "blue", row.get("modelBlue"), "| water render", row.get("waterRender"), "model", row.get("waterModel"), "blue", row.get("waterModelBlue"), "cov", row["covered"])
    for s in range(0, len(show), 6):
        ids = [i for i in show[s : s + 6] if i in panels]
        page = Image.new("RGB", (3 * 384 + 8, len(ids) * 388), (255, 255, 255))
        for k, i in enumerate(ids):
            for p, img in enumerate(panels[i]):
                page.paste(img.resize((384, 384), Image.Resampling.LANCZOS), (p * 388, k * 388))
            ImageDraw.Draw(page).text((4, k * 388 + 4), str(i), fill=(255, 255, 255))
        page.save(os.path.join(folder, f"look-{s // 6}.jpg"), quality=90)


if __name__ == "__main__":
    main()
