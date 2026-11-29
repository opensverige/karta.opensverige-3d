"""Fetch what moves along lines in the mapped municipalities from OpenStreetMap: the drivable
roads for the cars, the railway tracks for trains, the underground and trams, and the ferry lines.

usage: python traffic/fetch_life_roads.py [municipality ...]      (default: every one in AREAS)

Writes  traffic/data/osm-roads-<name>.json, osm-rails-<name>.json and osm-ferries-<name>.json, one
        of each per municipality (Overpass JSON: every way with its tags, its node ids and its
        geometry). A file that exists is kept; delete it to fetch again.
The data is (c) OpenStreetMap contributors, ODbL. Standard library only.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "traffic", "data")
# OpenStreetMap relation ids of the municipalities; an Overpass area id is 3600000000 + that
AREAS = {"stockholm": 398021, "solna": 398040, "sundbyberg": 398039, "nacka": 398038,
         "goteborg": 935611, "malmo": 935416}   # Göteborgs Stad and Malmö kommun (renderer/boundary/<city>/<city>-kommun-raw.json)
ROADS = "motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|motorway_link|trunk_link|primary_link|secondary_link|tertiary_link"
SERVERS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]


# what to ask for, per kind of line
FILTERS = {
    "roads": f'way["highway"~"^({ROADS})$"]["area"!="yes"]',
    # tracks in the open that trains run on in service: no tunnels, no yards and sidings
    "rails": 'way["railway"~"^(rail|subway|light_rail|tram|narrow_gauge)$"]["tunnel"!~"."]["service"!~"^(yard|siding|spur)$"]',
    "ferries": 'way["route"="ferry"]',
}


def fetch(name, relation, kind):
    query = f"""
[out:json][timeout:300];
area({3600000000 + relation})->.a;
{FILTERS[kind]}(area.a);
out body geom qt;
"""
    for attempt in range(6):
        server = SERVERS[attempt % len(SERVERS)]
        request = urllib.request.Request(server, data=urllib.parse.urlencode({"data": query}).encode(), headers={"User-Agent": "pixelmap-viewer/0.1"})
        try:
            with urllib.request.urlopen(request, timeout=400) as response:
                raw = response.read()
            document = json.loads(raw.decode("utf-8"))
            if "elements" in document and not document.get("remark"):
                return raw, len(document["elements"])
            print(f"{name}: no full answer from {server}: {str(document.get('remark'))[:80]}", flush=True)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            print(f"{name}: {server} {type(error).__name__} {str(error)[:80]}", flush=True)
        time.sleep(20 + 20 * attempt)
    raise SystemExit(f"{name}: no answer from the Overpass servers")


def main():
    os.makedirs(OUT, exist_ok=True)
    wanted = sys.argv[1:] or list(AREAS)
    for kind in FILTERS:
        for name, relation in AREAS.items():
            if name not in wanted:
                continue
            path = os.path.join(OUT, f"osm-{kind}-{name}.json")
            if os.path.exists(path):
                print(f"{kind} {name}: kept", flush=True)
                continue
            raw, ways = fetch(name, relation, kind)
            with open(path, "wb") as handle:
                handle.write(raw)
            print(f"{kind} {name}: {ways} ways, {len(raw) // 1024} KB", flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
