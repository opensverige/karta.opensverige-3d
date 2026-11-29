"""E1: the pictures for the write-up. CPU only. Reads data/, writes jpg files beside this script.

usage: python docs/forskning-5x/e1/e1_sheet.py

skarvar-fyra-vagar.jpg   two places where windows meet (four windows, two windows), at full size:
                         colour image, the map's way now, the same with the recipe's noise fixed
                         to the ground, shared latent with that noise
fron.jpg                 one window drawn alone from four seeds
brus-kanalmedel.jpg      the same window from two noise fields and with their channel means swapped
"""
from __future__ import annotations

import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import e1_lib as lib  # noqa: E402

GAP = 24


def label(draw, x, y, text, font):
    box = draw.textbbox((x, y), text, font=font)
    draw.rectangle((box[0] - 6, box[1] - 4, box[2] + 6, box[3] + 4), fill=(255, 255, 255))
    draw.text((x, y), text, fill=(0, 0, 0), font=font)


def grid(rows, path, side):
    """rows: lists of (picture, text). Every picture is side x side."""
    font = ImageFont.truetype("arial.ttf", 24)
    columns = max(len(row) for row in rows)
    page = Image.new("RGB", (columns * side + (columns - 1) * GAP, len(rows) * side + (len(rows) - 1) * GAP), (255, 255, 255))
    draw = ImageDraw.Draw(page)
    for j, row in enumerate(rows):
        for i, (picture, text) in enumerate(row):
            page.paste(picture, (i * (side + GAP), j * (side + GAP)))
            label(draw, i * (side + GAP) + 12, j * (side + GAP) + 10, text, font)
    page.save(path, quality=93, subsampling=0)


def main():
    colour = lib.colour_canvas()
    runs = [
        ("baseline", "som kartan ritas nu"),
        ("baseline-tiled-noise", "som nu, bruset fast i marken"),
        ("joint-tiled", "gemensam latent, samma brus"),
    ]
    canvases = [(Image.open(os.path.join(lib.DATA, name, "canvas.png")).convert("RGB"), text) for name, text in runs if os.path.exists(os.path.join(lib.DATA, name, "canvas.png"))]
    side = 560
    rows = []
    for title, cx, cy in (("fyra fönster möts i mitten", 1664, 896), ("två fönster möts i mitten", 896, 1280)):
        box = (cx - side // 2, cy - side // 2, cx + side // 2, cy + side // 2)
        rows.append([(colour.crop(box), f"färgbilden: {title}")] + [(picture.crop(box), text) for picture, text in canvases])
    grid(rows, os.path.join(HERE, "skarvar-fyra-vagar.jpg"), side)

    seeds = {(r["x"], r["y"], r["seed"]): r for r in json.load(open(os.path.join(lib.DATA, "seeds", "seeds.json"), encoding="utf-8"))}
    box = (232, 232, 792, 792)
    row = []
    for seed in (5074, 2, 1, 4):
        r = seeds[(768, 768, seed)]
        picture = Image.open(os.path.join(lib.DATA, "seeds", f"w_768_768-seed{seed}.png")).convert("RGB").crop(box)
        row.append((picture, f"frö {seed}: kantenergi {r['edgeEnergy']:.1f}".replace(".", ",")))
    grid([row], os.path.join(HERE, "fron.jpg"), side)

    cases = json.load(open(os.path.join(lib.DATA, "noise-dc", "noise-dc.json"), encoding="utf-8"))
    texts = ["receptets brus (frö 5074)", "annat brus (frö 3)", "frö 3 med receptets kanalmedel", "receptets brus med kanalmedel från frö 3"]
    row = []
    for index, text in enumerate(texts):
        picture = Image.open(os.path.join(lib.DATA, "noise-dc", f"case-{index}.png")).convert("RGB").crop(box)
        row.append((picture, f"{text}: {cases[index]['edgeEnergy']:.1f}".replace(".", ",")))
    grid([row], os.path.join(HERE, "brus-kanalmedel.jpg"), side)


if __name__ == "__main__":
    main()
