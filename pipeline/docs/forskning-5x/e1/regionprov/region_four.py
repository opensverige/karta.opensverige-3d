"""One place where four windows meet, as each of the four windows drew it, in both versions.

usage: python docs/forskning-5x/e1/regionprov/region_four.py <trial> <region x> <region y> <out jpg> [side]

Top row: the colour image, then what each of the four windows of the map has of the place; bottom row: the blend
of the new version, then the four new windows. Shows which window a thing in the blend comes from.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import region_lib as rl  # noqa: E402

name, cx, cy, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
side = int(sys.argv[5]) if len(sys.argv) > 5 else 384
trial = rl.Trial(name)
box = (cx - side // 2, cy - side // 2, cx + side // 2, cy + side // 2)
covering = [(x, y) for (x, y) in trial.windows if x - trial.x0 < box[2] and y - trial.y0 < box[3] and x - trial.x0 + rl.WIN > box[0] and y - trial.y0 + rl.WIN > box[1]]
covering.sort(key=lambda p: (p[1], p[0]))
font = ImageFont.truetype("arial.ttf", 18)
page = Image.new("RGB", ((len(covering) + 1) * (side + 8) - 8, 2 * side + 8), (255, 255, 255))
draw = ImageDraw.Draw(page)
page.paste(trial.colour().crop(box), (0, 0))
page.paste(Image.open(os.path.join(trial.dir, "ground-blend.png")).convert("RGB").crop(box), (0, side + 8))
for row, version in enumerate(rl.VERSIONS):
    for k, (x, y) in enumerate(covering):
        rx, ry = x - trial.x0, y - trial.y0
        a, b, c, d = max(box[0] - rx, 0), max(box[1] - ry, 0), min(box[2] - rx, rl.WIN), min(box[3] - ry, rl.WIN)  # the part of the box this window has
        tile = Image.open(trial.path(version, x, y)).convert("RGB").crop((a, b, c, d))
        page.paste(tile, ((k + 1) * (side + 8) + a + rx - box[0], row * (side + 8) + b + ry - box[1]))
        draw.rectangle(((k + 1) * (side + 8), row * (side + 8), (k + 1) * (side + 8) + 250, row * (side + 8) + 22), fill=(255, 255, 255))
        draw.text(((k + 1) * (side + 8) + 4, row * (side + 8) + 2), f"{'map' if version == 'map' else 'new'} {x},{y} shift {trial.shift(x, y)}", fill=(0, 0, 0), font=font)
page.save(out, quality=92)
print(out, covering)
