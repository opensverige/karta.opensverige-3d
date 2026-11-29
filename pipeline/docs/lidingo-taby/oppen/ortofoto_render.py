"""A colour render of a piece of a north-up canvas from open data with an orthophoto: the photo
draped over the Copernicus GLO-30 terrain, and the OpenStreetMap buildings stood up on it, their
roofs coloured from the photo and their walls shaded by a light from the east.

usage: python ortofoto_render.py <city> <x0> <y0> <width> <height> <out.png>
       city: goteborg (the open orthophoto of Göteborgs Stad, CC0, 0.25 m) or stockholm (needs an
       orthophoto source, not set yet). x0, y0, width, height: canvas pixels of that city's map.

Tried first on Gothenburg (19 Nov 2026), where the map is already drawn from Google, so the result
can be laid beside it. For Lidingö and Täby the photo would be Lantmäteriet's (Geotorget account).
"""
from __future__ import annotations

import io
import json
import math
import os
import random
import sys

import numpy as np
import requests
import tifffile
from PIL import Image, ImageDraw
from pyproj import Transformer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, HERE)
import make_shot_list as msl  # noqa: E402
import mapgrid  # noqa: E402
import oppen_render as osm  # noqa: E402

MPP = 0.25
CITIES = {
    "goteborg": {"origin": (57.707, 11.967), "shots": "renderer/boundary/goteborg/goteborg-shots-north.json",
                 "dem": "glo30-N57-E011.tif", "dem_corner": (58.0, 11.0), "geoid": 36.0,
                 "wms": "https://opengeodata.goteborg.se/services/ortofoto/wms/v1", "layer": "orto"},
    "stockholm": {"origin": (59.335, 18.055), "shots": "renderer/boundary/stockholm-shots-north.json",
                  "dem": "glo30-N59-E018.tif", "dem_corner": (60.0, 18.0), "geoid": 23.8, "wms": None, "layer": None},
}
WALLS = osm.WALLS


def osm_xy(lat, lon):
    """Metres east and north of a fixed point, enough to measure a wall's length."""
    return lon * 111320.0 * math.cos(math.radians(lat)), lat * 111320.0


class Dem:
    def __init__(self, path, corner, geoid):
        self.a = tifffile.imread(path).astype(np.float32)
        self.rows, self.cols = self.a.shape
        self.top, self.left, self.geoid = corner[0], corner[1], geoid

    def height(self, lat, lon):
        r = (self.top - np.asarray(lat)) * self.rows - 0.5
        c = (np.asarray(lon) - self.left) * self.cols - 0.5
        r0 = np.clip(np.floor(r).astype(int), 0, self.rows - 2)
        c0 = np.clip(np.floor(c).astype(int), 0, self.cols - 2)
        fr, fc = np.clip(r - r0, 0, 1), np.clip(c - c0, 0, 1)
        a = self.a
        h = a[r0, c0] * (1 - fr) * (1 - fc) + a[r0 + 1, c0] * fr * (1 - fc) + a[r0, c0 + 1] * (1 - fr) * fc + a[r0 + 1, c0 + 1] * fr * fc
        return np.maximum(h, 0.0) + self.geoid


class Camera:
    def __init__(self, city, x0, y0):
        spec = CITIES[city]
        layout = mapgrid.Layout(os.path.join(ROOT, spec["shots"]))
        self.cmin, self.rmax, self.x0, self.y0 = layout.cmin, layout.rmax, x0, y0
        lat0, lon0 = spec["origin"]
        la, lo = math.radians(lat0), math.radians(lon0)
        self.east = np.array([-math.sin(lo), math.cos(lo), 0.0])
        self.north = np.array([-math.sin(la) * math.cos(lo), -math.sin(la) * math.sin(lo), math.cos(la)])
        self.up = np.array([math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)])
        self.origin = msl.ecef(lat0, lon0, 0.0)
        self.lat0, self.lon0 = lat0, lon0

    def pixels(self, lat, lon, h):
        lat, lon, h = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float)), np.asarray(h, float)
        n = msl.A / np.sqrt(1 - msl.E2 * np.sin(lat) ** 2)
        p = np.stack([(n + h) * np.cos(lat) * np.cos(lon), (n + h) * np.cos(lat) * np.sin(lon), (n * (1 - msl.E2) + h) * np.sin(lat)], -1) - self.origin
        X = p @ self.east
        Y = (p @ self.north + p @ self.up) / math.sqrt(2)
        return (X - self.cmin * 512) / MPP - self.x0, ((self.rmax + 1) * 512 - Y) / MPP - self.y0

    def fit_inverse(self, box, h0):
        """The projection is affine to well under a pixel over a piece this size: fit it, so that a
        screen pixel and a height give back latitude and longitude."""
        south, west, north, east = box
        lat, lon = np.meshgrid(np.linspace(south, north, 12), np.linspace(west, east, 12), indexing="ij")
        lat, lon = lat.ravel(), lon.ravel()
        rows = []
        for h in (h0, h0 + 60):
            px, py = self.pixels(lat, lon, np.full(lat.shape, h))
            rows.append((lat, lon, np.full(lat.shape, h), px, py))
        lat = np.concatenate([r[0] for r in rows]); lon = np.concatenate([r[1] for r in rows]); hh = np.concatenate([r[2] for r in rows])
        px = np.concatenate([r[3] for r in rows]); py = np.concatenate([r[4] for r in rows])
        A = np.stack([lat, lon, hh, np.ones_like(lat)], 1)
        cx, *_ = np.linalg.lstsq(A, px, rcond=None)
        cy, *_ = np.linalg.lstsq(A, py, rcond=None)
        self.ax, self.ay = cx, cy
        self.M = np.linalg.inv(np.array([[cx[0], cx[1]], [cy[0], cy[1]]]))
        err = np.abs(A @ cx - px).max(), np.abs(A @ cy - py).max()
        return err

    def inverse(self, px, py, h):
        bx = px - self.ax[2] * h - self.ax[3]
        by = py - self.ay[2] * h - self.ay[3]
        lat = self.M[0, 0] * bx + self.M[0, 1] * by
        lon = self.M[1, 0] * bx + self.M[1, 1] * by
        return lat, lon


class Photo:
    """The orthophoto over a box, fetched from the WMS in SWEREF 99 TM at 0.25 m, in pieces."""

    def __init__(self, city, box, cache):
        spec = CITIES[city]
        self.to3006 = Transformer.from_crs("EPSG:4326", "EPSG:3006", always_xy=True)
        south, west, north, east = box
        xs, ys = self.to3006.transform([west, east, west, east], [south, south, north, north])
        self.e0, self.e1 = min(xs) - 20, max(xs) + 20
        self.n0, self.n1 = min(ys) - 20, max(ys) + 20
        self.res = 0.25
        w, h = int((self.e1 - self.e0) / self.res), int((self.n1 - self.n0) / self.res)
        if os.path.exists(cache):
            self.image = np.asarray(Image.open(cache).convert("RGB"), np.float32)
            return
        canvas = Image.new("RGB", (w, h))
        piece = 2000
        for top in range(0, h, piece):
            for left in range(0, w, piece):
                pw, ph = min(piece, w - left), min(piece, h - top)
                e_a, e_b = self.e0 + left * self.res, self.e0 + (left + pw) * self.res
                n_b, n_a = self.n1 - top * self.res, self.n1 - (top + ph) * self.res
                params = {"service": "WMS", "version": "1.3.0", "request": "GetMap", "layers": spec["layer"], "styles": "",
                          "crs": "EPSG:3006", "bbox": f"{n_a},{e_a},{n_b},{e_b}", "width": pw, "height": ph, "format": "image/jpeg"}
                r = requests.get(spec["wms"], params=params, headers={"User-Agent": "pixel-map-open-render/1"}, timeout=120)
                if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image"):
                    raise SystemExit(f"WMS {r.status_code} {r.text[:200]}")
                canvas.paste(Image.open(io.BytesIO(r.content)).convert("RGB"), (left, top))
        canvas.save(cache, quality=95)
        self.image = np.asarray(canvas, np.float32)

    def sample(self, lat, lon):
        e, n = self.to3006.transform(lon, lat)
        c = (np.asarray(e) - self.e0) / self.res - 0.5
        r = (self.n1 - np.asarray(n)) / self.res - 0.5
        H, W = self.image.shape[:2]
        c0 = np.clip(np.floor(c).astype(int), 0, W - 2); r0 = np.clip(np.floor(r).astype(int), 0, H - 2)
        fc = np.clip(c - c0, 0, 1)[..., None]; fr = np.clip(r - r0, 0, 1)[..., None]
        a = self.image
        return a[r0, c0] * (1 - fr) * (1 - fc) + a[r0 + 1, c0] * fr * (1 - fc) + a[r0, c0 + 1] * (1 - fr) * fc + a[r0 + 1, c0 + 1] * fr * fc


def main():
    city = sys.argv[1]
    x0, y0, width, height = (int(v) for v in sys.argv[2:6])
    out = sys.argv[6]
    spec = CITIES[city]
    if not spec["wms"]:
        raise SystemExit(f"no orthophoto source for {city} yet")
    cam = Camera(city, x0, y0)
    dem = Dem(os.path.join(HERE, "data", spec["dem"]), spec["dem_corner"], spec["geoid"])
    # the ground box: as oppen_render's, for this city's origin
    X0 = cam.cmin * 512 + x0 * MPP; X1 = X0 + width * MPP
    Y1 = (cam.rmax + 1) * 512 - y0 * MPP; Y0 = Y1 - height * MPP
    m_lat, m_lon = 111320.0, 111320.0 * math.cos(math.radians(cam.lat0))
    box = (cam.lat0 + (Y0 * math.sqrt(2) - 120 - 250) / m_lat, cam.lon0 + (X0 - 250) / m_lon,
           cam.lat0 + (Y1 * math.sqrt(2) - 20 + 250) / m_lat, cam.lon0 + (X1 + 250) / m_lon)
    err = cam.fit_inverse(box, spec["geoid"])
    print(f"affine fit, worst error {max(err):.3f} px", flush=True)
    tag = f"{city}_{x0}_{y0}_{width}_{height}"
    photo = Photo(city, box, os.path.join(HERE, "data", f"orto_{tag}.jpg"))
    elements = osm.overpass(*box, os.path.join(HERE, "data", f"osm_{tag}.json"))["elements"]

    # ground: every screen pixel back to the terrain (three rounds of height), then to the photo
    py, px = np.mgrid[0:height, 0:width].astype(np.float64) + 0.5
    h = np.full(px.shape, spec["geoid"] + 5.0)
    for _ in range(4):
        lat, lon = cam.inverse(px, py, h)
        h = dem.height(lat, lon)
    ground = photo.sample(lat, lon)
    image = Image.fromarray(np.clip(ground, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(image)

    # buildings, far (top of the screen) to near, roofs from the photo at the roof's height
    houses = []
    for e in elements:
        tags = e.get("tags", {})
        if "building" in tags and tags.get("building") != "roof" and tags.get("location") != "underground":
            outers, _ = osm.rings_of(e)
            for ring in outers:
                if len(ring) > 3:
                    lat_r = np.array([p[0] for p in ring]); lon_r = np.array([p[1] for p in ring])
                    base = float(dem.height(lat_r, lon_r).min())
                    xs = (lon_r - lon_r.mean()) * 111320 * math.cos(math.radians(lat_r.mean())); ys = (lat_r - lat_r.mean()) * 111320
                    area = abs(float(np.dot(xs, np.roll(ys, 1)) - np.dot(ys, np.roll(xs, 1)))) / 2
                    bx, by = cam.pixels(lat_r, lon_r, np.full(len(ring), base))
                    houses.append((float(by.max()), lat_r, lon_r, base, osm.building_height(tags, area), area))
    rng = random.Random(x0 * 7 + y0)
    # trees with crowns, where the map says there are trees: single trees, and forest and parks
    # scattered; for photos taken before the leaves come (Gothenburg's are)
    trees = []
    if "--trad" in sys.argv:
        for e in elements:
            tags = e.get("tags", {})
            if e["type"] == "node" and tags.get("natural") == "tree":
                trees.append((e["lat"], e["lon"], 11.0))
            kind = osm.ground_class(tags) if "building" not in tags else None
            if kind in ("forest", "park"):
                outers, _ = osm.rings_of(e)
                for ring in outers:
                    if len(ring) < 3:
                        continue
                    lat_a = np.array([p[0] for p in ring]); lon_a = np.array([p[1] for p in ring])
                    pts = list(zip(*cam.pixels(lat_a, lon_a, dem.height(lat_a, lon_a))))
                    mask = Image.new("L", (width, height), 0)
                    ImageDraw.Draw(mask).polygon(pts, fill=255)
                    m = np.asarray(mask)
                    step = 18 if kind == "forest" else 34
                    for yy in range(step // 2, height, step):
                        for xx in range(step // 2, width, step):
                            jx, jy = xx + rng.uniform(-step / 2, step / 2), yy + rng.uniform(-step / 2, step / 2)
                            if 0 <= jx < width and 0 <= jy < height and m[int(jy), int(jx)]:
                                la_t, lo_t = cam.inverse(jx, jy, float(dem.height(*cam.inverse(jx, jy, spec["geoid"] + 10))))
                                trees.append((float(la_t), float(lo_t), rng.uniform(9, 16)))
    light = np.array([1.0, -0.2])

    def draw_house(item):
        _, lat_r, lon_r, base, tall, area = item
        bx, by = cam.pixels(lat_r, lon_r, np.full(len(lat_r), base))
        tx, ty = cam.pixels(lat_r, lon_r, np.full(len(lat_r), base + tall))
        if tx.max() < 0 or ty.min() > height or bx.min() > width or by.max() < 0:
            return
        # the roof's colours: the photo under the footprint, seen at the roof's height
        r0, r1 = int(max(0, math.floor(ty.min()))), int(min(height, math.ceil(ty.max()) + 1))
        c0, c1 = int(max(0, math.floor(tx.min()))), int(min(width, math.ceil(tx.max()) + 1))
        if r1 <= r0 or c1 <= c0:
            return
        gy, gx = np.mgrid[r0:r1, c0:c1].astype(np.float64) + 0.5
        lat_t, lon_t = cam.inverse(gx, gy, np.full(gx.shape, base + tall))
        roof_rgb = photo.sample(lat_t, lon_t)
        mask = Image.new("L", (c1 - c0, r1 - r0), 0)
        ImageDraw.Draw(mask).polygon([(x - c0, y - r0) for x, y in zip(tx, ty)], fill=255)
        inside = np.asarray(mask) > 0
        mean = roof_rgb[inside].mean(0) if inside.any() else np.array([150.0, 150, 150])
        # walls: a facade colour of the usual kind, a little towards the roof's, shaded by the light
        wall = np.array(rng.choice(WALLS), np.float32) * 0.8 + mean * 0.2
        # the outward side of each wall: rings come either way round, so the sign follows the ring's area
        turn = 1.0 if float(np.sum(bx[:-1] * by[1:] - bx[1:] * by[:-1])) > 0 else -1.0
        for k in sorted(range(len(lat_r) - 1), key=lambda k: by[k] + by[k + 1]):
            ex, ey = bx[k + 1] - bx[k], by[k + 1] - by[k]
            normal = turn * np.array([ey, -ex]) / (math.hypot(ex, ey) or 1)
            shade = 0.62 + 0.3 * max(0.0, float(normal @ light))
            draw.polygon([(bx[k], by[k]), (bx[k + 1], by[k + 1]), (tx[k + 1], ty[k + 1]), (tx[k], ty[k])], fill=tuple(int(c * shade) for c in wall))
            # windows: a row per storey of about 3 m, one about every 3 m along the wall
            a_e, a_n = osm_xy(lat_r[k], lon_r[k])
            b_e, b_n = osm_xy(lat_r[k + 1], lon_r[k + 1])
            edge_m = math.hypot(b_e - a_e, b_n - a_n)
            if normal[1] > 0.15 and edge_m > 3 and tall > 4:
                pane = tuple(int(c * shade * 0.38) for c in (150, 170, 190))
                floors, cols = max(1, int(tall / 3.0)), max(1, int(edge_m / 3.0))
                for f in range(floors):
                    for c in range(cols):
                        u0, u1 = (c + 0.25) / cols, (c + 0.75) / cols
                        v0, v1 = (f + 0.3) / floors, (f + 0.78) / floors
                        pts = [(bx[k] + ex * u + (tx[k] - bx[k]) * v, by[k] + ey * u + (ty[k] - by[k]) * v) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
                        draw.polygon(pts, fill=pane)
        image.paste(Image.fromarray(np.clip(roof_rgb, 0, 255).astype(np.uint8)), (c0, r0), mask)

    things = [(float(cam.pixels(t[0], t[1], float(dem.height(t[0], t[1])))[1]), "tree", t) for t in trees]
    things += [(h[0], "house", h) for h in houses]
    things.sort(key=lambda t: t[0])  # far (top of the screen) first
    for _, kind, item in things:
        if kind == "house":
            draw_house(item)
            continue
        lat_t, lon_t, tall_t = item
        bx_t, by_t = cam.pixels(lat_t, lon_t, float(dem.height(lat_t, lon_t)))
        bx_t, by_t = float(bx_t), float(by_t)
        ty_t = by_t - tall_t * 0.75 / math.sqrt(2) / MPP
        r = rng.uniform(2.4, 4.2) / MPP
        g = rng.randint(-16, 16)
        draw.ellipse([bx_t - r * 2.2, by_t - r * 0.55, bx_t + r * 0.2, by_t + r * 0.45], fill=(52, 60, 44))
        for _ in range(7):
            ox, oy = rng.gauss(0, r * 0.45), rng.gauss(0, r * 0.4)
            rr = r * rng.uniform(0.45, 0.7)
            lit = (ox > 0) * 26 + (oy < 0) * 12
            draw.ellipse([bx_t + ox - rr, ty_t + oy - rr, bx_t + ox + rr, ty_t + oy + rr], fill=(44 + g + lit // 2, 88 + g + lit, 38 + g // 2 + lit // 3))
    image.save(out)
    print(out, image.size, f"{len(houses)} buildings, {len(trees)} trees", flush=True)


if __name__ == "__main__":
    main()
