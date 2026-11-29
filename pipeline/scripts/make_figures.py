"""The figures of the moving layer that are pictures, not drawn in code: balloons, the Vasa, a plane.

Gustaf renders them (docs/sprites/prompt-chatgpt.md) and saves them in docs/sprites/ with a
transparent background. This cuts each to its outline and scales it to the size the site needs:

  docs/sprites/ballong-<n>.png  ->  viewer/life/figurer/ballong-<n>.png   256 px wide
  docs/sprites/vasa.png         ->  viewer/life/figurer/vasa.png          800 px wide
  docs/sprites/flygplan.png     ->  viewer/life/figurer/flygplan.png      384 px wide

What the site takes for granted about a picture (src/lib/pixelkarta/liv-luft.ts):
  a balloon   cut to its outline; the envelope is as wide as the picture, the basket at the bottom
  the ship    cut to its outline; the bow to the right, the picture's lower edge is the waterline
  the plane   cut to its outline; the nose to the left

scripts/make_site_files.py puts what is in viewer/life/figurer/ into the site's files.
The widths are twice what the figure takes on a screen at the deepest zoom (0.3 m per point).
usage (project root): .venv/Scripts/python.exe scripts/make_figures.py
"""
import glob
import os

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "docs", "sprites")
OUT = os.path.join(ROOT, "viewer", "life", "figurer")
WIDTH = {"ballong": 256, "vasa": 800, "flygplan": 384}


def cut(path, width):
    picture = Image.open(path).convert("RGBA")
    alpha = np.asarray(picture)[..., 3]
    if alpha.min() > 8:
        raise SystemExit(f"{path}: no transparent background")
    ys, xs = np.where(alpha > 8)
    picture = picture.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    height = round(picture.height * width / picture.width)
    # scaled with the colour weighed by the alpha, so that no edge takes colour from what is not there
    return picture.convert("RGBa").resize((width, height), Image.LANCZOS).convert("RGBA")


def main():
    os.makedirs(OUT, exist_ok=True)
    for old in glob.glob(os.path.join(OUT, "*.png")):
        os.remove(old)
    for kind, width in WIDTH.items():
        for path in sorted(glob.glob(os.path.join(SOURCE, kind + "*.png"))):
            name = os.path.basename(path)
            made = cut(path, width)
            made.save(os.path.join(OUT, name), optimize=True)
            print(f"{name}: {made.width} x {made.height}, {os.path.getsize(os.path.join(OUT, name)):,} bytes")


if __name__ == "__main__":
    main()
