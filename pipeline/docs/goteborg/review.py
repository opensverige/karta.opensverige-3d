"""Cut pieces out of the blended Gothenburg map for a look, each beside the colour image of the same ground.

usage: python docs/goteborg/review.py <tiles folder, e.g. tiles/goteborg-norr_files> <out folder>

Writes  <out>/plats-<nn>-<name>.jpg   colour image | map, 1536 px of ground each at 5/8 size (a named place)
        <out>/full-<nn>-<name>.jpg    the middle 960 x 720 px of the same place at full size, map only
        <out>/platser.json            the places with their canvas positions
Places come from viewer/places-goteborg.json (by name) and from a list of spots noted during the night.
"""
import json
import math
import os
import sys

from PIL import Image

Image.MAX_IMAGE_PIXELS = None
ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import make_shot_list as shots  # noqa: E402
from mapgrid import Layout  # noqa: E402

layout = Layout(os.path.join(ROOT, "renderer", "boundary", "goteborg", "goteborg-shots-north.json"))
to_plane = shots.projector(0.0, shots.CITIES["goteborg-grid-north"]["origin"])
X_METERS, Y_METERS = layout.cmin * 512, (layout.rmax + 1) * 512

NAMED = ["Gustaf Adolfs torg", "Centralstationen", "Götaplatsen", "Liseberg", "Haga", "Majorna", "Lindholmen", "Älvsborgsbron", "Röda sten",
         "Nya Älvsborg", "Saltholmen", "Styrsö", "Brännö", "Vrångö", "Angered", "Torslanda", "Delsjön", "Slottsskogen", "Västra Frölunda", "Hjuvik"]
# spots noted during the night, in canvas pixels (centre)
SPOTS = [
    ("solblank-skargard", 16500, 70000),        # the glint strip through the southern archipelago
    ("hav-sydvast", 3000, 100000),              # the nearly black sea far out
    ("rad-7-hus", 45500, 67000),                # the mended band of shot row -7, over houses
    ("rad-7-fem-fonster", 57300, 67300),        # the five windows drawn again
    ("torslandaviken", 27000, 52200),           # the brown lagoon
    ("suddad-flack", 76800, 37400),             # the patch Google blurred
    ("nordost-vinterfoton", 115700, 15400),     # leafless photographs
    ("fotograns-nordost", 100500, 24000),       # where two seasons of photographs meet
    ("nordre-alv-vass", 49500, 11500),          # reed beds and fields beside Nordre älv
    ("sjoar-nordost", 96200, 8400),             # lakes
    ("frihamnen", 64500, 50400),                # the port basins at the centre
]


def canvas(lat, lon):
    x, y = to_plane(lat, lon)
    return int((x - X_METERS) / 0.25), int((Y_METERS - y) / 0.25)


def tiles(folder, x0, y0, x1, y1):
    pic = Image.new("RGB", (x1 - x0, y1 - y0), (27, 33, 24))
    for ty in range(max(y0, 0) // 256, (y1 - 1) // 256 + 1):
        for tx in range(max(x0, 0) // 256, (x1 - 1) // 256 + 1):
            path = os.path.join(folder, f"{tx}_{ty}.jpg")
            if os.path.exists(path):
                pic.paste(Image.open(path).convert("RGB"), (tx * 256 - x0, ty * 256 - y0))
    return pic


def colour(x0, y0, x1, y1):
    pic = Image.new("RGB", (x1 - x0, y1 - y0), (27, 33, 24))
    for sx in range(max(x0, 0) // 2048, (x1 - 1) // 2048 + 1):
        for sy in range(max(y0, 0) // 2048, (y1 - 1) // 2048 + 1):
            path = os.path.join(layout.grid_dir, f"shot_{layout.cmin + sx}_{layout.rmax - sy}-color.png")
            if os.path.exists(path):
                pic.paste(Image.open(path).convert("RGB"), (sx * 2048 - x0, sy * 2048 - y0))
    return pic


def main():
    folder = os.path.join(ROOT, sys.argv[1])
    top = str(math.ceil(math.log2(max(layout.width, layout.height))))
    top_dir = os.path.join(folder, top)
    out = os.path.join(ROOT, sys.argv[2])
    os.makedirs(out, exist_ok=True)
    places = {p["name"]: p for p in json.load(open(os.path.join(ROOT, "viewer", "places-goteborg.json"), encoding="utf-8"))["places"]}
    todo = []
    for name in NAMED:
        if name in places:
            todo.append((name, *canvas(places[name]["lat"], places[name]["lon"])))
    todo += SPOTS
    listed = []
    for number, (name, cx, cy) in enumerate(todo, 1):
        cx = min(max(cx, 768), layout.width - 768)
        cy = min(max(cy, 768), layout.height - 768)
        slug = name.lower().replace(" ", "-").replace("å", "a").replace("ä", "a").replace("ö", "o")
        x0, y0 = cx - 768, cy - 768
        a = colour(x0, y0, x0 + 1536, y0 + 1536).resize((960, 960), Image.Resampling.LANCZOS)
        b = tiles(top_dir, x0, y0, x0 + 1536, y0 + 1536).resize((960, 960), Image.Resampling.LANCZOS)
        sheet = Image.new("RGB", (1928, 960), "white")
        sheet.paste(a, (0, 0))
        sheet.paste(b, (968, 0))
        sheet.save(os.path.join(out, f"plats-{number:02d}-{slug}.jpg"), quality=88)
        tiles(top_dir, cx - 480, cy - 360, cx + 480, cy + 360).save(os.path.join(out, f"full-{number:02d}-{slug}.jpg"), quality=92)
        listed.append({"n": number, "name": name, "x": cx, "y": cy})
        print(f"{number:02d} {name}: canvas {cx},{cy}", flush=True)
    with open(os.path.join(out, "platser.json"), "w", encoding="utf-8") as handle:
        json.dump(listed, handle, ensure_ascii=False, indent=0)


if __name__ == "__main__":
    main()
