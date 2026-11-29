"""List the grid shots that cover the mapped municipalities for one viewing direction.

usage: python scripts/make_shot_list.py <grid id> [out json]

grid id   stockholm-grid-1 (heading 45), stockholm-grid-north (heading 0), goteborg-grid-north or
          malmo-grid-north (heading 0, each with its own origin), as renderer/grid-config.ts
Reads     every renderer/boundary/*-kommun-raw.json (borders from OpenStreetMap, GeoJSON):
          Stockholm, and Solna and Sundbyberg, which Stockholm surrounds. A grid of another city
          (CITIES below) reads renderer/boundary/<its folder>/*-kommun-raw.json instead.
Writes    the shot list as {"grid", "source", "shots": [[col, row], ...]} when an out path is given

A shot is listed when any ground within 300 m of a municipality lies in it. Ground is taken at
45 m above the ellipsoid, a usual street level; the margin covers the rest.
"""
from __future__ import annotations

import glob
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIGIN = (59.335, 18.055)
HEADINGS = {"stockholm-grid-1": 45.0, "stockholm-grid-north": 0.0, "goteborg-grid-north": 0.0, "malmo-grid-north": 0.0}
# A grid of another city (added 13 Nov): its origin as in renderer/grid-config.ts, the folder of its
# borders under renderer/boundary, and "west", degrees east: ground west of it is left out.
# Gothenburg's border holds 580 km2 of sea; west of 11.70 E there is open sea and Vinga.
# Malmö's border (334 km2) reaches the middle of Öresund; west of 12.88 E there is open sea and the bridge.
CITIES = {
    "goteborg-grid-north": {"origin": (57.707, 11.967), "borders": "goteborg", "west": 11.70},
    # "clip": a GeoJSON outline in the border folder; only the part of the municipality inside it is mapped.
    # Malmö is cut to the city inside Yttre ringvägen and a strip of sea along the coast (13 Nov, Gustaf:
    # the city, not all the sea around it; docs/malmo/make_city_clip.py).
    "malmo-grid-north": {"origin": (55.605, 13.000), "borders": "malmo", "west": 12.88, "clip": "malmo-stad-klipp.json"},
}
SHOT_METERS = 512.0
MARGIN_METERS = 300.0
GROUND_HEIGHT = 45.0
CELL = 8.0  # metres per raster cell
A = 6378137.0
F = 1 / 298.257223563
E2 = F * (2 - F)


def ecef(lat, lon, height):
    la, lo = math.radians(lat), math.radians(lon)
    n = A / math.sqrt(1 - E2 * math.sin(la) ** 2)
    return np.array([(n + height) * math.cos(la) * math.cos(lo), (n + height) * math.cos(la) * math.sin(lo), (n * (1 - E2) + height) * math.sin(la)])


def projector(heading_degrees, origin_at=ORIGIN):
    la, lo = math.radians(origin_at[0]), math.radians(origin_at[1])
    east = np.array([-math.sin(lo), math.cos(lo), 0.0])
    north = np.array([-math.sin(la) * math.cos(lo), -math.sin(la) * math.sin(lo), math.cos(la)])
    up = np.array([math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)])
    a = math.radians(heading_degrees)
    right = east * math.cos(a) - north * math.sin(a)
    forward = east * math.sin(a) + north * math.cos(a)
    origin = ecef(origin_at[0], origin_at[1], 0.0)

    def to_plane(lat, lon):
        d = ecef(lat, lon, GROUND_HEIGHT) - origin
        return float(d @ right), float((d @ forward + d @ up) / math.sqrt(2))

    return to_plane


def rings(geojson):
    """Yield (outer ring, [holes]) for every polygon in the file, as lists of (lon, lat)."""
    for feature in geojson["features"]:
        geometry = feature["geometry"]
        polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"] if geometry["type"] == "MultiPolygon" else []
        for polygon in polygons:
            yield polygon[0], polygon[1:]


def grow(mask, cells):
    """Grow a boolean array by a square of 2 * cells + 1, a row pass and a column pass."""
    out = mask.copy()
    for axis in (0, 1):
        acc = out.copy()
        for shift in range(1, cells + 1):
            acc |= np.roll(out, shift, axis=axis) | np.roll(out, -shift, axis=axis)
        out = acc
    return out


def boundary_files(folder=""):
    return sorted(glob.glob(os.path.join(ROOT, "renderer", "boundary", folder, "*-kommun-raw.json")))


def shot_list(grid_id, files=None):
    """Shots for the municipalities in the given border files (default: all of them)."""
    city = CITIES.get(grid_id, {})
    origin_at = city.get("origin", ORIGIN)
    to_plane = projector(HEADINGS[grid_id], origin_at)
    polygons = []
    for path in files or boundary_files(city.get("borders", "")):
        geojson = json.load(open(path, encoding="utf-8"))
        for outer, holes in rings(geojson):
            polygons.append(([to_plane(lat, lon) for lon, lat in outer], [[to_plane(lat, lon) for lon, lat in hole] for hole in holes]))
    xs = [x for outer, _ in polygons for x, _ in outer]
    ys = [y for outer, _ in polygons for _, y in outer]
    pad = MARGIN_METERS + 4 * CELL + SHOT_METERS
    # the raster starts on a shot border, so raster cells nest in shots
    x0 = math.floor((min(xs) - pad) / SHOT_METERS) * SHOT_METERS
    y0 = math.floor((min(ys) - pad) / SHOT_METERS) * SHOT_METERS
    x1 = math.ceil((max(xs) + pad) / SHOT_METERS) * SHOT_METERS
    y1 = math.ceil((max(ys) + pad) / SHOT_METERS) * SHOT_METERS
    width, height = int((x1 - x0) / CELL), int((y1 - y0) / CELL)
    image = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(image)

    def cells(points):
        return [((x - x0) / CELL, (y - y0) / CELL) for x, y in points]

    for outer, holes in polygons:
        draw.polygon(cells(outer), fill=255)
        for hole in holes:
            draw.polygon(cells(hole), fill=0)
    covered = np.array(image) > 0
    if "clip" in city:
        outline = Image.new("L", (width, height), 0)
        pen = ImageDraw.Draw(outline)
        clip_file = os.path.join(ROOT, "renderer", "boundary", city["borders"], city["clip"])
        for outer, _ in rings(json.load(open(clip_file, encoding="utf-8"))):
            pen.polygon(cells([to_plane(lat, lon) for lon, lat in outer]), fill=255)
        covered &= np.array(outline) > 0
    if "west" in city:
        # heading 0: X is metres east, so a meridian is a column of the raster (it leans 160 m over Gothenburg)
        limit = to_plane(origin_at[0], city["west"])[0]
        covered[:, : max(0, int((limit - x0) / CELL))] = False
    inside = grow(covered, int(round(MARGIN_METERS / CELL)))
    per_shot = int(SHOT_METERS / CELL)
    blocks = inside.reshape(height // per_shot, per_shot, width // per_shot, per_shot).any(axis=(1, 3))
    col0, row0 = int(x0 / SHOT_METERS), int(y0 / SHOT_METERS)
    return sorted((col0 + int(c), row0 + int(r)) for r, c in zip(*np.nonzero(blocks)))


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in HEADINGS:
        raise SystemExit("usage: make_shot_list.py <" + " | ".join(HEADINGS) + "> [out json]")
    grid_id = sys.argv[1]
    shots = shot_list(grid_id)
    cols = [c for c, _ in shots]
    rows = [r for _, r in shots]
    print(
        f"{grid_id}: {len(shots)} shots, columns {min(cols)} to {max(cols)}, rows {min(rows)} to {max(rows)}, "
        f"bounding box {(max(cols) - min(cols) + 1) * 2048} x {(max(rows) - min(rows) + 1) * 2048} px"
    )
    if len(sys.argv) > 2:
        city = CITIES.get(grid_id, {})
        names = ", ".join(os.path.basename(path).replace("-kommun-raw.json", "") for path in boundary_files(city.get("borders", "")))
        west = f", nothing west of {city['west']} E" if "west" in city else ""
        out = {"grid": grid_id, "source": f"OpenStreetMap municipality borders ({names}), 300 m margin{west}", "shots": [list(shot) for shot in shots]}
        with open(sys.argv[2], "w", encoding="utf-8", newline="\n") as handle:
            json.dump(out, handle)
        print("wrote", sys.argv[2])
    return shots


if __name__ == "__main__":
    main()
