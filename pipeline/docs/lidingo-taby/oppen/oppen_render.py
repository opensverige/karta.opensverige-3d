"""A colour render of a piece of the Stockholm north-up canvas from open data only, as a stand-in for
the render of Google's 3D tiles: OpenStreetMap (buildings, roads, land use, water, coastline, trees,
ODbL) and the Copernicus GLO-30 elevation model (terrain).

usage: python oppen_render.py <x0> <y0> <width> <height> <out.png>
       (canvas pixels of renderer/boundary/stockholm-shots-north.json, 0.25 m per pixel)

The camera is the grid's: heading 0, 45 degrees down, X = east, Y = (north + height) / sqrt(2).
Drawn far to near: water, land, land use, roads, then trees and buildings sorted by where their
foot is on the screen, each building as its walls and its roof. Light from the east, as in the shots.
A first try (18 Nov 2026): no orthophoto, so roof colours, gardens and trees are guessed.
"""
from __future__ import annotations

import json
import math
import os
import random
import sys
import time

import numpy as np
import requests
import tifffile
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import make_shot_list as msl  # noqa: E402
import mapgrid  # noqa: E402

MPP = 0.25
SS = 2  # drawn at twice the size, then halved (smooth edges)
GEOID = 23.8  # EGM2008 above the ellipsoid in Stockholm, metres
SEA = 24.0  # the sea's height above the ellipsoid in the shots
DEM_FILE = os.path.join(HERE, "data", "glo30-N59-E018.tif")

COL = {
    "sea": (38, 74, 92), "lake": (44, 80, 96), "land": (122, 140, 92), "grass": (112, 150, 74),
    "park": (104, 146, 70), "forest": (52, 84, 44), "residential": (138, 150, 108), "industrial": (170, 166, 156),
    "parking": (150, 150, 146), "farmland": (168, 164, 110), "sand": (196, 184, 150), "rock": (138, 136, 128),
    "road": (128, 128, 126), "major": (112, 112, 112), "path": (176, 168, 146), "rail": (110, 100, 92), "pier": (150, 138, 116),
}
ROOFS_HOUSE = [(150, 70, 52), (120, 60, 50), (70, 70, 74), (96, 96, 100), (160, 90, 60), (60, 64, 70), (130, 130, 128)]
ROOFS_FLAT = [(118, 118, 116), (96, 98, 100), (140, 138, 132), (84, 84, 86)]
WALLS = [(222, 214, 196), (236, 230, 214), (200, 176, 140), (214, 196, 160), (176, 96, 70), (230, 220, 180), (196, 200, 204)]


def overpass(south, west, north, east, cache):
    if os.path.exists(cache):
        return json.load(open(cache, encoding="utf-8"))
    box = f"{south:.6f},{west:.6f},{north:.6f},{east:.6f}"
    query = f"""[out:json][timeout:180];
(
  way["building"]({box}); relation["building"]({box});
  way["highway"]({box}); way["railway"~"rail|light_rail|tram|subway"]({box});
  way["landuse"]({box}); relation["landuse"]({box});
  way["natural"]({box}); relation["natural"]({box});
  way["leisure"]({box}); relation["leisure"]({box});
  way["amenity"="parking"]({box});
  way["man_made"~"pier|breakwater"]({box});
  way["place"~"island|islet"]({box}); relation["place"~"island|islet"]({box});
  node["natural"="tree"]({box});
);
out geom;"""
    for url in ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"):
        try:
            r = requests.post(url, data={"data": query}, headers={"User-Agent": "pixel-map-open-render/1"}, timeout=240)
            if r.status_code == 200:
                data = r.json()
                json.dump(data, open(cache, "w", encoding="utf-8"))
                return data
            print("overpass", url, r.status_code, flush=True)
        except requests.RequestException as error:
            print("overpass", url, type(error).__name__, flush=True)
        time.sleep(5)
    raise SystemExit("Overpass did not answer")


class Dem:
    def __init__(self):
        self.a = tifffile.imread(DEM_FILE).astype(np.float32)
        self.rows, self.cols = self.a.shape

    def height(self, lat, lon):
        """Ellipsoid height (bilinear); lat 59-60, lon 18-19."""
        r = (60.0 - np.asarray(lat)) * self.rows - 0.5
        c = (np.asarray(lon) - 18.0) * self.cols - 0.5
        r0 = np.clip(np.floor(r).astype(int), 0, self.rows - 2)
        c0 = np.clip(np.floor(c).astype(int), 0, self.cols - 2)
        fr, fc = np.clip(r - r0, 0, 1), np.clip(c - c0, 0, 1)
        a = self.a
        h = (a[r0, c0] * (1 - fr) * (1 - fc) + a[r0 + 1, c0] * fr * (1 - fc) + a[r0, c0 + 1] * (1 - fr) * fc + a[r0 + 1, c0 + 1] * fr * fc)
        return np.maximum(h, 0.0) + GEOID


class Camera:
    """Canvas pixels of the Stockholm north canvas for (lat, lon, height above the ellipsoid)."""

    def __init__(self, x0, y0):
        layout = mapgrid.Layout(os.path.join(ROOT, "renderer", "boundary", "stockholm-shots-north.json"))
        self.cmin, self.rmax = layout.cmin, layout.rmax
        self.x0, self.y0 = x0, y0
        la, lo = math.radians(msl.ORIGIN[0]), math.radians(msl.ORIGIN[1])
        self.east = np.array([-math.sin(lo), math.cos(lo), 0.0])
        self.north = np.array([-math.sin(la) * math.cos(lo), -math.sin(la) * math.sin(lo), math.cos(la)])
        self.up = np.array([math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)])
        self.origin = msl.ecef(msl.ORIGIN[0], msl.ORIGIN[1], 0.0)

    def ecef(self, lat, lon, h):
        lat, lon, h = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float)), np.asarray(h, float)
        n = msl.A / np.sqrt(1 - msl.E2 * np.sin(lat) ** 2)
        return np.stack([(n + h) * np.cos(lat) * np.cos(lon), (n + h) * np.cos(lat) * np.sin(lon), (n * (1 - msl.E2) + h) * np.sin(lat)], -1)

    def pixels(self, lat, lon, h):
        d = self.ecef(lat, lon, h) - self.origin
        X = d @ self.east
        Y = (d @ self.north + d @ self.up) / math.sqrt(2)
        px = ((X - self.cmin * 512) / MPP - self.x0) * SS
        py = (((self.rmax + 1) * 512 - Y) / MPP - self.y0) * SS
        return px, py, d @ self.north

    def lonlat_box(self, width, height, margin_m=250):
        """A lon/lat box around the piece, wide enough for hills and tall buildings."""
        X0 = self.cmin * 512 + self.x0 * MPP
        X1 = X0 + width * MPP
        Y1 = (self.rmax + 1) * 512 - self.y0 * MPP
        Y0 = Y1 - height * MPP
        n0, n1 = Y0 * math.sqrt(2) - 120, Y1 * math.sqrt(2) - 20
        m_lat = 111320.0
        m_lon = 111320.0 * math.cos(math.radians(msl.ORIGIN[0]))
        return (msl.ORIGIN[0] + (n0 - margin_m) / m_lat, msl.ORIGIN[1] + (X0 - margin_m) / m_lon,
                msl.ORIGIN[0] + (n1 + margin_m) / m_lat, msl.ORIGIN[1] + (X1 + margin_m) / m_lon)


def join(parts):
    """Join open ways end to end into rings (a multipolygon's members)."""
    parts = [list(p) for p in parts if len(p) > 1]
    rings = []
    while parts:
        ring = parts.pop(0)
        grown = True
        while ring[0] != ring[-1] and grown:
            grown = False
            for i, part in enumerate(parts):
                if part[0] == ring[-1]:
                    ring = ring + part[1:]
                elif part[-1] == ring[-1]:
                    ring = ring + part[::-1][1:]
                elif part[-1] == ring[0]:
                    ring = part[:-1] + ring
                elif part[0] == ring[0]:
                    ring = part[::-1][:-1] + ring
                else:
                    continue
                parts.pop(i)
                grown = True
                break
        rings.append(ring)
    return rings


def rings_of(element):
    """Outer rings and holes as lists of (lat, lon), for ways and multipolygon relations."""
    if element["type"] == "way" and "geometry" in element:
        return [[(p["lat"], p["lon"]) for p in element["geometry"]]], []
    outers, inners = [], []
    for member in element.get("members", []):
        if member.get("type") == "way" and member.get("geometry"):
            ring = [(p["lat"], p["lon"]) for p in member["geometry"]]
            (inners if member.get("role") == "inner" else outers).append(ring)
    return join(outers), join(inners)


def ground_class(tags):
    landuse, natural, leisure = tags.get("landuse"), tags.get("natural"), tags.get("leisure")
    if natural in ("water",) or landuse in ("reservoir", "basin"):
        return "lake"
    if natural in ("wood", "scrub", "heath") or landuse in ("forest",):
        return "forest"
    if natural in ("beach", "sand"):
        return "sand"
    if natural in ("bare_rock", "rock", "scree"):
        return "rock"
    if natural in ("grassland", "wetland") or landuse in ("grass", "meadow", "recreation_ground", "village_green", "cemetery", "allotments"):
        return "grass"
    if leisure in ("park", "garden", "golf_course", "pitch", "playground", "sports_centre", "nature_reserve"):
        return "park"
    if landuse in ("residential",):
        return "residential"
    if landuse in ("industrial", "commercial", "retail", "railway", "construction", "port", "brownfield"):
        return "industrial"
    if landuse in ("farmland", "farmyard", "orchard"):
        return "farmland"
    if tags.get("amenity") == "parking":
        return "parking"
    return None


ORDER = ["residential", "industrial", "farmland", "grass", "park", "sand", "rock", "parking", "forest", "lake"]
ROAD_WIDTH = {"motorway": 16, "trunk": 14, "primary": 11, "secondary": 9, "tertiary": 8, "motorway_link": 7, "trunk_link": 7,
              "primary_link": 7, "secondary_link": 6, "residential": 6, "unclassified": 6, "living_street": 5, "service": 4,
              "pedestrian": 5, "track": 3, "footway": 2.2, "cycleway": 2.5, "path": 1.8, "steps": 2}
TREE_DENSITY = {"forest": 255, "park": 80, "residential": 60, "grass": 30, "industrial": 10, "rock": 15, "lake": 0, "parking": 0, "sand": 0, "farmland": 0}


def building_height(tags, area):
    for key in ("height", "building:height"):
        try:
            return max(3.0, float(str(tags[key]).replace(",", ".").split()[0]))
        except (KeyError, ValueError, IndexError):
            pass
    try:
        return max(3.0, float(tags["building:levels"]) * 3.0 + 1.5)
    except (KeyError, ValueError):
        pass
    kind = tags.get("building", "yes")
    if kind in ("house", "detached", "semidetached_house", "terrace", "villa"):
        return 7.5
    if kind in ("garage", "garages", "shed", "carport", "hut", "boathouse"):
        return 3.0
    if kind in ("apartments", "residential"):
        return 16.0 if area > 400 else 9.0
    if kind in ("industrial", "warehouse", "commercial", "retail", "school"):
        return 9.0
    return 7.0 if area < 250 else 12.0



VILLA_WALLS = [(238, 234, 226), (232, 206, 128), (150, 52, 42), (196, 196, 190), (172, 186, 196), (118, 84, 62), (222, 222, 210), (200, 120, 90)]
VILLA_ROOFS = [(70, 70, 74), (50, 52, 56), (150, 64, 50), (128, 56, 46), (96, 100, 96), (88, 72, 64), (170, 86, 62)]
SUN = np.array([0.75, -0.15, 0.65]) / np.linalg.norm([0.75, -0.15, 0.65])  # from the east, a little south, high


def to_metres(lat, lon, lat0, lon0):
    return (lon - lon0) * 111320.0 * math.cos(math.radians(lat0)), (lat - lat0) * 111320.0


def from_metres(x, y, lat0, lon0):
    return lat0 + y / 111320.0, lon0 + x / (111320.0 * math.cos(math.radians(lat0)))


def draw_building(draw, cam, rng, ring, base, tall, tags, area):
    """Walls with windows, and for small houses a pitched roof (gable or hip) over the footprint's
    oriented rectangle; flat roofs for blocks, sheds and anything not near a rectangle."""
    lat = np.array([p[0] for p in ring]); lon = np.array([p[1] for p in ring])
    lat0, lon0 = float(lat.mean()), float(lon.mean())
    kind = tags.get("building", "yes")
    big = tall > 10 or area > 320 or kind in ("industrial", "warehouse", "commercial", "retail", "apartments", "school", "office")
    small_shed = kind in ("garage", "garages", "shed", "carport", "hut", "boathouse") or area < 25
    wall = rng.choice(WALLS if big else VILLA_WALLS)
    roof = rng.choice(ROOFS_FLAT if big or small_shed else VILLA_ROOFS)
    # the footprint's oriented rectangle, to see whether a pitched roof fits
    hx, hy = to_metres(lat, lon, lat0, lon0)
    pts = np.stack([hx, hy], 1)[:-1] if len(hx) > 3 else np.stack([hx, hy], 1)
    centre = pts.mean(0)
    _, _, vt = np.linalg.svd(pts - centre)
    axis, perp = vt[0], vt[1]
    a, b = (pts - centre) @ axis, (pts - centre) @ perp
    length, width = float(a.max() - a.min()), float(b.max() - b.min())
    pitched = not big and not small_shed and width > 3 and area / max(1.0, length * width) > 0.72
    eave = base + (tall * 0.62 if pitched else tall)
    bx, by, _ = cam.pixels(lat, lon, np.full(len(ring), base))
    tx, ty, _ = cam.pixels(lat, lon, np.full(len(ring), eave))
    turn = 1.0 if float(np.sum(bx[:-1] * by[1:] - bx[1:] * by[:-1])) > 0 else -1.0
    light = np.array([1.0, -0.2])
    for k in sorted(range(len(ring) - 1), key=lambda k: by[k] + by[k + 1]):
        ex, ey = bx[k + 1] - bx[k], by[k + 1] - by[k]
        normal = turn * np.array([ey, -ex]) / (math.hypot(ex, ey) or 1)
        shade = 0.66 + 0.3 * max(0.0, float(normal @ light))
        draw.polygon([(bx[k], by[k]), (bx[k + 1], by[k + 1]), (tx[k + 1], ty[k + 1]), (tx[k], ty[k])], fill=tuple(int(c * shade) for c in wall))
        edge_m = math.hypot(hx[k + 1] - hx[k], hy[k + 1] - hy[k])
        if normal[1] > 0.15 and edge_m > 2.5 and eave - base > 2.5 and not small_shed:
            pane = tuple(int(c * shade * 0.36) for c in (150, 170, 190))
            frame = tuple(min(255, int(c * 1.08)) for c in wall)
            floors, cols = max(1, int((eave - base) / 2.9)), max(1, int(edge_m / 2.8))
            for f in range(floors):
                for c in range(cols):
                    u0, u1 = (c + 0.28) / cols, (c + 0.72) / cols
                    v0, v1 = (f + 0.3) / floors, (f + 0.76) / floors
                    quad = [(bx[k] + ex * u + (tx[k] - bx[k]) * v, by[k] + ey * u + (ty[k] - by[k]) * v) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
                    draw.polygon(quad, fill=pane, outline=frame)
    if not pitched:
        draw.polygon(list(zip(tx.tolist(), ty.tolist())), fill=roof)
        return
    # pitched roof over the oriented rectangle: corners A B (one long side) C D (the other)
    rise = min(0.42 * width, 5.0)
    hip = rng.random() < 0.35
    inset = min(0.45 * width, 0.45 * length) if hip else 0.0
    l0, l1, w0, w1 = float(a.min()), float(a.max()), float(b.min()), float(b.max())
    over = 0.4  # eaves stand out a little

    def corner(l, w, h):
        x, y = centre + axis * l + perp * w
        la, lo = from_metres(x, y, lat0, lon0)
        X, Y, _ = cam.pixels(la, lo, h)
        return float(X), float(Y), np.array([x, y, h])

    A = corner(l0 - over, w0 - over, eave); B = corner(l1 + over, w0 - over, eave)
    C = corner(l1 + over, w1 + over, eave); D = corner(l0 - over, w1 + over, eave)
    mid = (w0 + w1) / 2
    R1 = corner(l0 + inset, mid, eave + rise); R2 = corner(l1 - inset, mid, eave + rise)

    def face(points):
        p3 = [q[2] for q in points]
        n = np.cross(p3[1] - p3[0], p3[2] - p3[0])
        n = n / (np.linalg.norm(n) or 1)
        if n[2] < 0:
            n = -n
        shade = 0.5 + 0.5 * max(0.0, float(n @ SUN))
        return (sum(q[1] for q in points) / len(points), [(q[0], q[1]) for q in points], tuple(min(255, int(c * shade * 1.05)) for c in roof))

    faces = [face([A, B, R2, R1]), face([D, C, R2, R1])]
    if hip:
        faces += [face([A, D, R1]), face([B, C, R2])]
    else:
        # gable ends are wall up to the ridge
        for e1, e2, r in ((A, D, R1), (B, C, R2)):
            draw.polygon([(e1[0], e1[1]), (e2[0], e2[1]), (r[0], r[1])], fill=tuple(int(c * 0.86) for c in wall))
    for _, poly_pts, colour in sorted(faces, key=lambda f: f[0]):
        draw.polygon(poly_pts, fill=colour)
    draw.line([(R1[0], R1[1]), (R2[0], R2[1])], fill=tuple(max(0, int(c * 0.7)) for c in roof), width=2)


def main():
    x0, y0, width, height = (int(v) for v in sys.argv[1:5])
    out = sys.argv[5]
    cam = Camera(x0, y0)
    dem = Dem()
    south, west, north, east = cam.lonlat_box(width, height)
    cache = os.path.join(HERE, "data", f"osm_{x0}_{y0}_{width}_{height}.json")
    elements = overpass(south, west, north, east, cache)["elements"]
    rng = random.Random(x0 * 7 + y0)
    W, H = width * SS, height * SS
    image = Image.new("RGB", (W, H), COL["sea"])
    draw = ImageDraw.Draw(image)

    def poly(ring, h=None):
        lat = np.array([p[0] for p in ring]); lon = np.array([p[1] for p in ring])
        hh = dem.height(lat, lon) if h is None else h
        px, py, _ = cam.pixels(lat, lon, hh)
        return list(zip(px.tolist(), py.tolist()))

    # Land. Areas mapped as islands are land. Elsewhere the coastline (land on its left) decides: its sea
    # side is flood filled at a quarter of the size, where the coastline is drawn two pixels wide.
    Q = 4
    small = Image.new("L", (W // Q, H // Q), 255)
    sdraw = ImageDraw.Draw(small)
    coast = [e for e in elements if e.get("tags", {}).get("natural") == "coastline" and e["type"] == "way"]
    lines = [poly([(p["lat"], p["lon"]) for p in e["geometry"]], h=SEA) for e in coast]
    for pts in lines:
        sdraw.line([(x / Q, y / Q) for x, y in pts], fill=128, width=2)
    for pts in lines:
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            dx, dy = bx - ax, by - ay
            length = math.hypot(dx, dy) or 1
            # the right-hand side of the direction of travel on the screen (y grows downwards) is the sea
            sx = ((ax + bx) / 2 - dy / length * 4 * Q) / Q
            sy = ((ay + by) / 2 + dx / length * 4 * Q) / Q
            if 0 <= sx < small.width and 0 <= sy < small.height and small.getpixel((int(sx), int(sy))) == 255:
                ImageDraw.floodfill(small, (int(sx), int(sy)), 0)
    land = small.point(lambda v: 255 if v > 0 else 0).resize((W, H), Image.Resampling.NEAREST)
    ldraw = ImageDraw.Draw(land)
    for e in elements:
        if e.get("tags", {}).get("place") in ("island", "islet"):
            outers, _ = rings_of(e)
            for ring in outers:
                if len(ring) > 2 and ring[0] == ring[-1]:
                    ldraw.polygon(poly(ring, h=SEA + 2), fill=255)
    image.paste(Image.new("RGB", (W, H), COL["land"]), mask=land)

    # land use, in an order so that small and specific areas lie on top
    areas = []
    for e in elements:
        tags = e.get("tags", {})
        if "building" in tags:
            continue
        kind = ground_class(tags)
        if kind:
            areas.append((ORDER.index(kind), kind, e))
    areas.sort(key=lambda t: t[0])
    for _, kind, e in areas:
        outers, inners = rings_of(e)
        for ring in outers:
            if len(ring) > 2:
                draw.polygon(poly(ring), fill=COL[kind])
        for ring in inners:
            if len(ring) > 2:
                draw.polygon(poly(ring), fill=COL["land"])

    # roads and rails
    for e in elements:
        tags = e.get("tags", {})
        if e["type"] != "way" or "geometry" not in e:
            continue
        hw = tags.get("highway")
        if hw in ROAD_WIDTH and tags.get("tunnel") != "yes" and tags.get("area") != "yes":
            pts = poly([(p["lat"], p["lon"]) for p in e["geometry"]])
            colour = COL["major"] if hw in ("motorway", "trunk", "primary", "secondary") else COL["path"] if hw in ("footway", "path", "cycleway", "steps", "track") else COL["road"]
            draw.line(pts, fill=colour, width=max(1, int(ROAD_WIDTH[hw] / MPP * SS)), joint="curve")
        elif tags.get("railway") and tags.get("tunnel") != "yes":
            draw.line(poly([(p["lat"], p["lon"]) for p in e["geometry"]]), fill=COL["rail"], width=int(4 / MPP * SS))
        elif tags.get("man_made") in ("pier", "breakwater"):
            pts = poly([(p["lat"], p["lon"]) for p in e["geometry"]], h=SEA + 1)
            if pts[0] == pts[-1] and len(pts) > 3:
                draw.polygon(pts, fill=COL["pier"])
            else:
                draw.line(pts, fill=COL["pier"], width=int(3 / MPP * SS))

    # buildings
    houses = []
    for e in elements:
        tags = e.get("tags", {})
        if "building" in tags and tags.get("building") != "roof" and tags.get("location") != "underground":
            outers, _ = rings_of(e)
            for ring in outers:
                if len(ring) > 3:
                    lat = np.array([p[0] for p in ring]); lon = np.array([p[1] for p in ring])
                    base = float(dem.height(lat, lon).min())
                    xs = (lon - lon.mean()) * 111320 * math.cos(math.radians(lat.mean())); ys = (lat - lat.mean()) * 111320
                    area = abs(float(np.dot(xs, np.roll(ys, 1)) - np.dot(ys, np.roll(xs, 1)))) / 2
                    houses.append((ring, base, building_height(tags, area), tags, area))

    # trees: in forest and, thinner, in gardens and parks (no orthophoto says where they are), placed
    # on the screen where the ground is drawn, never on a building or a road
    S8 = 8
    dens = Image.new("L", (W // S8, H // S8), 0)
    ddraw = ImageDraw.Draw(dens)
    for _, kind, e in areas:
        outers, inners = rings_of(e)
        for ring in outers:
            if len(ring) > 2:
                ddraw.polygon([(x / S8, y / S8) for x, y in poly(ring)], fill=TREE_DENSITY[kind])
        for ring in inners:
            if len(ring) > 2:
                ddraw.polygon([(x / S8, y / S8) for x, y in poly(ring)], fill=0)
    block = Image.new("L", (W // S8, H // S8), 0)
    bdraw = ImageDraw.Draw(block)
    for ring, base, *_ in houses:
        bdraw.polygon([(x / S8, y / S8) for x, y in poly(ring, h=base)], fill=255)
    for e in elements:
        tags = e.get("tags", {})
        if e["type"] == "way" and tags.get("highway") in ROAD_WIDTH and "geometry" in e:
            bdraw.line([(x / S8, y / S8) for x, y in poly([(p["lat"], p["lon"]) for p in e["geometry"]])], fill=255,
                       width=max(1, int(ROAD_WIDTH[tags["highway"]] / MPP * SS / S8)))
    fa = np.array(dens)
    ba = np.array(block.filter(ImageFilter.MaxFilter(3)))
    la = np.array(land.resize((W // S8, H // S8), Image.Resampling.NEAREST))
    trees = []
    step = 3.2 / MPP * SS / S8  # a candidate about every 3.2 m
    y = 0.0
    while y < fa.shape[0]:
        x = rng.uniform(0, step)
        while x < fa.shape[1]:
            cx, cy = int(x), int(y)
            if cx < fa.shape[1] and cy < fa.shape[0] and fa[cy, cx] and not ba[cy, cx] and la[cy, cx] and rng.random() < fa[cy, cx] / 255.0 * 0.6:
                trees.append((x * S8 + rng.uniform(-6, 6), y * S8 + rng.uniform(-6, 6), rng.uniform(8, 17)))
            x += step * rng.uniform(0.7, 1.3)
        y += step * 0.72
    for e in elements:
        if e["type"] == "node" and e.get("tags", {}).get("natural") == "tree":
            bx, by, _ = cam.pixels(e["lat"], e["lon"], float(dem.height(e["lat"], e["lon"])))
            trees.append((float(bx), float(by), 11.0))

    things = [("tree", t[1], t) for t in trees]
    for item in houses:
        ring, base = item[0], item[1]
        lat = np.array([p[0] for p in ring]); lon = np.array([p[1] for p in ring])
        _, by, _ = cam.pixels(lat, lon, np.full(len(ring), base))
        things.append(("house", float(by.max()), item))
    things.sort(key=lambda t: t[1])  # far (top of the screen) first

    light = np.array([1.0, -0.2])  # from the east, a little from the south
    for kind, _, item in things:
        if kind == "tree":
            # a crown as seen from above at 45 degrees: a clump of small leafy blobs, dark on the
            # west side and lit on the east, with its shadow thrown west; no trunk shows from up here
            bx, by, tall = item
            tx, ty = bx, by - tall * 0.75 / math.sqrt(2) / MPP * SS
            r = rng.uniform(2.4, 4.4) / MPP * SS
            g = rng.randint(-16, 16)
            draw.ellipse([bx - r * 2.2, by - r * 0.55, bx + r * 0.2, by + r * 0.45], fill=(46, 60, 38))
            for _ in range(7):
                ox, oy = rng.gauss(0, r * 0.45), rng.gauss(0, r * 0.4)
                rr = r * rng.uniform(0.45, 0.7)
                light_side = (ox > 0) * 26 + (oy < 0) * 12
                c = (40 + g + light_side // 2, 84 + g + light_side, 36 + g // 2 + light_side // 3)
                draw.ellipse([tx + ox - rr, ty + oy - rr, tx + ox + rr, ty + oy + rr], fill=c)
            continue
        ring, base, tall, tags, area = item
        draw_building(draw, cam, rng, ring, base, tall, tags, area)

    image = image.resize((width, height), Image.Resampling.LANCZOS)
    # a little grain, so lawns and roofs are not one flat colour (photographs never are)
    grain = np.random.default_rng(x0 + y0).normal(0, 5.0, (height, width, 1))
    image = Image.fromarray(np.clip(np.asarray(image, np.float32) + grain, 0, 255).astype(np.uint8))
    image.save(out)
    print(out, image.size, f"{len(houses)} buildings, {len(trees)} trees", flush=True)


if __name__ == "__main__":
    main()
