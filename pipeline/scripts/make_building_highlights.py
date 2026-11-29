"""Find the building at each company's address in the maps, pixel by pixel, for the viewer's highlights.

usage: python scripts/make_building_highlights.py

Reads   viewer/companies.json: a list of {"name", "address"} (and after the first run "lat",
        "lon" and the building's outline, kept so the lookups are not repeated),
        viewer/maps.json, and the height pictures of each map's grid shots
Writes  viewer/life/highlights/<map id>-<slug>.png   the building's own pixels in that map:
                                                     a light tint, with an outline around it
        viewer/life/<map id>-highlights.json         where each picture goes, and where to put
                                                     the name and a far-away marker

How a building's pixels are found. The address is looked up in OpenStreetMap (Nominatim), and the
building whose outline holds that point is fetched (Overpass). Every pixel of a shot has a
height, so the place on the ground of what it shows can be worked back: a pixel belongs to the
building when that place lies inside the outline, or within a metre of it (walls; the height is
whole metres, so a wall's place is known to about half a metre). Roof and the walls the camera
sees are found this way, and nothing that stands in front of the building is included.

The lookups send the addresses to openstreetmap.org and overpass-api.de. Standard library, numpy
and Pillow only. The data is (c) OpenStreetMap contributors, ODbL.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request

import numpy as np
from PIL import Image, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "traffic"))
from build_life_roads import GRID_OF_HEADING, projector  # noqa: E402
from mapgrid import GRIDS  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
SHOT = 2048
H_LOW, H_HIGH = 15, 170  # metres above the ellipsoid a building's pixels can have
WALL_METERS = 1.0  # a pixel this close to the outline counts as the building's wall
TINT = (255, 196, 84)  # the viewer's accent, a little lighter
AGENT = {"User-Agent": "pixelmap-viewer/0.1"}
A = 6378137.0
F = 1 / 298.257223563
E2 = F * (2 - F)


def slug(name):
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


def fetch_json(url, data=None):
    request = urllib.request.Request(url, data=data, headers=AGENT)
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.loads(response.read().decode("utf-8"))


def geocode(address):
    street, _, city = address.partition(",")
    query = urllib.parse.urlencode({"street": street.strip(), "city": city.strip() or "Stockholm", "country": "Sweden", "format": "json", "limit": 1})
    found = fetch_json("https://nominatim.openstreetmap.org/search?" + query)
    if not found:
        raise SystemExit(f"address not found: {address}")
    return float(found[0]["lat"]), float(found[0]["lon"])


def rings_of(element):
    """Outer rings and holes of an OpenStreetMap building, as lists of (lat, lon)."""
    if element["type"] == "way":
        return [[(p["lat"], p["lon"]) for p in element["geometry"]]], []
    outers, holes = [], []
    for member in element.get("members", []):
        if member.get("type") == "way" and "geometry" in member:
            ring = [(p["lat"], p["lon"]) for p in member["geometry"]]
            (holes if member.get("role") == "inner" else outers).append(ring)
    return outers, holes


def inside(ring, lat, lon):
    hit = False
    for (la0, lo0), (la1, lo1) in zip(ring, ring[1:] + ring[:1]):
        if (la0 > lat) != (la1 > lat) and lon < lo0 + (lat - la0) * (lo1 - lo0) / (la1 - la0):
            hit = not hit
    return hit


def building_at(lat, lon):
    query = f"[out:json][timeout:40];(way[\"building\"](around:40,{lat},{lon});relation[\"building\"](around:40,{lat},{lon}););out geom;"
    for server in ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"):
        try:
            found = fetch_json(server, urllib.parse.urlencode({"data": query}).encode())
            break
        except Exception as error:  # the public servers are often busy; the other one is tried
            print(f"  {server}: {type(error).__name__}", flush=True)
            time.sleep(5)
    else:
        raise SystemExit("no answer from the Overpass servers")
    best, best_far = None, 1e9
    for element in found.get("elements", []):
        outers, holes = rings_of(element)
        if not outers:
            continue
        if any(inside(ring, lat, lon) for ring in outers) and not any(inside(ring, lat, lon) for ring in holes):
            return {"osm": f"{element['type']}/{element['id']}", "outers": outers, "holes": holes, "exact": True}
        far = min(math.hypot((la - lat) * 111320, (lo - lon) * 111320 * math.cos(math.radians(lat))) for ring in outers for la, lo in ring)
        if far < best_far:
            best, best_far = {"osm": f"{element['type']}/{element['id']}", "outers": outers, "holes": holes, "exact": False, "metersAway": round(best_far if best_far < 1e8 else far, 1)}, far
    if best is None:
        raise SystemExit(f"no building within 40 m of {lat}, {lon}")
    best["metersAway"] = round(best_far, 1)
    return best


class Frame:
    """The ground around the maps' origin as a flat sheet: metres east and north of it."""

    def __init__(self, config):
        la, lo = math.radians(config["origin"]["lat"]), math.radians(config["origin"]["lon"])
        self.east = np.array([-math.sin(lo), math.cos(lo), 0.0])
        self.north = np.array([-math.sin(la) * math.cos(lo), -math.sin(la) * math.sin(lo), math.cos(la)])
        n0 = A / math.sqrt(1 - E2 * math.sin(la) ** 2)
        self.origin = np.array([n0 * math.cos(la) * math.cos(lo), n0 * math.cos(la) * math.sin(lo), n0 * (1 - E2) * math.sin(la)])

    def of(self, ring):
        lat, lon = np.radians([p[0] for p in ring]), np.radians([p[1] for p in ring])
        n = A / np.sqrt(1 - E2 * np.sin(lat) ** 2)
        point = np.stack([n * np.cos(lat) * np.cos(lon), n * np.cos(lat) * np.sin(lon), n * (1 - E2) * np.sin(lat)], axis=1) - self.origin
        return np.stack([point @ self.east, point @ self.north], axis=1)


def in_rings(e, n, rings):
    """Even-odd test of points (arrays) against a set of rings in metres."""
    hit = np.zeros(e.shape, dtype=bool)
    for ring in rings:
        x0, y0 = ring[:, 0], ring[:, 1]
        x1, y1 = np.roll(x0, -1), np.roll(y0, -1)
        for k in range(len(ring)):
            if y0[k] == y1[k]:
                continue
            crosses = ((y0[k] > n) != (y1[k] > n)) & (e < x0[k] + (n - y0[k]) * (x1[k] - x0[k]) / (y1[k] - y0[k]))
            hit ^= crosses
    return hit


def near_rings(e, n, rings, reach):
    close = np.zeros(e.shape, dtype=bool)
    for ring in rings:
        nxt = np.roll(ring, -1, axis=0)
        for (ax, ay), (bx, by) in zip(ring, nxt):
            vx, vy = bx - ax, by - ay
            length2 = vx * vx + vy * vy
            if length2 < 1e-9:
                continue
            t = np.clip(((e - ax) * vx + (n - ay) * vy) / length2, 0.0, 1.0)
            close |= np.hypot(e - (ax + t * vx), n - (ay + t * vy)) <= reach
    return close


def heights_of(grid_dir, cmin, rmax, x0, y0, x1, y1):
    """The height picture of a rectangle of a map, put together from its shots (255 where there is none)."""
    out = np.full((y1 - y0, x1 - x0), 255, dtype=np.uint8)
    for sx in range(x0 // SHOT, (x1 - 1) // SHOT + 1):
        for sy in range(y0 // SHOT, (y1 - 1) // SHOT + 1):
            path = os.path.join(grid_dir, f"shot_{cmin + sx}_{rmax - sy}-height.png")
            if not os.path.exists(path):
                continue
            shot = np.asarray(Image.open(path).convert("L"))
            ax0, ay0 = max(x0, sx * SHOT), max(y0, sy * SHOT)
            ax1, ay1 = min(x1, (sx + 1) * SHOT), min(y1, (sy + 1) * SHOT)
            out[ay0 - y0 : ay1 - y0, ax0 - x0 : ax1 - x0] = shot[ay0 - sy * SHOT : ay1 - sy * SHOT, ax0 - sx * SHOT : ax1 - sx * SHOT]
    return out


def find_pixels(entry, config, frame, company):
    # a map of another city names its grid (viewer/maps.json); give such a map its own origin in `config` and `frame`
    grid = entry.get("grid") or GRID_OF_HEADING[int(entry["headingDegrees"])]
    grid_dir = os.path.join(ROOT, "renderer", "output", GRIDS[grid]["shots"])
    mpp = config["metersPerPixel"]
    cmin, rmax = int(round(entry["xMeters"] / 512)), int(round(entry["yMeters"] / 512)) - 1
    project = projector(entry, config)
    points = [p for ring in company["outers"] for p in ring]
    px0, py0, dx, dy = project(np.array([p[0] for p in points]), np.array([p[1] for p in points]))
    # where the building can be in the picture: its outline at the lowest and at the highest height
    xs = np.concatenate([px0 + dx * H_LOW, px0 + dx * H_HIGH])
    ys = np.concatenate([py0 + dy * H_LOW, py0 + dy * H_HIGH])
    x0, x1 = int(math.floor(xs.min())) - 12, int(math.ceil(xs.max())) + 12
    y0, y1 = int(math.floor(ys.min())) - 12, int(math.ceil(ys.max())) + 12
    high = heights_of(grid_dir, cmin, rmax, x0, y0, x1, y1).astype(np.float64)
    # the place on the ground of what each pixel shows
    yy, xx = np.mgrid[y0:y1, x0:x1]
    right = entry["xMeters"] + (xx + 0.5) * mpp
    up_picture = entry["yMeters"] - (yy + 0.5) * mpp
    lift = high.copy()
    for _ in range(3):
        forward = up_picture * math.sqrt(2) - lift
        lift = high + (right * right + forward * forward) / (2 * 6371000.0)  # the ground curves away from the flat sheet
    forward = up_picture * math.sqrt(2) - lift
    a = math.radians(entry["headingDegrees"])
    east = right * math.cos(a) + forward * math.sin(a)
    north = -right * math.sin(a) + forward * math.cos(a)
    outers = [frame.of(ring) for ring in company["outers"]]
    holes = [frame.of(ring) for ring in company["holes"]]
    mask = (in_rings(east, north, outers) & ~in_rings(east, north, holes)) | near_rings(east, north, outers, WALL_METERS)
    mask &= high < 255
    if not mask.any():
        return None
    # the ground at the building: the lowest height among its pixels, where the walls meet the street
    ground = float(np.percentile(high[mask], 2))
    rows, cols = np.flatnonzero(mask.any(axis=1)), np.flatnonzero(mask.any(axis=0))
    pad = 6
    r0, r1 = max(rows[0] - pad, 0), min(rows[-1] + pad + 1, mask.shape[0])
    c0, c1 = max(cols[0] - pad, 0), min(cols[-1] + pad + 1, mask.shape[1])
    part = mask[r0:r1, c0:c1]
    # close pinholes, then the picture: a light tint inside, a solid line around, a dark rim outside it
    body = Image.fromarray((part * 255).astype(np.uint8), "L").filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))
    wide = body.filter(ImageFilter.MaxFilter(7))
    rim = wide.filter(ImageFilter.MaxFilter(3))
    body_a, wide_a, rim_a = (np.asarray(image, dtype=np.float32) / 255 for image in (body, wide, rim))
    line = wide_a * (1 - np.asarray(body.filter(ImageFilter.MinFilter(3)), dtype=np.float32) / 255)   # a band of about 4 px astride the edge
    dark = rim_a * (1 - wide_a)
    picture = np.zeros(part.shape + (4,), dtype=np.float32)
    picture[..., :3] = TINT
    picture[..., 3] = np.maximum(body_a * 0.34, line) * 255
    picture[dark > 0.5] = (24, 20, 10, 150)
    centre = np.concatenate(outers).mean(axis=0)
    centre_lat = float(np.mean([p[0] for p in points]))
    centre_lon = float(np.mean([p[1] for p in points]))
    gx0, gy0, gdx, gdy = project(np.array([centre_lat]), np.array([centre_lon]))
    return {
        "picture": Image.fromarray(picture.astype(np.uint8), "RGBA"),
        "mask": body,  # the building's pixels alone, for a caller that colours them itself (make_opensverige_layer.py)
        "x": x0 + int(c0), "y": y0 + int(r0), "w": int(c1 - c0), "h": int(r1 - r0),
        "pixels": int(mask.sum()),
        "groundMeters": ground,
        "roofMeters": float(np.percentile(high[mask], 98)),
        "ground": [round(float(gx0[0] + gdx[0] * ground), 1), round(float(gy0[0] + gdy[0] * ground), 1)],
        "top": [x0 + int(c0) + int(np.flatnonzero(part.any(axis=0)).mean()), y0 + int(r0) + int(np.flatnonzero(part.any(axis=1))[0])],
    }


def main():
    config = json.load(open(os.path.join(ROOT, "viewer", "maps.json"), encoding="utf-8"))
    list_path = os.path.join(ROOT, "viewer", "companies.json")
    companies = json.load(open(list_path, encoding="utf-8"))
    for company in companies:
        if "lat" not in company:
            company["lat"], company["lon"] = geocode(company["address"])
            print(f"{company['name']}: {company['address']} -> {company['lat']:.5f}, {company['lon']:.5f}", flush=True)
            time.sleep(1.2)
        if "outers" not in company:
            company.update(building_at(company["lat"], company["lon"]))
            print(f"{company['name']}: building {company['osm']}, {'holds the address point' if company['exact'] else 'nearest, ' + str(company['metersAway']) + ' m from the point'}", flush=True)
            time.sleep(1.2)
    with open(list_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(companies, handle, ensure_ascii=False, indent=1)
    frame = Frame(config)
    out_dir = os.path.join(ROOT, "viewer", "life", "highlights")
    os.makedirs(out_dir, exist_ok=True)
    for entry in config["maps"]:
        listed = []
        for company in companies:
            found = find_pixels(entry, config, frame, company)
            if found is None:
                print(f"{entry['id']} {company['name']}: no pixel of the building in this map", flush=True)
                continue
            name = f"{entry['id']}-{slug(company['name'])}.png"
            found.pop("mask")
            found.pop("picture").save(os.path.join(out_dir, name), optimize=True)
            listed.append(dict(name=company["name"], address=company["address"], lat=company["lat"], lon=company["lon"], picture="life/highlights/" + name, **found))
            print(f"{entry['id']} {company['name']}: {found['pixels']} pixels, {found['w']} x {found['h']} px at {found['x']},{found['y']}, ground {found['groundMeters']:.0f} m, roof {found['roofMeters']:.0f} m", flush=True)
        with open(os.path.join(ROOT, "viewer", "life", f"{entry['id']}-highlights.json"), "w", encoding="utf-8") as handle:
            json.dump(listed, handle, ensure_ascii=False)


if __name__ == "__main__":
    main()
