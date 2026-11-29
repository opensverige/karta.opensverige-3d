"""Fetch the place names the viewer's search uses and write viewer/places.json.

usage: python scripts/fetch_places.py

Districts come from OpenStreetMap (place = town, village, suburb, quarter or neighbourhood inside
the mapped municipalities: Stockholm, relation 398021, Solna, 398040, Sundbyberg, 398039, and
Nacka, 398038).
A short list of landmarks is added by hand. Standard library only.
The data is (c) OpenStreetMap contributors, ODbL.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "viewer", "places.json")
QUERY = """
[out:json][timeout:90];
(area(3600398021); area(3600398040); area(3600398039); area(3600398038);)->.a;
node["place"~"^(town|village|suburb|quarter|neighbourhood)$"]["name"](area.a);
out body;
"""
# name, latitude, longitude
LANDMARKS = [
    ("Stadshuset", 59.3275, 18.0543),
    ("Kungliga slottet", 59.3268, 18.0717),
    ("Centralstationen", 59.3300, 18.0582),
    ("Sergels torg", 59.3326, 18.0649),
    ("Slussen", 59.3195, 18.0722),
    ("Vasamuseet", 59.3280, 18.0914),
    ("Skansen", 59.3270, 18.1037),
    ("Gröna Lund", 59.3233, 18.0964),
    ("Kaknästornet", 59.3350, 18.1267),
    ("Stockholms stadion", 59.3453, 18.0789),
    ("KTH", 59.3498, 18.0707),
    ("Stockholms universitet", 59.3650, 18.0580),
    ("Avicii Arena (Globen)", 59.2936, 18.0832),
    ("Tele2 Arena", 59.2908, 18.0850),
    ("Hammarbybacken", 59.3007, 18.1099),
    ("Skogskyrkogården", 59.2756, 18.1010),
    ("Bromma flygplats", 59.3544, 17.9417),
    ("Kista Science Tower", 59.4021, 17.9474),
    ("Västerbron", 59.3243, 18.0270),
    ("Flatenbadet", 59.2527, 18.1605),
]


def main():
    request = urllib.request.Request(
        "https://overpass-api.de/api/interpreter",
        data=urllib.parse.urlencode({"data": QUERY}).encode(),
        headers={"User-Agent": "pixelmap-viewer/0.1"},
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        document = json.loads(response.read().decode("utf-8"))
    places = {}
    for element in document.get("elements", []):
        name = (element.get("tags") or {}).get("name")
        if not name or name.startswith("Brf "):  # a housing co-operative is not a district
            continue
        kind = element["tags"]["place"]
        # a suburb wins over a smaller place of the same name
        rank = {"town": -1, "village": 0, "suburb": 0, "quarter": 1, "neighbourhood": 2}[kind]
        if name not in places or rank < places[name][0]:
            places[name] = (rank, {"name": name, "lat": round(element["lat"], 5), "lon": round(element["lon"], 5), "kind": "stadsdel"})
    out = [entry for _, entry in places.values()]
    for name, lat, lon in LANDMARKS:
        out.append({"name": name, "lat": lat, "lon": lon, "kind": "plats"})
    out.sort(key=lambda entry: entry["name"].lower())
    with open(OUT, "w", encoding="utf-8", newline="\n") as handle:
        json.dump({"source": "OpenStreetMap contributors, ODbL", "places": out}, handle, ensure_ascii=False, indent=0)
    print(f"{len(out)} places written to {OUT}")


if __name__ == "__main__":
    main()
