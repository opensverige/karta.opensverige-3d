"""Pictures of the test canvases: the map as it is beside the noise fixed to the ground, both blended as the map blends.

usage: python docs/forskning-5x/e1/markbrus/ground_sheets.py [canvas ...]      (after ground_blend.py and ground_measure.py)

Writes beside this script, per canvas:
  oversikt-<canvas>.jpg   the two blends side by side at half size (the part of the canvas that is as the map's tiles would be)
  par-full-<canvas>.jpg   the same at full size
  monster-<canvas>.jpg    both at a quarter and an eighth of full size, where a repeating pattern would show as a grid or a weave
  skarvar-<canvas>.jpg    crops at twice the size where four and two windows meet, on each kind of ground the canvas has
  strand-<canvas>.jpg     (canvases with water) crops at the shore: the named place, and where the fill changes most
The places are picked by rule, not by eye: of the nine points where four windows meet, the one with most green (trees,
grass), the one nearest half water, the one with most of the rest (houses, roads); and two of the 24 strips where two meet.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import ground_lib as gl  # noqa: E402

STEP, WIN, SIZE, OVER = gl.STEP, gl.WIN, gl.SIZE, gl.OVER
NAMES = {"map": "kartan idag", "ground": "bruset fast i marken"}
# places named in the task, in north canvas px
NAMED = {"hamn": ("småbåtshamnen", 85760, 38656), "brygga": ("bryggan", 141312, 59000)}
GAP = 24


def label(draw, x, y, text, font):
    area = draw.textbbox((x, y), text, font=font)
    draw.rectangle((area[0] - 8, area[1] - 6, area[2] + 8, area[3] + 6), fill=(255, 255, 255))
    draw.text((x, y), text, fill=(0, 0, 0), font=font)


def share(kind, cx, cy, half=192):
    part = kind[max(cy - half, 0) // 4 : (cy + half) // 4, max(cx - half, 0) // 4 : (cx + half) // 4]
    return [float((part == value).mean()) for value in (0, 1, 2)]


def seam_spots(canvas, kind):
    have = {((x - canvas.x0) // STEP, (y - canvas.y0) // STEP) for x, y in canvas.windows}
    four = []
    for m in range(1, gl.COLS):
        for n in range(1, gl.ROWS):
            if all(p in have for p in ((m - 1, n - 1), (m, n - 1), (m - 1, n), (m, n))):
                four.append((STEP * m + OVER // 2, STEP * n + OVER // 2))
    two = []
    for m in range(1, gl.COLS):
        for k in range(gl.COLS):
            if (m - 1, k) in have and (m, k) in have:
                two.append((STEP * m + OVER // 2, STEP * k + WIN // 2, "lodrät skarv"))
            if (k, m - 1) in have and (k, m) in have:
                two.append((STEP * k + WIN // 2, STEP * m + OVER // 2, "vågrät skarv"))
    spots, used = [], set()

    def pick(points, score, title):
        ranked = sorted((p for p in points if p[:2] not in used), key=score)
        if ranked and score(ranked[0]) < 0.85:
            used.add(ranked[0][:2])
            spots.append((title + (f" ({ranked[0][2]})" if len(ranked[0]) > 2 else ""), ranked[0][0], ranked[0][1]))

    pick(four, lambda p: 1.0 - share(kind, p[0], p[1])[1], "fyra fönster möts bland träd")
    pick(four, lambda p: abs(share(kind, p[0], p[1])[0] - 0.45) * 2 + (0.5 if share(kind, p[0], p[1])[0] < 0.1 else 0), "fyra fönster möts vid stranden")
    other = "bland hus och vägar" if canvas.name == "villor" else "i gles skog och gläntor" if canvas.name == "skog" else "på annan mark"
    pick(four, lambda p: 1.0 - share(kind, p[0], p[1])[2] * 1.5, f"fyra fönster möts {other}")
    pick(two, lambda p: 1.0 - share(kind, p[0], p[1])[2] * 1.5, f"två fönster möts {other}")
    pick(two, lambda p: 1.0 - share(kind, p[0], p[1])[1], "två fönster möts bland träd")
    return spots


def crop_sheet(pictures, spots, path, side=384, zoom=2):
    cell = side * zoom
    font = ImageFont.truetype("arial.ttf", 26)
    sheet = Image.new("RGB", (len(pictures) * (cell + GAP) - GAP, len(spots) * (cell + GAP) - GAP), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    for row, (title, cx, cy) in enumerate(spots):
        cx = min(max(cx, side // 2), SIZE - side // 2)
        cy = min(max(cy, side // 2), SIZE - side // 2)
        area = (cx - side // 2, cy - side // 2, cx + side // 2, cy + side // 2)
        for col, (text, picture) in enumerate(pictures):
            sheet.paste(Image.fromarray(picture).crop(area).resize((cell, cell), Image.Resampling.NEAREST), (col * (cell + GAP), row * (cell + GAP)))
            label(draw, col * (cell + GAP) + 14, row * (cell + GAP) + 10, f"{text}: {title}" if col == 0 else text, font)
    sheet.save(path, quality=92)


def main():
    measured = json.load(open(os.path.join(HERE, "matning-markbrus.json"), encoding="utf-8"))
    big = ImageFont.truetype("arial.ttf", 40)
    i0, i1 = gl.INNER
    for canvas in gl.all_canvases(sys.argv[1:] or None):
        colour = canvas.colour()
        out = {v: np.asarray(Image.open(os.path.join(canvas.dir, f"{v}-blend.png")).convert("RGB")) for v in gl.VERSIONS}
        kind_small = np.asarray(Image.open(os.path.join(canvas.dir, "classes.png")).convert("RGB"))
        kind = np.where(kind_small[..., 2] > 100, np.where(kind_small[..., 0] > 100, 2, 0), 1).astype(np.uint8)  # blue water, grey rest, green wood
        inner = i1 - i0
        # the pair at full size and at half size
        pair = Image.new("RGB", (2 * inner + GAP, inner), (255, 255, 255))
        for col, version in enumerate(gl.VERSIONS):
            pair.paste(Image.fromarray(out[version][i0:i1, i0:i1]), (col * (inner + GAP), 0))
        draw = ImageDraw.Draw(pair)
        for col, version in enumerate(gl.VERSIONS):
            label(draw, col * (inner + GAP) + 24, 20, NAMES[version], big)
        pair.save(os.path.join(HERE, f"par-full-{canvas.name}.jpg"), quality=92, subsampling=0)
        half = Image.new("RGB", (inner + GAP // 2, inner // 2), (255, 255, 255))
        for col, version in enumerate(gl.VERSIONS):
            half.paste(Image.fromarray(out[version][i0:i1, i0:i1]).resize((inner // 2, inner // 2), Image.Resampling.LANCZOS), (col * (inner // 2 + GAP // 2), 0))
        draw = ImageDraw.Draw(half)
        small_font = ImageFont.truetype("arial.ttf", 28)
        for col, version in enumerate(gl.VERSIONS):
            label(draw, col * (inner // 2 + GAP // 2) + 16, 12, NAMES[version], small_font)
        half.save(os.path.join(HERE, f"oversikt-{canvas.name}.jpg"), quality=92, subsampling=0)
        # a quarter and an eighth of full size, the whole canvas
        q, e = SIZE // 4, SIZE // 8
        page = Image.new("RGB", (2 * q + GAP, q + GAP + e), (255, 255, 255))
        for col, version in enumerate(gl.VERSIONS):
            picture = Image.fromarray(out[version])
            page.paste(picture.resize((q, q), Image.Resampling.BOX), (col * (q + GAP), 0))
            page.paste(picture.resize((e, e), Image.Resampling.BOX), (col * (q + GAP), q + GAP))
        draw = ImageDraw.Draw(page)
        tiny = ImageFont.truetype("arial.ttf", 20)
        for col, version in enumerate(gl.VERSIONS):
            label(draw, col * (q + GAP) + 12, 10, f"{NAMES[version]}, 1/4", tiny)
            label(draw, col * (q + GAP) + e + 16, q + GAP + 10, f"{NAMES[version]}, 1/8", tiny)
        page.save(os.path.join(HERE, f"monster-{canvas.name}.jpg"), quality=93, subsampling=0)
        # seams
        pictures = [("färgbilden", colour), (NAMES["map"], out["map"]), (NAMES["ground"], out["ground"])]
        spots = seam_spots(canvas, kind)
        crop_sheet(pictures, spots, os.path.join(HERE, f"skarvar-{canvas.name}.jpg"))
        print(canvas.name, "seam crops at", [(t, x + canvas.x0, y + canvas.y0) for t, x, y in spots], flush=True)
        # shores
        if canvas.name in NAMED:
            change = np.asarray(Image.open(os.path.join(canvas.dir, "fill-change.png")).convert("RGB"))
            title, nx, ny = NAMED[canvas.name]
            shore = [(title, nx - canvas.x0, ny - canvas.y0)]
            for cell in measured[canvas.name]["fill"]["largestCells64px"]:
                if all(abs(cell["x"] - x) + abs(cell["y"] - y) > 300 for _, x, y in shore) and len(shore) < 4:
                    shore.append((f"fyllningen ändras mest här ({cell['px']} px i rutan)", cell["x"], cell["y"]))
            crop_sheet(pictures + [("var fyllningen ändras", change)], shore, os.path.join(HERE, f"strand-{canvas.name}.jpg"))
            print(canvas.name, "shore crops at", [(t, x + canvas.x0, y + canvas.y0) for t, x, y in shore], flush=True)


if __name__ == "__main__":
    main()
