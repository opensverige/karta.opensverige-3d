"""Put the organisations of karta.opensverige.se on the pixel maps, for the prototype viewer/opensverige.html.

usage: python scripts/make_opensverige_layer.py [--refresh] [--refresh-buildings]

Reads   the site's own map data, https://karta.opensverige.se/api/karta.json (CC BY 4.0), and the
        labels of its types, offers and areas from its public repository (opensverige/ai-kartan);
        both are kept in traffic/data/ so that a second run needs no network unless --refresh;
        OpenStreetMap's buildings are asked for only around address points not asked about before
        (all of them again with --refresh-buildings),
        viewer/maps.json, and the height pictures of each map's grid shots
Writes  viewer/opensverige/orgs.json                 the organisations inside the maps and, per
                                                     map, where each marker stands and which
                                                     building is theirs
        viewer/opensverige/hus/<map>-<building>.png  a building's own pixels in that map: white,
                                                     with the shape in the alpha channel
        viewer/opensverige/site/ikoner/typ/<type>.png  the site's icons for the types that have one
        traffic/data/opensverige-buildings.json      the OpenStreetMap outlines found

Which organisations. Those whose municipality is drawn on the maps (KOMMUNER below): Stockholm,
Solna, Sundbyberg and Nacka on Stockholm's two maps, Göteborg and Malmö on theirs (CITY_OF says
which city's maps a municipality is drawn on; Malmö's map is the city inside the ring road, so an
organisation further out is in the list but not on the map). Sole traders
(enskild_firma) are left out: the site's data licence says they are personal data and are not to
be compiled further.

Where a marker stands. The site says of every organisation whether its position is an address
("exakt") or only its municipality ("kommun", a place in a grid, not an address).
- An address: the OpenStreetMap building that holds the point is fetched (one Overpass request
  for all of them), and its pixels are found in each map the way make_building_highlights.py
  does. The marker stands in the middle of those pixels, and the building can be lit.
- A municipality-level place, or an address with no building within 40 m: the marker stands on
  whatever the map shows at that spot. The vertical line over the point is walked, and the lowest
  height that the height picture agrees with is kept.

The Overpass request sends the organisations' published coordinates to overpass-api.de. Standard
library, numpy and Pillow only. Organisation data: OpenSverige AI-kartan, karta.opensverige.se,
CC BY 4.0. Outlines: (c) OpenStreetMap contributors, ODbL.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "traffic"))
from build_life_roads import GRID_OF_HEADING, projector  # noqa: E402
from make_building_highlights import AGENT, Frame, fetch_json, find_pixels, heights_of, inside, rings_of  # noqa: E402
from mapgrid import GRIDS  # noqa: E402

SITE = "https://karta.opensverige.se"
REPO = "https://raw.githubusercontent.com/opensverige/ai-kartan/main"
KOMMUNER = {"0180": "Stockholm", "0184": "Solna", "0183": "Sundbyberg", "0182": "Nacka", "1480": "Göteborg", "1280": "Malmö"}  # the municipalities drawn on the maps
CITY_OF = {"0180": "stockholm", "0184": "stockholm", "0183": "stockholm", "0182": "stockholm", "1480": "goteborg", "1280": "malmo"}
CITIES = {  # the prototype's cities: name, county, and the municipalities named in its text
    "stockholm": {"namn": "Stockholm", "lan": "Stockholms län", "text": "Stockholm, Solna, Sundbyberg och Nacka"},
    "goteborg": {"namn": "Göteborg", "lan": "Västra Götalands län", "text": "Göteborg"},
    "malmo": {"namn": "Malmö", "lan": "Skåne län", "text": "Malmö, innanför Yttre ringvägen"},
}


def city_of_map(entry):
    return entry.get("city", "stockholm")


def map_config(entry, config):
    """The configuration a map is drawn in: another city's map has its own origin."""
    return dict(config, origin=entry["origin"]) if "origin" in entry else config


def grid_of(entry):
    return entry.get("grid") or GRID_OF_HEADING[int(entry["headingDegrees"])]
REACH = 40  # metres from an address point within which its building is looked for
DATA = os.path.join(ROOT, "traffic", "data")
OUT = os.path.join(ROOT, "viewer", "opensverige")


def kept(name, fetch, refresh):
    """A fetched file, kept in traffic/data between runs."""
    path = os.path.join(DATA, name)
    if refresh or not os.path.exists(path):
        value = fetch()
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False)
        return value
    return json.load(open(path, encoding="utf-8"))


def labels():
    out = {}
    for name, key in (("typer", "typer"), ("erbjuder", "erbjuder"), ("omraden", "omraden")):
        rows = fetch_json(f"{REPO}/data/taxonomi/{name}.json")
        out[key] = {row["id"]: row["label"] for row in rows}
        if name == "typer":
            out["typerPlural"] = {row["id"]: row.get("plural", row["label"]) for row in rows}
    return out


def buildings_near(points):
    """Every OpenStreetMap building within REACH metres of any of the points, in one request."""
    parts = "".join(f'way["building"](around:{REACH},{lat},{lon});relation["building"](around:{REACH},{lat},{lon});' for lat, lon in points)
    query = f"[out:json][timeout:170];({parts});out geom;"
    for server in ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"):
        for attempt in range(2):
            try:
                request = urllib.request.Request(server, data=urllib.parse.urlencode({"data": query}).encode(), headers=AGENT)
                with urllib.request.urlopen(request, timeout=200) as response:
                    return json.loads(response.read().decode("utf-8")).get("elements", [])
            except Exception as error:  # the public servers are often busy
                print(f"  {server}: {type(error).__name__} {error}", flush=True)
                time.sleep(8)
    raise RuntimeError("no answer from the Overpass servers")


def buildings_for(name, points, ask_all):
    """The buildings near a city's address points, asking Overpass only for points it was not asked about before.

    The file in traffic/data holds {"covered": the points asked about, "elements": what came back}.
    Outlines in OpenStreetMap seldom change, and the public servers are often busy (18 Nov 2026:
    502 and timeouts for a quarter of an hour), so a run where no point is new needs no answer from
    them. --refresh-buildings asks again for every point."""
    path = os.path.join(DATA, name)
    cache, legacy = {"covered": [], "elements": []}, False
    if os.path.exists(path):
        old = json.load(open(path, encoding="utf-8"))
        legacy = isinstance(old, list)
        if legacy:
            # before 18 Nov 2026 the file was the elements alone, fetched around every point of that
            # run: a point with a building within REACH in them counts as asked about
            cache = {"covered": [list(p) for p in points if building_of(p[0], p[1], old) is not None], "elements": old}
        else:
            cache = old
    def spot(p):
        return (round(p[0], 6), round(p[1], 6))
    covered = {spot(p) for p in cache["covered"]}
    ask = list(points) if ask_all else [p for p in points if spot(p) not in covered]
    if ask:
        print(f"  asking Overpass about {len(ask)} address points", flush=True)
        try:
            fresh = buildings_near(ask)
        except RuntimeError as error:
            raise SystemExit(f"{name}: {error}, for {len(ask)} new address points; nothing was written, try again later")
        by_id = {} if ask_all else {(e["type"], e["id"]): e for e in cache["elements"]}
        by_id.update({(e["type"], e["id"]): e for e in fresh})
        cache = {"covered": sorted([list(p) for p in ({spot(p) for p in ask} | (set() if ask_all else covered))]),
                 "elements": list(by_id.values())}
    if ask or legacy:
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(cache, handle, ensure_ascii=False)
    return cache["elements"]


def building_of(lat, lon, found):
    """The building that holds the point, else the nearest one within REACH; None when there is none."""
    best, best_far = None, 1e9
    for element in found:
        outers, holes = rings_of(element)
        if not outers:
            continue
        key = f"{element['type'][0]}{element['id']}"
        if any(inside(ring, lat, lon) for ring in outers) and not any(inside(ring, lat, lon) for ring in holes):
            return {"key": key, "outers": outers, "holes": holes, "holdsPoint": True, "metersAway": 0.0}
        far = min(math.hypot((la - lat) * 111320, (lo - lon) * 111320 * math.cos(math.radians(lat))) for ring in outers for la, lo in ring)
        if far < best_far:
            best, best_far = {"key": key, "outers": outers, "holes": holes, "holdsPoint": False}, far
    if best is None or best_far > REACH:
        return None
    best["metersAway"] = round(best_far, 1)
    return best


def on_the_map(entry, config, grid_dir, project, lat, lon):
    """The pixel of whatever the map shows at a spot: the lowest height the height picture agrees with."""
    cmin, rmax = int(round(entry["xMeters"] / 512)), int(round(entry["yMeters"] / 512)) - 1
    x0, y0, dx, dy = (float(value[0]) for value in project(np.array([lat]), np.array([lon])))
    heights = np.arange(15, 151, dtype=np.float64)
    xs, ys = x0 + dx * heights, y0 + dy * heights
    left, top = int(math.floor(xs.min())) - 1, int(math.floor(ys.min())) - 1
    right, bottom = int(math.ceil(xs.max())) + 2, int(math.ceil(ys.max())) + 2
    if right <= 0 or bottom <= 0:
        return None
    picture = heights_of(grid_dir, cmin, rmax, max(left, 0), max(top, 0), right, bottom)
    cols = np.clip(np.round(xs).astype(int) - max(left, 0), 0, picture.shape[1] - 1)
    rows = np.clip(np.round(ys).astype(int) - max(top, 0), 0, picture.shape[0] - 1)
    seen = picture[rows, cols].astype(np.float64)
    if (seen == 255).all():
        return None  # outside what is drawn
    agree = np.abs(seen - heights) <= 1.2
    height = float(heights[agree].min()) if agree.any() else float(np.median(seen[seen < 255]))
    return [round(x0 + dx * height, 1), round(y0 + dy * height, 1)], height


def site_icons(types):
    """The site's own icon for a type, where it has one (public/ikoner/typ/<id>.png)."""
    folder = os.path.join(OUT, "site", "ikoner", "typ")
    os.makedirs(folder, exist_ok=True)
    have = {}
    for kind in types:
        try:
            request = urllib.request.Request(f"{SITE}/ikoner/typ/{kind}.png", headers=AGENT)
            with urllib.request.urlopen(request, timeout=30) as response:
                if "image" not in response.headers.get("Content-Type", ""):
                    continue
                with open(os.path.join(folder, f"{kind}.png"), "wb") as handle:
                    handle.write(response.read())
            have[kind] = f"opensverige/site/ikoner/typ/{kind}.png"
        except urllib.error.HTTPError:
            pass
    return have


def main():
    refresh = "--refresh" in sys.argv
    os.makedirs(DATA, exist_ok=True)
    os.makedirs(os.path.join(OUT, "hus"), exist_ok=True)
    source = kept("opensverige-karta.json", lambda: fetch_json(f"{SITE}/api/karta.json"), refresh)
    names = kept("opensverige-taxonomi.json", labels, refresh)
    orgs = [o for o in source["organisationer"] if o.get("k") in KOMMUNER and o.get("lat") is not None and o.get("t") != "enskild_firma"]
    print(f"{len(source['organisationer'])} organisations on the site, {len(orgs)} inside the maps "
          f"({sum(o['pt'] == 'exakt' for o in orgs)} with an address)", flush=True)

    exact = [o for o in orgs if o.get("pt") == "exakt"]
    found = []
    for city in CITIES:
        points = sorted({(o["lat"], o["lng"]) for o in exact if CITY_OF[o["k"]] == city})
        if not points:
            continue
        # one file per city, kept apart, so a city added later does not ask again for the others
        name = "opensverige-buildings.json" if city == "stockholm" else f"opensverige-buildings-{city}.json"
        mine = buildings_for(name, points, "--refresh-buildings" in sys.argv)
        print(f"{city}: {len(mine)} buildings near {len(points)} address points", flush=True)
        found += mine

    config = json.load(open(os.path.join(ROOT, "viewer", "maps.json"), encoding="utf-8"))
    building = {}
    for o in exact:
        hit = building_of(o["lat"], o["lng"], found)
        if hit is None:
            print(f"  {o['n']}: no building within {REACH} m of its address point", flush=True)
            continue
        building[o["id"]] = hit
        if not hit["holdsPoint"]:
            print(f"  {o['n']}: nearest building, {hit['metersAway']} m from the point", flush=True)

    out = {
        "generated_at": source.get("generated_at"), "license": source.get("license"), "attribution": source.get("attribution"),
        "site": SITE, "total": len(source["organisationer"]), "kommuner": KOMMUNER, "labels": names,
        "stader": {city: dict(about, kommuner=[k for k, c in CITY_OF.items() if c == city]) for city, about in CITIES.items()},
        "typikoner": site_icons(sorted({o["t"] for o in orgs})), "hus": {}, "orgs": [dict(o, at={}) for o in orgs],
    }
    for o in out["orgs"]:
        o["stad"] = CITY_OF[o["k"]]
        if o["id"] in building:  # 0 when the point lies in the building; more means the nearest one was taken
            o["husavstand"] = building[o["id"]]["metersAway"]
    for entry in config["maps"]:
        mconfig = map_config(entry, config)
        frame = Frame(mconfig)
        grid_dir = os.path.join(ROOT, "renderer", "output", GRIDS[grid_of(entry)]["shots"])
        project = projector(entry, mconfig)
        houses, lit, loose, missing = {}, 0, 0, 0
        for o in out["orgs"]:
            if o["stad"] != city_of_map(entry):
                continue
            hit = building.get(o["id"])
            if hit is not None and hit["key"] not in houses:
                pixels = find_pixels(entry, mconfig, frame, hit)
                if pixels is None:
                    houses[hit["key"]] = None
                else:
                    mask = np.asarray(pixels["mask"])
                    rows, cols = np.nonzero(mask > 127)
                    picture = np.full(mask.shape + (4,), 255, dtype=np.uint8)
                    picture[..., 3] = mask
                    name = f"{entry['id']}-{hit['key']}.png"
                    Image.fromarray(picture, "RGBA").save(os.path.join(OUT, "hus", name), optimize=True)
                    houses[hit["key"]] = {
                        "picture": "opensverige/hus/" + name, "x": pixels["x"], "y": pixels["y"], "w": pixels["w"], "h": pixels["h"],
                        "pin": [round(pixels["x"] + float(cols.mean()), 1), round(pixels["y"] + float(rows.mean()), 1)],
                        "top": pixels["top"], "pixels": pixels["pixels"],
                    }
            house = houses.get(hit["key"]) if hit is not None else None
            if house is not None:
                o["at"][entry["id"]] = {"pin": house["pin"], "top": house["top"], "hus": hit["key"]}
                lit += 1
                continue
            spot = on_the_map(entry, mconfig, grid_dir, project, o["lat"], o["lng"])
            if spot is None:
                missing += 1
                continue
            o["at"][entry["id"]] = {"pin": spot[0], "top": spot[0], "hus": None}
            loose += 1
        out["hus"][entry["id"]] = {key: {k: v for k, v in house.items() if k not in ("pin", "top")} for key, house in houses.items() if house is not None}
        print(f"{entry['id']}: {lit} organisations with their building ({len(out['hus'][entry['id']])} buildings), "
              f"{loose} placed on the map without one, {missing} outside the picture", flush=True)
    with open(os.path.join(OUT, "orgs.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(out, handle, ensure_ascii=False)
    print("wrote viewer/opensverige/orgs.json", flush=True)


if __name__ == "__main__":
    main()
