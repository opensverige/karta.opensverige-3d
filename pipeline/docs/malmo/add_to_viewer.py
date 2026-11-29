"""Put Malmö into the viewer's maps.json: one more city in the list, and the map's own entry.

usage: python docs/malmo/add_to_viewer.py [--dry-run]

Run when tiles/malmo-norr.dzi exists. It can be run again: the entries are replaced, not doubled. The other
cities and maps are left as they are. xMeters and yMeters are the top-left corner of the canvas in the grid's
image plane: first shot column x 512 m, and (top shot row + 1) x 512 m (scripts/mapgrid.py).
groundHeight: where the labels are projected to; Malmö's sea stands at 35 m in the shots, its streets at 38 to 45.
"""
import json
import os
import sys

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from mapgrid import Layout  # noqa: E402

path = os.path.join(ROOT, "viewer", "maps.json")
config = json.load(open(path, encoding="utf-8"))
layout = Layout(os.path.join(ROOT, "renderer", "boundary", "malmo", "malmo-shots-north.json"))
dzi = "tiles/malmo-norr.dzi"
if not os.path.exists(os.path.join(ROOT, dzi)) and "--dry-run" not in sys.argv:
    raise SystemExit(f"{dzi} does not exist yet")

city = {
    "id": "malmo",
    "label": "Malmö",
    "places": "places-malmo.json",
    "quick": ["Centralstationen", "Gamla staden", "Västra Hamnen", "Turning Torso", "Dockan", "Malmö Live", "Triangeln", "Möllevången", "Pildammsparken", "Limhamn", "Hyllie", "Rosengård", "Kirseberg"],
    "about": "Malmö stad som en enda isometrisk pixelkarta med norr uppåt: staden innanför Yttre ringvägen med hamnen, Västra hamnen, Limhamn och Hyllie, ungefär 115 km² med en remsa av Öresund, i skalan <b>25 cm per pixel</b>. Kartan är renderad ur en 3D-modell av staden och sedan omritad i pixelstil av en bildmodell, ruta för ruta. Det här är första versionen: gatorna har ännu ingen trafik.",
}
entry = {
    "id": "malmo",
    "label": "Norr upp",
    "note": "Som en vanlig karta",
    "dzi": dzi,
    "headingDegrees": 0,
    "xMeters": layout.cmin * 512,
    "yMeters": (layout.rmax + 1) * 512,
    "city": "malmo",
    "grid": "malmo-grid-north",
    "origin": {"lat": 55.605, "lon": 13.0},
    "groundHeight": 41,
}
config["cities"] = [c for c in config.get("cities", []) if c["id"] != "malmo"] + [city]
config["maps"] = [m for m in config["maps"] if m["id"] != entry["id"]] + [entry]
print(json.dumps(entry, ensure_ascii=False))
if "--dry-run" in sys.argv:
    print("dry run: maps.json not written")
else:
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(config, handle, ensure_ascii=False, indent=2)
    print("written", path, "cities:", [c["id"] for c in config["cities"]], "maps:", [m["id"] for m in config["maps"]])
