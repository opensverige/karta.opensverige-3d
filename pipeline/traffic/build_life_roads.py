"""Turn the OpenStreetMap roads, railway tracks and ferry lines into what the viewer's cars,
trains and ferries move on, for each viewing direction. Also writes the water mask the small
boats keep to.

usage: python traffic/build_life_roads.py [map id ...] [--kind roads|rails|ferries|water]
       (default: every map of viewer/maps.json and every kind)

Reads   traffic/data/osm-<kind>-<municipality>.json of the map's city (CITY_AREAS; traffic/fetch_life_roads.py), viewer/maps.json, the
        height and colour pictures of each map's grid shots, and for the water the blend's
        water-small.png in the map's folder under diffusion/blocks
Writes  viewer/life/<map id>-<kind>.json and .bin for roads, rails and ferries, and
        viewer/life/<map id>-water.png (1/64 of the map's size, white where there is open water),
        all read by viewer/life.js

The roads are cut into edges between junctions and sampled every 4 m. For every sample and each
map the script works out where the road lies in the picture and whether it can be seen there.

Where in the picture depends on the road's height: a metre of height lifts a point 2.8 pixels.
The height is read from the shots themselves. A point of the road at height h lands on one pixel;
the height picture says how high the surface is that the camera sees in that pixel. If that is h,
the camera sees the road's own surface there. So the script walks up the vertical line over the
road point, metre by metre, and keeps the heights where the two agree. A street hidden behind a
house has no such height (the pixel shows the house, which is higher), an open street has one
(its own), a street under trees has the tree tops (told apart by their green), a bridge has its
deck and sometimes the water under it (so a bridge takes the highest, any other road the lowest).
Along an edge the heights are smoothed, and a sample counts as seen when its own height fits.

Tunnels are left out. A track is given one direction of travel (the one it is drawn in), so two
trains never meet head on. Nothing is routed; this is scenery.
"""
from __future__ import annotations

import glob
import json
import math
import os
import re
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from mapgrid import GRIDS  # noqa: E402

STEP = 4.0  # metres between samples
SHOT = 2048
H_LOW, H_HIGH = 16, 150  # metres above the ellipsoid that a road in the map can have
FIT = 1.5  # metres the seen surface may differ from the tried height
A = 6378137.0
F = 1 / 298.257223563
E2 = F * (2 - F)
CLASS = {
    "motorway": 0, "motorway_link": 0, "trunk": 0, "trunk_link": 0,
    "primary": 1, "primary_link": 1,
    "secondary": 2, "secondary_link": 2,
    "tertiary": 3, "tertiary_link": 3,
}
RAIL_CLASS = {"subway": 0, "rail": 1, "light_rail": 2, "tram": 3, "narrow_gauge": 4}
# a ferry line with one of these in its name is a ship to another country or to Gotland
SHIP_NAMES = ("helsing", "helsinki", "åbo", "turku", "tallinn", "riga", "mariehamn", "visby", "petersburg", "ventspils",
              "frederikshavn", "kiel", "grenaa", "travemünde", "świnoujście", "swinoujscie")
GRID_OF_HEADING = {45: "stockholm-grid-1", 0: "stockholm-grid-north"}
# the folder of a map's blend under diffusion/blocks, where it differs from the name of its tiles
MAP_FOLDER = {"stockholm-kommun": "stockholm"}
# the municipalities whose lines are drawn on a city's maps (a map without "city" in maps.json is Stockholm's)
CITY_AREAS = {"stockholm": ["stockholm", "solna", "sundbyberg", "nacka"], "goteborg": ["goteborg"], "malmo": ["malmo"]}
# Ferry lines out of Göteborg and Malmö run to Denmark and Germany: only their part within this
# border (under renderer/boundary/, with CLIP_MARGIN degrees around it) is kept, or 95 % of the
# samples would lie outside the map. Stockholm's lines are kept whole, as before.
CITY_CLIP = {"goteborg": "goteborg/goteborg-kommun-raw.json", "malmo": "malmo/malmo-stad-klipp.json"}
CLIP_MARGIN = 0.02


def clip_box(city):
    """lat0, lon0, lat1, lon1 of a city's border with a margin, or None."""
    if city not in CITY_CLIP:
        return None
    data = json.load(open(os.path.join(ROOT, "renderer", "boundary", CITY_CLIP[city]), encoding="utf-8"))
    lons, lats = [], []
    def walk(item):
        if isinstance(item, (list, tuple)) and len(item) == 2 and all(isinstance(v, (int, float)) for v in item):
            lons.append(item[0]); lats.append(item[1])
        elif isinstance(item, (list, tuple)):
            for part in item:
                walk(part)
    for feature in data.get("features", []):
        walk(feature["geometry"]["coordinates"])
    return (min(lats) - CLIP_MARGIN, min(lons) - CLIP_MARGIN, max(lats) + CLIP_MARGIN, max(lons) + CLIP_MARGIN)


def clipped(ways, box):
    """The ways cut to their runs inside the box (each run at least two points)."""
    out = []
    for way in ways:
        run = []
        for node, (lat, lon) in zip(way["nodes"], way["points"]):
            if box[0] <= lat <= box[2] and box[1] <= lon <= box[3]:
                run.append((node, (lat, lon)))
                continue
            if len(run) >= 2:
                out.append(dict(way, nodes=[n for n, _ in run], points=[q for _, q in run]))
            run = []
        if len(run) >= 2:
            out.append(dict(way, nodes=[n for n, _ in run], points=[q for _, q in run]))
    return out


def city_of(entry):
    return entry.get("city", "stockholm")


def map_config(entry, config):
    """The configuration a map is drawn in: another city's map has its own origin."""
    return dict(config, origin=entry["origin"]) if "origin" in entry else config


def read_ways(kind, city="stockholm"):
    ways = {}
    for name in CITY_AREAS[city]:
        path = os.path.join(ROOT, "traffic", "data", f"osm-{kind}-{name}.json")
        if not os.path.exists(path):
            continue
        for element in json.load(open(path, encoding="utf-8"))["elements"]:
            if element.get("type") == "way" and "geometry" in element:
                ways[element["id"]] = element
    kept = []
    for way in ways.values():
        tags = way.get("tags", {})
        if tags.get("tunnel", "no") != "no" or tags.get("covered", "no") == "yes":
            continue
        nodes, points = list(way["nodes"]), [(p["lat"], p["lon"]) for p in way["geometry"]]
        if len(nodes) < 2 or len(nodes) != len(points):
            continue
        if kind == "roads":
            oneway = tags.get("oneway") in ("yes", "true", "1") or tags["highway"] in ("motorway", "motorway_link") or tags.get("junction") in ("roundabout", "circular")
            if tags.get("oneway") == "-1":
                nodes.reverse()
                points.reverse()
                oneway = True
            group = CLASS.get(tags["highway"], 4)
        elif kind == "rails":
            oneway = True  # one direction of travel per track
            group = RAIL_CLASS.get(tags.get("railway"), 1)
        else:
            oneway = False
            name = (tags.get("name", "") + " " + tags.get("operator", "")).lower()
            ship = tags.get("motor_vehicle") == "yes" or tags.get("motorcar") == "yes" or any(word in name for word in SHIP_NAMES)
            group = 1 if ship else 0
        kept.append({
            "nodes": nodes,
            "points": points,
            "class": group,
            "oneway": oneway,
            "bridge": kind != "ferries" and tags.get("bridge", "no") != "no",
        })
    return kept


def make_edges(ways, origin):
    """Cut the ways at junctions and sample them. Returns the edges and the samples' lat, lon."""
    use = {}
    for way in ways:
        for node in way["nodes"]:
            use[node] = use.get(node, 0) + 1
        use[way["nodes"][0]] += 1
        use[way["nodes"][-1]] += 1
    index = {}
    lat0, lon0 = math.radians(origin["lat"]), math.radians(origin["lon"])
    radius = 6371008.0
    edges, lats, lons = [], [], []
    total = 0
    for way in ways:
        nodes, points = way["nodes"], way["points"]
        first = 0
        for k in range(1, len(nodes)):
            if use[nodes[k]] < 2 and k < len(nodes) - 1:
                continue
            part = np.array(points[first : k + 1], dtype=np.float64)
            east = radius * math.cos(lat0) * (np.radians(part[:, 1]) - lon0)
            north = radius * (np.radians(part[:, 0]) - lat0)
            along = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(east), np.diff(north)))])
            if along[-1] >= 1.0:
                count = max(2, int(round(along[-1] / STEP)) + 1)
                at = np.linspace(0.0, along[-1], count)
                lats.append(np.interp(at, along, part[:, 0]))
                lons.append(np.interp(at, along, part[:, 1]))
                a = index.setdefault(nodes[first], len(index))
                b = index.setdefault(nodes[k], len(index))
                edges.append({"from": a, "to": b, "start": total, "count": count, "class": way["class"], "oneway": way["oneway"], "bridge": way["bridge"]})
                total += count
            first = k
    return edges, len(index), np.concatenate(lats), np.concatenate(lons)


def projector(entry, config):
    """For arrays of lat, lon: the pixel of the point at height 0, and the pixels one metre of height moves it."""
    mpp = config["metersPerPixel"]
    la, lo = math.radians(config["origin"]["lat"]), math.radians(config["origin"]["lon"])
    east = np.array([-math.sin(lo), math.cos(lo), 0.0])
    north = np.array([-math.sin(la) * math.cos(lo), -math.sin(la) * math.sin(lo), math.cos(la)])
    up = np.array([math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)])
    a = math.radians(entry["headingDegrees"])
    right = east * math.cos(a) - north * math.sin(a)
    forward = east * math.sin(a) + north * math.cos(a)
    n0 = A / math.sqrt(1 - E2 * math.sin(la) ** 2)
    origin = np.array([n0 * math.cos(la) * math.cos(lo), n0 * math.cos(la) * math.sin(lo), n0 * (1 - E2) * math.sin(la)])

    def project(lat, lon):
        phi, lam = np.radians(lat), np.radians(lon)
        n = A / np.sqrt(1 - E2 * np.sin(phi) ** 2)
        normal = np.stack([np.cos(phi) * np.cos(lam), np.cos(phi) * np.sin(lam), np.sin(phi)], axis=1)
        point = np.stack([n * np.cos(phi) * np.cos(lam), n * np.cos(phi) * np.sin(lam), n * (1 - E2) * np.sin(phi)], axis=1) - origin
        x0 = (point @ right - entry["xMeters"]) / mpp
        y0 = (entry["yMeters"] - (point @ forward + point @ up) / math.sqrt(2)) / mpp
        dx = (normal @ right) / mpp
        dy = -(normal @ forward + normal @ up) / math.sqrt(2) / mpp
        return x0, y0, dx, dy

    return project


def scan_shot(job):
    """Walk up the vertical line over every sample of one shot. Returns low, high, green per sample."""
    grid_dir, col, row, x0, y0, dx, dy = job
    here = os.path.join(grid_dir, f"shot_{col}_{row}")
    above = os.path.join(grid_dir, f"shot_{col}_{row + 1}")
    count = len(x0)
    low = np.full(count, np.nan, dtype=np.float32)
    high = np.full(count, np.nan, dtype=np.float32)
    green = np.zeros(count, dtype=bool)
    if not os.path.exists(here + "-height.png"):
        return low, high, green
    heights = np.full((2 * SHOT, SHOT), 255, dtype=np.uint8)
    colours = np.zeros((2 * SHOT, SHOT, 3), dtype=np.uint8)
    heights[SHOT:] = np.asarray(Image.open(here + "-height.png").convert("L"))
    colours[SHOT:] = np.asarray(Image.open(here + "-color.png").convert("RGB"))
    if os.path.exists(above + "-height.png"):
        heights[:SHOT] = np.asarray(Image.open(above + "-height.png").convert("L"))
        colours[:SHOT] = np.asarray(Image.open(above + "-color.png").convert("RGB"))
    tried = np.arange(H_LOW, H_HIGH + 1, dtype=np.float32)
    xs = np.rint(x0[:, None] + dx[:, None] * tried[None, :]).astype(np.int64)
    ys = np.rint(y0[:, None] + dy[:, None] * tried[None, :]).astype(np.int64) + SHOT  # y0 is counted from this shot's top
    inside = (xs >= 0) & (xs < SHOT) & (ys >= 0) & (ys < 2 * SHOT)
    seen = heights[np.clip(ys, 0, 2 * SHOT - 1), np.clip(xs, 0, SHOT - 1)].astype(np.float32)
    miss = np.abs(seen - tried[None, :])
    fits = inside & (miss <= FIT)
    any_fit = fits.any(axis=1)
    rows = np.flatnonzero(any_fit)
    if rows.size == 0:
        return low, high, green
    first = fits[rows].argmax(axis=1)
    # the surface gives up to three heights in a row that fit: take the closest of them
    best = first.copy()
    for step in (1, 2):
        later = np.minimum(first + step, len(tried) - 1)
        better = fits[rows, later] & (miss[rows, later] < miss[rows, best]) & (later == best + 1)
        best = np.where(better, later, best)
    low[rows] = tried[best]
    green_px = colours[np.clip(ys[rows, best], 0, 2 * SHOT - 1), np.clip(xs[rows, best], 0, SHOT - 1)].astype(np.int16)
    green[rows] = (green_px[:, 1] > green_px[:, 0] + 10) & (green_px[:, 1] > green_px[:, 2] + 10)
    # the highest fit within 45 m of the lowest: a bridge's deck over the water under it
    window = fits[rows] & (tried[None, :] <= (tried[first] + 45)[:, None])
    last = window.shape[1] - 1 - window[:, ::-1].argmax(axis=1)
    high[rows] = tried[last]
    return low, high, green


def rolling_median(values, half):
    out = np.empty_like(values)
    for i in range(len(values)):
        out[i] = np.median(values[max(0, i - half) : i + half + 1])
    return out


def build_water(entry, config):
    """The open water of a map at 1/64 of its size, for the small boats."""
    tiles = os.path.splitext(os.path.basename(entry["dzi"]))[0]
    source = os.path.join(ROOT, "diffusion", "blocks", MAP_FOLDER.get(tiles, tiles), "water-small.png")
    mask = Image.open(source).convert("L")
    small = mask.resize((mask.width // 8, mask.height // 8), Image.Resampling.BOX)
    # a cell is water when nearly all of it is: the boats then keep off the shores by themselves
    water = small.point(lambda value: 255 if value >= 250 else 0)
    out = os.path.join(ROOT, "viewer", "life", f"{entry['id']}-water.png")
    water.save(out, optimize=True)
    share = float((np.asarray(water) > 0).mean())
    print(f"{entry['id']} water: {water.width} x {water.height} cells, {share * 100:.1f}% water, {os.path.getsize(out) // 1024} KB", flush=True)


def build(entry, config, kind, edges, nodes, lat, lon):
    grid = entry.get("grid") or GRID_OF_HEADING[int(entry["headingDegrees"])]
    grid_dir = os.path.join(ROOT, "renderer", "output", GRIDS[grid]["shots"])
    x0, y0, dx, dy = projector(entry, map_config(entry, config))(lat, lon)
    cmin, rmax = int(round(entry["xMeters"] / 512)), int(round(entry["yMeters"] / 512)) - 1
    # the shot a sample lies in at the lowest height tried; higher up it moves up the picture
    px, py = x0 + dx * H_LOW, y0 + dy * H_LOW
    col = cmin + np.floor(px / SHOT).astype(np.int64)
    row = rmax - np.floor(py / SHOT).astype(np.int64)
    order = np.lexsort((row, col))
    keys = np.stack([col[order], row[order]], axis=1)
    cuts = np.flatnonzero(np.any(np.diff(keys, axis=0) != 0, axis=1)) + 1
    groups = np.split(order, cuts)
    jobs = []
    for group in groups:
        c, r = int(col[group[0]]), int(row[group[0]])
        jobs.append((grid_dir, c, r, (x0[group] - (c - cmin) * SHOT).astype(np.float32), (y0[group] - (rmax - r) * SHOT).astype(np.float32), dx[group].astype(np.float32), dy[group].astype(np.float32)))
    low = np.full(len(lat), np.nan, dtype=np.float32)
    high = np.full(len(lat), np.nan, dtype=np.float32)
    green = np.zeros(len(lat), dtype=bool)
    with Pool(6) as pool:
        for group, (g_low, g_high, g_green) in zip(groups, pool.imap(scan_shot, jobs, chunksize=4)):
            low[group], high[group], green[group] = g_low, g_high, g_green

    height = np.full(len(lat), float(entry.get("groundHeight", 45)), dtype=np.float32)
    visible = np.zeros(len(lat), dtype=np.uint8)
    for edge in edges:
        a, b = edge["start"], edge["start"] + edge["count"]
        own = high[a:b] if edge["bridge"] else low[a:b]
        # a ferry line lies on water, which is never the green of a tree top
        valid = ~np.isnan(own) if edge["bridge"] or kind == "ferries" else (~np.isnan(own) & ~green[a:b])
        where = np.flatnonzero(valid)
        if where.size == 0:
            continue
        smooth = rolling_median(own[where], 5)
        fits = np.abs(own[where] - smooth) <= 1.6
        if not fits.any():
            continue
        line = np.interp(np.arange(b - a), where[fits], smooth[fits])
        if b - a >= 5:
            line = np.convolve(np.pad(line, 2, mode="edge"), np.ones(5) / 5, mode="valid")
        height[a:b] = line
        visible[a + where[fits]] = 1
    x = (x0 + dx * height).astype(np.float32)
    y = (y0 + dy * height).astype(np.float32)

    start = np.array([edge["start"] for edge in edges] + [len(lat)], dtype=np.uint32)
    info = np.array([edge["class"] | (8 if edge["oneway"] else 0) | (16 if edge["bridge"] else 0) for edge in edges], dtype=np.uint8)
    out = os.path.join(ROOT, "viewer", "life")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, f"{entry['id']}-{kind}.bin"), "wb") as handle:
        handle.write(start.tobytes())
        handle.write(np.array([edge["from"] for edge in edges], dtype=np.uint32).tobytes())
        handle.write(np.array([edge["to"] for edge in edges], dtype=np.uint32).tobytes())
        handle.write(x.tobytes())
        handle.write(y.tobytes())
        handle.write(info.tobytes())
        handle.write(visible.tobytes())
    meta = {
        "edges": len(edges),
        "samples": int(len(lat)),
        "nodes": nodes,
        "stepMeters": STEP,
        "kilometres": round(len(lat) * STEP / 1000),
        "seenShare": round(float(visible.mean()), 3),
        "source": "OpenStreetMap contributors, ODbL",
    }
    with open(os.path.join(out, f"{entry['id']}-{kind}.json"), "w", encoding="utf-8") as handle:
        json.dump(meta, handle)
    of_class = np.repeat(info & 7, np.diff(start).astype(np.int64))
    by_class = [round(float(visible[of_class == k].mean()), 2) if (of_class == k).any() else None for k in range(5)]
    print(f"{entry['id']} {kind}: {len(edges)} edges, {len(lat)} samples, {meta['kilometres']} km, seen {meta['seenShare']:.2f} (by class {by_class}), a height found for {float((~np.isnan(low)).mean()):.2f}", flush=True)


def main():
    config = json.load(open(os.path.join(ROOT, "viewer", "maps.json"), encoding="utf-8"))
    args = sys.argv[1:]
    kinds = ["roads", "rails", "ferries", "water"]
    if "--kind" in args:
        kinds = [args[args.index("--kind") + 1]]
        del args[args.index("--kind") : args.index("--kind") + 2]
    entries = [entry for entry in config["maps"] if not args or entry["id"] in args]
    for kind in kinds:
        if kind == "water":
            for entry in entries:
                build_water(entry, config)
            continue
        for city in sorted({city_of(entry) for entry in entries}):
            ways = read_ways(kind, city)
            if kind == "ferries" and clip_box(city):
                ways = clipped(ways, clip_box(city))
            if not ways:
                print(f"{kind} {city}: no ways fetched, skipped", flush=True)
                continue
            mine = [entry for entry in entries if city_of(entry) == city]
            edges, nodes, lat, lon = make_edges(ways, map_config(mine[0], config)["origin"])
            print(f"{kind} {city}: {len(ways)} ways, {len(edges)} edges, {nodes} junctions and ends, {len(lat)} samples", flush=True)
            for entry in mine:
                build(entry, config, kind, edges, nodes, lat, lon)


if __name__ == "__main__":
    main()
