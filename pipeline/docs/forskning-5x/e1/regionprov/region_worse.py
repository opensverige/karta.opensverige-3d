"""The windows where one drawing is clearly worse than the other by eye, cut out at full size.

usage: python docs/forskning-5x/e1/regionprov/region_worse.py

The list is the outcome of looking at the 17 candidates of region_measure.py for "the new drawing is worse", at six of
its 15 candidates the other way round, and at twelve of the 25 windows where region_green.py finds more invented green
in the new drawing (the first two sheets of each trial). Writes nya-samre.jpg (the new drawing worse) and kartans-samre.jpg
(the map's window worse): colour image, the map's window, the new window, 512 px of each.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import region_lib as rl  # noqa: E402

# trial, window (canvas x, y), corner of the 512 px crop inside the window, what is seen
NEW_WORSE = [
    ("norr", (89600, 37120), (0, 128), "Isbladskärret på Djurgården: dammen blir klarblå och vassen försvinner"),
    ("norr", (73472, 36352), (512, 0), "kajen framför Grand Hôtel: en träddunge som inte finns"),
    ("forsta", (74496, 52480), (0, 256), "bangården i Västberga: en häck över de rostiga spåren"),
    ("forsta", (67584, 51712), (512, 0), "bergskärningen vid motorvägen ritas som gräs"),
    ("forsta", (69120, 53248), (0, 256), "trappavsatser i en park ritas gröna i stället för gula"),
]
MAP_WORSE = [
    ("norr", (95744, 34816), (64, 512), "en ö i Lilla Värtan: kartan har hittat på en pir och större hus"),
    ("forsta", (79104, 51712), (512, 0), "grustaget: kartan har ritat slänten som odling och häckar på gruset"),
]
SIDE, GAP = 512, 12


def sheet(rows, path):
    font = ImageFont.truetype("arial.ttf", 20)
    page = Image.new("RGB", (3 * (SIDE + GAP) - GAP, len(rows) * (SIDE + GAP + 30) - GAP), (255, 255, 255))
    draw = ImageDraw.Draw(page)
    trials = {}
    for r, (name, (x, y), (cx, cy), text) in enumerate(rows):
        trial = trials.setdefault(name, rl.Trial(name))
        lx, ly = trial.windows[(x, y)]
        top = r * (SIDE + GAP + 30)
        draw.text((4, top + 4), f"{text}  (fönster {x},{y}; färgbilden, kartan idag, bruset fast i marken)", fill=(0, 0, 0), font=font)
        pictures = (trial.colour().crop((lx, ly, lx + rl.WIN, ly + rl.WIN)), Image.open(trial.path("map", x, y)).convert("RGB"), Image.open(trial.path("ground", x, y)).convert("RGB"))
        for k, picture in enumerate(pictures):
            page.paste(picture.crop((cx, cy, cx + SIDE, cy + SIDE)), (k * (SIDE + GAP), top + 30))
    page.save(path, quality=92)


sheet(NEW_WORSE, os.path.join(HERE, "nya-samre.jpg"))
sheet(MAP_WORSE, os.path.join(HERE, "kartans-samre.jpg"))
print("written")
