"""Put Gothenburg into the viewer's maps.json: the list of cities and the map's own entry.

usage: python docs/goteborg/add_to_viewer.py [--dry-run]

Run when tiles/goteborg-norr.dzi exists. It can be run again: the entries are replaced, not doubled.
The Stockholm maps' entries are left as they are; they get no "city", which the page reads as Stockholm.
xMeters and yMeters are the top-left corner of the canvas in the grid's image plane: first shot column
x 512 m, and (top shot row + 1) x 512 m (scripts/mapgrid.py, as for the Stockholm maps).
"""
import json
import os
import sys

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from mapgrid import Layout  # noqa: E402

path = os.path.join(ROOT, "viewer", "maps.json")
config = json.load(open(path, encoding="utf-8"))
layout = Layout(os.path.join(ROOT, "renderer", "boundary", "goteborg", "goteborg-shots-north.json"))
dzi = "tiles/goteborg-norr.dzi"
if not os.path.exists(os.path.join(ROOT, dzi)) and "--dry-run" not in sys.argv:
    raise SystemExit(f"{dzi} does not exist yet")

cities = [
    {"id": "stockholm", "label": "Stockholm"},
    {
        "id": "goteborg",
        "label": "Göteborg",
        "places": "places-goteborg.json",
        "quick": ["Inom Vallgraven", "Haga", "Majorna", "Lindholmen", "Liseberg", "Götaplatsen", "Slottsskogen", "Angered", "Torslanda", "Västra Frölunda", "Saltholmen", "Styrsö", "Brännö"],
        "about": "Göteborgs kommun som en enda isometrisk pixelkarta med norr uppåt, ungefär 550 km² med hav och skärgård, i skalan <b>25 cm per pixel</b>. Kartan är renderad ur en 3D-modell av staden och sedan omritad i pixelstil av en bildmodell, ruta för ruta. Det här är första versionen: gatorna har ännu ingen trafik, och öppet hav väster om Brännö och Vrångö är inte med.",
    },
]
entry = {
    "id": "goteborg",
    "label": "Norr upp",
    "note": "Som en vanlig karta",
    "dzi": dzi,
    "headingDegrees": 0,
    "xMeters": layout.cmin * 512,
    "yMeters": (layout.rmax + 1) * 512,
    "city": "goteborg",
    "grid": "goteborg-grid-north",
    "origin": {"lat": 57.707, "lon": 11.967},
    "groundHeight": 40,
}
config["cities"] = cities
config["maps"] = [m for m in config["maps"] if m["id"] != entry["id"]] + [entry]
print(json.dumps(entry, ensure_ascii=False))
if "--dry-run" in sys.argv:
    print("dry run: maps.json not written")
else:
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(config, handle, ensure_ascii=False, indent=2)
    print("written", path, "maps:", [m["id"] for m in config["maps"]])
