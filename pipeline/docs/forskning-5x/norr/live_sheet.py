"""live_sheet.py <first|north> <blend dir> <out prefix> [rows per sheet]
Per square of rule_blend.py: the 384 px patch where the live tiles differ most from the morning's fill,
at full size: Google's render, the model's own drawing, the morning's fill, the tiles in the viewer now."""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
which, folder, prefix = sys.argv[1:4]
per = int(sys.argv[4]) if len(sys.argv) > 4 else 4
live = os.path.join(ROOT, "tiles", "stockholm-kommun_files" if which == "first" else "stockholm-norr_files", "18")
P = 384


def cut(x, y, w, h):
    pic = Image.new("RGB", (w, h))
    for ty in range(y // 256, (y + h - 1) // 256 + 1):
        for tx in range(x // 256, (x + w - 1) // 256 + 1):
            path = os.path.join(live, f"{tx}_{ty}.jpg")
            if os.path.exists(path):
                pic.paste(Image.open(path).convert("RGB"), (tx * 256 - x, ty * 256 - y))
    return pic


rows = []
for name in sorted(n[: -len("-render.png")] for n in os.listdir(folder) if n.endswith("-render.png")):
    x0, y0 = (int(v) for v in name[1:].split("_"))
    pics = {way: Image.open(os.path.join(folder, f"{name}-{way}.png")).convert("RGB") for way in ("render", "model", "today", "vote3")}
    pics["live"] = cut(x0, y0, 1024, 1024)
    off = int((np.abs(np.asarray(pics["live"], dtype=np.int16) - np.asarray(pics["vote3"], dtype=np.int16)).max(axis=2) > 30).sum())
    diff = (np.abs(np.asarray(pics["live"], dtype=np.int16) - np.asarray(pics["today"], dtype=np.int16)).max(axis=2) > 20).astype(np.float32)
    sums = np.pad(diff.cumsum(axis=0).cumsum(axis=1), ((1, 0), (1, 0)))
    best, where = -1, (320, 320)
    for y in range(0, 1024 - P + 1, 32):
        for x in range(0, 1024 - P + 1, 32):
            s = sums[y + P, x + P] - sums[y, x + P] - sums[y + P, x] + sums[y, x]
            if s > best:
                best, where = s, (x, y)
    x, y = where
    print(f"{name}: {int(diff.sum())} px changed from the morning's fill ({diff.mean() * 100:.2f}% of the square), {int(best)} of them in the patch at canvas {x0 + x},{y0 + y}; live tiles against my blend of the same square: {off} px over 30 levels")
    rows.append((f"{name}  patch {x0 + x},{y0 + y}  changed {int(diff.sum())} px", [pics[way].crop((x, y, x + P, y + P)) for way in ("render", "model", "today", "live")]))
for s in range(0, len(rows), per):
    part = rows[s : s + per]
    page = Image.new("RGB", (4 * (P + 4) - 4, len(part) * (P + 4) - 4), (255, 255, 255))
    for r, (label, pics) in enumerate(part):
        for k, pic in enumerate(pics):
            page.paste(pic, (k * (P + 4), r * (P + 4)))
        draw = ImageDraw.Draw(page)
        draw.rectangle((0, r * (P + 4), 6 * len(label) + 8, r * (P + 4) + 14), fill=(0, 0, 0))
        draw.text((4, r * (P + 4) + 2), label, fill=(255, 255, 0))
    page.save(f"{prefix}-{s // per + 1}.jpg", quality=93)
    print(f"wrote {prefix}-{s // per + 1}.jpg")
