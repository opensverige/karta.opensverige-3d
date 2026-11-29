"""Places on the pixel maps for the organisations that have no exact address: viewer/opensverige/utan-adress.json.

usage: python scripts/make_opensverige_utan_adress.py [--refresh]

The site knows many organisations only to their municipality (Stockholm 75, Göteborg 22, Malmö 6). In
the prototype viewer/opensverige.html they stand in the city as outlined dots (Gustaf, 14 Nov
2026: they are not to be moved out of the city or collected in a box; he chose the dots after
seeing them beside balloons floating over the city, which took too much room). This script
gives each of them, in every map of the prototype:

  plats   open ground for the dot: a named park or square of its municipality from
          OpenStreetMap, never a spot inside a building, the nearest ones to where the site's
          places lie, at least SPACING metres apart; `namn` is the park's or square's name.

Reads   viewer/opensverige/orgs.json, viewer/maps.json (every map; an organisation gets places in its
        own city's maps), the municipalities' borders (BORDERS; for Malmö the city clip that its
        map is drawn to), the height pictures of the grid shots,
        and OpenStreetMap through Overpass (parks and squares with a name; buildings at the
        chosen spots). Both answers are kept in traffic/data/ and used again unless --refresh.
Writes  viewer/opensverige/utan-adress.json   { map id: { organisation id: { plats, namn } } }

Standard library and numpy only. Parks, squares and outlines: (c) OpenStreetMap contributors, ODbL.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "traffic"))
from build_life_roads import GRID_OF_HEADING, projector  # noqa: E402
from make_building_highlights import AGENT, inside, rings_of  # noqa: E402
from make_opensverige_layer import CITY_OF, DATA, city_of_map, grid_of, kept, map_config, on_the_map  # noqa: E402
from mapgrid import GRIDS  # noqa: E402

# the border inside which a municipality's dots may stand, under renderer/boundary/
BORDERS = {"0180": "stockholm-kommun-raw.json", "0184": "solna-kommun-raw.json", "0183": "sundbyberg-kommun-raw.json",
           "0182": "nacka-kommun-raw.json", "1480": "goteborg/goteborg-kommun-raw.json", "1280": "malmo/malmo-stad-klipp.json"}
SPACING = 260             # metres between two outlined dots at least
# where a municipality's dots gather, when the middle of the site's own places for it is not its
# centre (for Göteborg and Malmö it lies out in the suburbs): Gustaf Adolfs torg, Gustav Adolfs torg
MIDDLE = {"1480": (57.7072, 11.9668), "1280": (55.6050, 13.0038)}
OUT = os.path.join(ROOT, "viewer", "opensverige", "utan-adress.json")


def overpass(query):
    for server in ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"):
        for attempt in range(2):
            try:
                request = urllib.request.Request(server, data=urllib.parse.urlencode({"data": query}).encode(), headers=AGENT)
                with urllib.request.urlopen(request, timeout=200) as response:
                    return json.loads(response.read().decode("utf-8")).get("elements", [])
            except Exception as error:  # the public servers are often busy
                print(f"  {server}: {type(error).__name__} {error}", flush=True)
                time.sleep(8)
    raise SystemExit("no answer from the Overpass servers")


def border(name):
    """The municipality's outline as a list of (outer ring, holes), rings as (lat, lon) lists."""
    data = json.load(open(os.path.join(ROOT, "renderer", "boundary", name), encoding="utf-8"))
    features = data["features"] if "features" in data else [data] if "geometry" in data else data
    polygons = []
    for feature in features:
        geometry = feature.get("geometry") or feature.get("geojson") or feature
        parts = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
        for part in parts:
            rings = [[(lat, lon) for lon, lat in ring] for ring in part]
            polygons.append((rings[0], rings[1:]))
    return polygons


def within(polygons, lat, lon):
    return any(inside(outer, lat, lon) and not any(inside(hole, lat, lon) for hole in holes) for outer, holes in polygons)


def metres(a, b):
    return math.hypot((a[0] - b[0]) * 111320, (a[1] - b[1]) * 111320 * math.cos(math.radians(a[0])))


def main():
    refresh = "--refresh" in sys.argv
    orgs = [o for o in json.load(open(os.path.join(ROOT, "viewer", "opensverige", "orgs.json"), encoding="utf-8"))["orgs"] if o.get("pt") != "exakt"]
    config = json.load(open(os.path.join(ROOT, "viewer", "maps.json"), encoding="utf-8"))
    borders = {code: border(name) for code, name in BORDERS.items()}
    print(f"{len(orgs)} organisations without an exact address, {len(config['maps'])} maps", flush=True)
    out = {entry["id"]: {} for entry in config["maps"]}
    for city in sorted({CITY_OF[code] for code in BORDERS}):
        make_city(city, [o for o in orgs if CITY_OF[o["k"]] == city], config, borders, out, refresh)
    with open(OUT, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(out, handle, ensure_ascii=False)
    for key, value in out.items():
        print(f"{key}: {len(value)} organisations with open ground", flush=True)
    print("wrote viewer/opensverige/utan-adress.json", flush=True)


def make_city(city, orgs, config, borders, out, refresh):
    """Open ground for the organisations of one city, in each of that city's maps."""
    maps = [entry for entry in config["maps"] if city_of_map(entry) == city]
    codes = [code for code in BORDERS if CITY_OF[code] == city]
    if not orgs or not maps:
        return

    def pixel(entry, lat, lon):
        mconfig = map_config(entry, config)
        grid_dir = os.path.join(ROOT, "renderer", "output", GRIDS[grid_of(entry)]["shots"])
        spot = on_the_map(entry, mconfig, grid_dir, projector(entry, mconfig), lat, lon)
        return spot[0] if spot else None

    def everywhere(lat, lon):
        """The spot's pixel in every map of the city, or None if one of them does not show it."""
        found = {entry["id"]: pixel(entry, lat, lon) for entry in maps}
        return found if all(found.values()) else None

    # ---- outlined dots: named parks and squares of the municipality (one request per city)
    mine_borders = [borders[code] for code in codes]
    south = min(lat for polygons in mine_borders for outer, _ in polygons for lat, _ in outer)
    north = max(lat for polygons in mine_borders for outer, _ in polygons for lat, _ in outer)
    west = min(lon for polygons in mine_borders for outer, _ in polygons for _, lon in outer)
    east = max(lon for polygons in mine_borders for outer, _ in polygons for _, lon in outer)
    box = f"({south:.4f},{west:.4f},{north:.4f},{east:.4f})"
    kinds = ['way["leisure"="park"]["name"]', 'relation["leisure"="park"]["name"]', 'way["place"="square"]["name"]',
             'relation["place"="square"]["name"]', 'way["highway"="pedestrian"]["area"="yes"]["name"]']
    suffix = "" if city == "stockholm" else "-" + city
    places = kept(f"opensverige-oppen-mark{suffix}.json", lambda: overpass("[out:json][timeout:170];(" + "".join(k + box + ";" for k in kinds) + ");out center tags;"), refresh)
    spots = []
    for element in places:
        centre = element.get("center")
        if centre and element.get("tags", {}).get("name"):
            spots.append({"lat": centre["lat"], "lon": centre["lon"], "namn": element["tags"]["name"]})
    print(f"{city}: {len(spots)} named parks and squares in the area", flush=True)

    chosen = {}   # municipality -> candidate spots in the order they are to be used
    for code in codes:
        mine = [o for o in orgs if o["k"] == code]
        if not mine:
            continue
        middle = MIDDLE.get(code) or (sum(o["lat"] for o in mine) / len(mine), sum(o["lng"] for o in mine) / len(mine))
        near = sorted((s for s in spots if within(borders[code], s["lat"], s["lon"])), key=lambda s: metres(middle, (s["lat"], s["lon"])))
        picked = []
        for s in near:
            if all(metres((s["lat"], s["lon"]), (p["lat"], p["lon"])) >= SPACING for p in picked):
                picked.append(s)
            if len(picked) >= len(mine) * 2 + 6:
                break
        chosen[code] = picked

    # a spot inside a building is no open ground (the middle of a park's outline can be its pavilion)
    candidates = [s for picked in chosen.values() for s in picked]
    parts = "".join(f'way["building"](around:15,{s["lat"]},{s["lon"]});relation["building"](around:15,{s["lat"]},{s["lon"]});' for s in candidates)
    buildings = kept(f"opensverige-oppen-mark-hus{suffix}.json", lambda: overpass(f"[out:json][timeout:170];({parts});out geom;"), refresh)
    rings = [rings_of(element) for element in buildings]

    def built(s):
        return any(any(inside(ring, s["lat"], s["lon"]) for ring in outers) and not any(inside(ring, s["lat"], s["lon"]) for ring in holes)
                   for outers, holes in rings if outers)

    for code, picked in chosen.items():
        mine = sorted((o for o in orgs if o["k"] == code), key=lambda o: o["id"])
        free = []
        for s in picked:
            if built(s):
                continue
            s["px"] = everywhere(s["lat"], s["lon"])
            if s["px"]:
                free.append(s)
            if len(free) >= len(mine):
                break
        print(f"{BORDERS[code]}: {len(mine)} organisations, {len(free)} open places"
              + (f" (first: {', '.join(s['namn'] for s in free[:6])})" if free else ""), flush=True)
        for i, o in enumerate(mine):
            if not free:
                break
            s = free[i % len(free)]
            for key, spot in s["px"].items():
                out[key][o["id"]] = {"plats": spot, "namn": s["namn"]}


if __name__ == "__main__":
    main()
