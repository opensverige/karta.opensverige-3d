"""Pictures of the trial regions: the map as it is beside the region drawn with run_block.py --ground-noise.

usage: python docs/forskning-5x/e1/regionprov/region_sheets.py [norr] [forsta]      (after region_blend.py and region_measure.py)

Writes beside this script, per trial:
  oversikt-<trial>.jpg        the whole region both ways, the map above and the new drawing below, a quarter of full size
  skarvar-<trial>-<n>.jpg     crops at twice the size where four windows meet, on the kinds of ground the earlier test
                              did not have; the places were fixed from the map's own picture before the region was drawn
  strand-<trial>-<n>.jpg      crops where the fill changes most, with a fourth picture of where it comes (cyan) and goes
                              (red); yellow is where the fill asks the model
  kandidater-<trial>-<n>.jpg  every window region_measure.py lists as a candidate for "the new drawing is worse", whole
                              and at full size: colour image, the map's window, the new window
  motsatt-<trial>-<n>.jpg     the same for the windows listed the other way round (the map's window worse)
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import region_lib as rl  # noqa: E402

WIN = rl.WIN
NAMES = {"map": "kartan idag", "ground": "bruset fast i marken"}
GAP = 24
# where four windows meet (region px: 768 m + 128, 768 n + 128), chosen for what lies there in the map's own picture
SPOTS = {
    "norr": [
        ("räls vid Centralen", 896, 1664),
        ("järnvägsbro över vatten", 1664, 2432),
        ("täta kvarter", 2432, 896),
        ("kajkant med båtar", 4736, 1664),
        ("kajkant vid Gamla stan", 4736, 2432),
        ("bro över vatten", 5504, 2432),
        ("kaj med båtar i en vik", 5504, 896),
        ("kaj och bro mot Djurgården", 8576, 896),
    ],
    "forsta": [
        ("bangård", 20096, 1664),
        ("bangård med kran", 20096, 2432),
        ("industritak", 17792, 1664),
        ("stora hallar och parkering", 17792, 2432),
        ("motorvägskorsning", 16256, 896),
        ("fält med gångvägar", 23936, 896),
        ("flerfamiljshus", 23168, 1664),
        ("villor", 25472, 2432),
    ],
}


def label(draw, x, y, text, font):
    area = draw.textbbox((x, y), text, font=font)
    draw.rectangle((area[0] - 8, area[1] - 6, area[2] + 8, area[3] + 6), fill=(255, 255, 255))
    draw.text((x, y), text, fill=(0, 0, 0), font=font)


def crop_sheets(pictures, spots, stem, limits, side=384, zoom=2, per_file=4):
    cell = side * zoom
    font = ImageFont.truetype("arial.ttf", 26)
    width, height = limits
    for start in range(0, len(spots), per_file):
        part = spots[start : start + per_file]
        sheet = Image.new("RGB", (len(pictures) * (cell + GAP) - GAP, len(part) * (cell + GAP) - GAP), (255, 255, 255))
        draw = ImageDraw.Draw(sheet)
        for row, (title, cx, cy) in enumerate(part):
            cx = min(max(cx, side // 2), width - side // 2)
            cy = min(max(cy, side // 2), height - side // 2)
            area = (cx - side // 2, cy - side // 2, cx + side // 2, cy + side // 2)
            for col, (text, picture) in enumerate(pictures):
                sheet.paste(picture.crop(area).resize((cell, cell), Image.Resampling.NEAREST), (col * (cell + GAP), row * (cell + GAP)))
                label(draw, col * (cell + GAP) + 14, row * (cell + GAP) + 10, f"{text}: {title}" if col == 0 else text, font)
        sheet.save(f"{stem}-{start // per_file + 1}.jpg", quality=92)


def window_sheets(trial, rows, stem, colour, per_file=3):
    font = ImageFont.truetype("arial.ttf", 28)
    for start in range(0, len(rows), per_file):
        part = rows[start : start + per_file]
        sheet = Image.new("RGB", (3 * (WIN + GAP) - GAP, len(part) * (WIN + GAP) - GAP), (255, 255, 255))
        draw = ImageDraw.Draw(sheet)
        for r, row in enumerate(part):
            x, y = row["x"], row["y"]
            lx, ly = trial.windows[(x, y)]
            pictures = [("färgbilden", colour.crop((lx, ly, lx + WIN, ly + WIN))), (NAMES["map"], Image.open(trial.path("map", x, y)).convert("RGB")), (NAMES["ground"], Image.open(trial.path("ground", x, y)).convert("RGB"))]
            for col, (text, picture) in enumerate(pictures):
                sheet.paste(picture, (col * (WIN + GAP), r * (WIN + GAP)))
                label(draw, col * (WIN + GAP) + 14, r * (WIN + GAP) + 10, f"{text}: fönster {x},{y}; {'; '.join(row['why'])}" if col == 0 else text, font)
        sheet.save(f"{stem}-{start // per_file + 1}.jpg", quality=90)


def main():
    measured = json.load(open(os.path.join(HERE, "matning-regionprov.json"), encoding="utf-8"))
    for name in sys.argv[1:] or list(rl.TRIALS):
        trial = rl.Trial(name)
        colour = trial.colour()
        out = {v: Image.open(os.path.join(trial.dir, f"{v}-blend.png")).convert("RGB") for v in rl.VERSIONS}
        w, h = trial.width // 4, trial.height // 4
        page = Image.new("RGB", (w, 2 * h + GAP), (255, 255, 255))
        for row, version in enumerate(rl.VERSIONS):
            page.paste(out[version].resize((w, h), Image.Resampling.LANCZOS), (0, row * (h + GAP)))
        draw = ImageDraw.Draw(page)
        font = ImageFont.truetype("arial.ttf", 30)
        for row, version in enumerate(rl.VERSIONS):
            label(draw, 16, row * (h + GAP) + 12, NAMES[version], font)
        page.save(os.path.join(HERE, f"oversikt-{name}.jpg"), quality=90, subsampling=0)
        pictures = [("färgbilden", colour), (NAMES["map"], out["map"]), (NAMES["ground"], out["ground"])]
        limits = (trial.width, trial.height)
        crop_sheets(pictures, SPOTS[name], os.path.join(HERE, f"skarvar-{name}"), limits)
        change = Image.open(os.path.join(trial.dir, "fill-change.png")).convert("RGB")
        shore = []
        for cell in measured[name]["fill"]["largestCells64px"]:
            if all(abs(cell["x"] - x) + abs(cell["y"] - y) > 400 for _, x, y in shore) and len(shore) < 8:
                shore.append((f"fyllningen ändras mest här ({cell['px']} px i rutan)", cell["x"], cell["y"]))
        if shore:
            crop_sheets(pictures + [("var fyllningen ändras", change)], shore, os.path.join(HERE, f"strand-{name}"), limits)
        window_sheets(trial, measured[name]["candidatesNewWorse"], os.path.join(HERE, f"kandidater-{name}"), colour)
        window_sheets(trial, measured[name]["candidatesMapWorse"], os.path.join(HERE, f"motsatt-{name}"), colour)
        print(name, "shore crops at", [(x + trial.x0, y + trial.y0) for _, x, y in shore], "; candidates", len(measured[name]["candidatesNewWorse"]), "the other way", len(measured[name]["candidatesMapWorse"]), flush=True)


if __name__ == "__main__":
    main()
