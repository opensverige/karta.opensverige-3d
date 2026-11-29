"""Places in the water for the organisations without an exact address: viewer/opensverige/utan-adress.json.

usage: python scripts/make_opensverige_utan_vatten.py

Gustaf, 15 Nov 2026: an organisation without a confirmed address should be seen at once to have
no place yet. Before, its outlined dot stood on a named park or square
(scripts/make_opensverige_utan_adress.py, kept as utan-adress-parker.json); a dot on dry land can
still be read as a place. Now it floats in the water closest to its city's centre: Strömmen and
Riddarfjärden in Stockholm, Göta älv in Göteborg, the inner harbour in Malmö. Still inside the
city, never in a box outside it (his rule of 14 Nov).

The water is the moving layer's own mask (viewer/life/<map id>-water.png, 1/64 of the map,
white where there is open water; traffic/build_life_roads.py), so a dot lies where the boats
can sail. Only cells with water all around are used, so no dot touches a quay. The cells nearest
the centre are taken, at least SPACING metres apart, and the organisations of a city are given
them in alphabetical order.

Reads   viewer/opensverige/orgs.json, viewer/maps.json, viewer/life/<map id>-water.png
Writes  viewer/opensverige/utan-adress.json   { map id: { organisation id: { plats, vatten: true } } }

Standard library, numpy and Pillow only.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "traffic"))
from build_life_roads import projector  # noqa: E402
from make_opensverige_layer import city_of_map, map_config  # noqa: E402

CELL = 64          # map pixels per cell of the water picture
SPACING = 170      # metres between two dots at least
WATER_HEIGHT = 25  # metres above the ellipsoid: the water's surface, near enough for finding the centre's pixel
# the centre each city's dots gather around, in the water: Strömmen, Göta älv at Lilla Bommen, Inre hamnen
CENTRE = {"stockholm": (59.3290, 18.0740), "goteborg": (57.7100, 11.9640), "malmo": (55.6105, 13.0000)}
OUT = os.path.join(ROOT, "viewer", "opensverige", "utan-adress.json")


def main():
    config = json.load(open(os.path.join(ROOT, "viewer", "maps.json"), encoding="utf-8"))
    orgs = [o for o in json.load(open(os.path.join(ROOT, "viewer", "opensverige", "orgs.json"), encoding="utf-8"))["orgs"] if o.get("pt") != "exakt"]
    keep = os.path.join(ROOT, "viewer", "opensverige", "utan-adress-parker.json")
    if os.path.exists(OUT) and not os.path.exists(keep):
        shutil.copyfile(OUT, keep)   # the dots on parks and squares, kept
    mpp = config["metersPerPixel"]
    out = {}
    for entry in config["maps"]:
        city = city_of_map(entry)
        mine = sorted((o for o in orgs if o.get("stad", "stockholm") == city), key=lambda o: o["n"].lower())
        out[entry["id"]] = {}
        if not mine:
            continue
        water = np.asarray(Image.open(os.path.join(ROOT, "viewer", "life", entry["id"] + "-water.png")).convert("L")) > 127
        # water all around: the cell and its eight neighbours
        inner = water.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                inner &= np.roll(np.roll(water, dy, axis=0), dx, axis=1)
        rows, cols = np.nonzero(inner)
        lat, lon = CENTRE[city]
        x0, y0, ddx, ddy = (float(v[0]) for v in projector(entry, map_config(entry, config))(np.array([lat]), np.array([lon])))
        cx, cy = x0 + ddx * WATER_HEIGHT, y0 + ddy * WATER_HEIGHT
        px, py = (cols + 0.5) * CELL, (rows + 0.5) * CELL
        # distance on the ground: a map pixel is mpp metres across, and mpp·√2 metres along the view
        far = np.hypot((px - cx) * mpp, (py - cy) * mpp * math.sqrt(2))
        order = np.argsort(far)
        chosen = []
        step = SPACING / mpp
        for k in order:
            x, y = px[k], py[k]
            if all(math.hypot(x - a, (y - b) * math.sqrt(2)) >= step for a, b in chosen):
                chosen.append((x, y))
                if len(chosen) == len(mine):
                    break
        for o, (x, y) in zip(mine, chosen):
            out[entry["id"]][o["id"]] = {"plats": [round(float(x), 1), round(float(y), 1)], "vatten": True}
        widest = max(math.hypot(x - cx, (y - cy) * math.sqrt(2)) * mpp for x, y in chosen) if chosen else 0
        print(f"{entry['id']}: {len(mine)} without an address, {len(chosen)} places in the water, "
              f"the furthest {widest / 1000:.1f} km from the centre", flush=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(out, handle, ensure_ascii=False)
    print("wrote viewer/opensverige/utan-adress.json", flush=True)


if __name__ == "__main__":
    main()
