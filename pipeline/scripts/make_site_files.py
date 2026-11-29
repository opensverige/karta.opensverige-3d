"""The files the site (karta.opensverige.se) reads to show the pixel maps, beside the tiles.

usage: python scripts/make_site_files.py                    (writes deploy/site/v1/)
       python scripts/make_site_files.py --upload <key file>   (and puts them in the R2 bucket, under v1/)

The site's code is open; what is made from the maps is not, so the site carries none of it. It
is told one address (the Worker in front of the bucket) and reads everything from there:

  v1/karta.json          which cities there are, and for each its map: the tiles' description
                         (.dzi), where the map lies on the ground (origin, corner in metres,
                         heading, ground height), its size, its island picture and its edge
  v1/oar/<map>.webp      the whole map as one small picture: the island on the flat map
  v1/oar/<map>-kant.png  the drawn city's soft edge (alpha): where the pixel map is shown
  v1/oar/hus-<map>-<house>.png   one house's shape in the map (alpha), for outlining the house of
                         a chosen organisation
  v1/oar/exempel-hus.webp   a small picture of a lit house (viewer/opensverige/exempel-hus-liten.webp),
                         shown to one whose house is not lit yet; "example" in karta.json

and, in karta.json for each city, where the site's organisations stand in its map (the site knows
them by the same ids; made by scripts/make_opensverige_layer.py and make_opensverige_utan_adress.py):

  water       organisation id -> [x, y] in the map: the place in the water of one the site knows
              only to its municipality
  addresses   organisation id -> house: the house of one with an address
  houses      house -> its picture and where it lies in the map (x, y, w, h)

and what moves in the city (viewer/life/, made by traffic/build_life_roads.py), packed for the web:

  v1/liv/<map>-roads.bin.gz, -rails.bin.gz, -ferries.bin.gz   the lines cars, trains and ferries
                         run on. The viewer's own files hold every sample as two floats and a
                         byte (7 MB of roads for Stockholm). Here a sample is two 16-bit steps
                         from the one before, in quarters of a map pixel, and one bit for seen or
                         hidden, and the whole is gzipped (the page unpacks it itself). Layout, all
                         little endian: start uint32[E + 1], from uint32[E], to uint32[E],
                         x0 int32[E], y0 int32[E] (an edge's first sample), dx int16[S],
                         dy int16[S] (0 for an edge's first sample), info uint8[E],
                         vis uint8[ceil(S / 8)] (bit s % 8 of byte s // 8)
  v1/liv/<map>-water.png the open water the small boats keep to, 1/64 of the map's size

  v1/liv/figur-<name>.png the figures that are pictures, not drawn in code: balloons, the Vasa,
                         a plane (viewer/life/figurer/, made by scripts/make_figures.py)

  life        in karta.json per city: for roads, rails and ferries the file and its counts
              (edges, samples, nodes, stepMeters, unit), the water picture, and the figures
              (figures: balloons, a list; ship; plane). The site draws its own where one is missing.

One map per city: the first in viewer/maps.json (for Stockholm, north up). The second angle of
Stockholm is not in the site yet.

The key file is the one scripts/upload_r2.py describes; it is read, never printed. These files
are small and may change (a city is added, an island is drawn again), so they get a short cache
time, unlike the tiles.

Reads   viewer/maps.json, viewer/opensverige/oar/, viewer/opensverige/orgs.json and utan-adress.json,
        viewer/opensverige/hus/, viewer/life/
Writes  deploy/site/v1/, and with --upload the bucket
"""
from __future__ import annotations

import gzip
import json
import os
import re
import shutil
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OAR = os.path.join(ROOT, "viewer", "opensverige", "oar")
OUT = os.path.join(ROOT, "deploy", "site", "v1")
GROUND_HEIGHT = 45          # Stockholm's maps do not say theirs (viewer/opensverige/proto.js)
TYPES = {".json": "application/json; charset=utf-8", ".webp": "image/webp", ".png": "image/png", ".gz": "application/octet-stream"}
CACHE = {".json": "public, max-age=300", ".webp": "public, max-age=86400", ".png": "public, max-age=86400", ".gz": "public, max-age=86400"}
LIFE = os.path.join(ROOT, "viewer", "life")
UNIT = 0.25                 # map pixels per step of a packed coordinate


def pack_net(map_id, kind):
    """One network of the viewer's (json + bin) packed for the web. Returns its entry for karta.json, or None."""
    source = os.path.join(LIFE, f"{map_id}-{kind}")
    if not os.path.exists(source + ".bin"):
        return None
    meta = json.load(open(source + ".json", encoding="utf-8"))
    E, S = meta["edges"], meta["samples"]
    raw = open(source + ".bin", "rb").read()
    at = 0

    def take(dtype, count):
        nonlocal at
        out = np.frombuffer(raw, dtype=dtype, count=count, offset=at)
        at += out.nbytes
        return out

    start, frm, to = take("<u4", E + 1), take("<u4", E), take("<u4", E)
    x, y = take("<f4", S), take("<f4", S)
    info, vis = take("u1", E), take("u1", S)
    assert at == len(raw), (kind, at, len(raw))
    qx = np.round(x.astype(np.float64) / UNIT).astype(np.int64)
    qy = np.round(y.astype(np.float64) / UNIT).astype(np.int64)
    dx, dy = np.diff(qx, prepend=qx[:1]), np.diff(qy, prepend=qy[:1])
    first = start[:-1].astype(np.int64)
    dx[first], dy[first] = 0, 0
    if max(np.abs(dx).max(), np.abs(dy).max()) > 32767:
        raise SystemExit(f"{map_id}-{kind}: a step between two samples is too long for 16 bits")
    body = b"".join([start.astype("<u4").tobytes(), frm.astype("<u4").tobytes(), to.astype("<u4").tobytes(),
                     qx[first].astype("<i4").tobytes(), qy[first].astype("<i4").tobytes(),
                     dx.astype("<i2").tobytes(), dy.astype("<i2").tobytes(), info.tobytes(),
                     np.packbits(vis > 0, bitorder="little").tobytes()])
    name = f"liv/{map_id}-{kind}.bin.gz"
    with open(os.path.join(OUT, name), "wb") as f:
        f.write(gzip.compress(body, 9, mtime=0))
    return {"file": name, "edges": E, "samples": S, "nodes": meta["nodes"], "stepMeters": meta["stepMeters"], "unit": UNIT}


def pack_life(map_id):
    life = {}
    for kind in ("roads", "rails", "ferries"):
        entry = pack_net(map_id, kind)
        if entry:
            life[kind] = entry
    water = f"{map_id}-water.png"
    if os.path.exists(os.path.join(LIFE, water)):
        shutil.copyfile(os.path.join(LIFE, water), os.path.join(OUT, "liv", water))
        life["water"] = "liv/" + water
    figures = pack_figures()
    if figures:
        life["figures"] = figures
    return life


def pack_figures():
    """The same figures for every city; the site knows which city has a ship to sink."""
    folder, figures = os.path.join(LIFE, "figurer"), {}
    if not os.path.isdir(folder):
        return figures
    for name in sorted(os.listdir(folder)):
        if not re.fullmatch(r"[a-z0-9-]+\.png", name):
            raise SystemExit("a figure name the picture service would not hand out: " + name)
        served = "liv/figur-" + name
        shutil.copyfile(os.path.join(folder, name), os.path.join(OUT, served))
        if name.startswith("ballong"):
            figures.setdefault("balloons", []).append(served)
        elif name == "vasa.png":
            figures["ship"] = served
        elif name == "flygplan.png":
            figures["plane"] = served
    return figures


def build():
    config = json.load(open(os.path.join(ROOT, "viewer", "maps.json"), encoding="utf-8"))
    labels = {c["id"]: c["label"] for c in config["cities"]}
    cities, seen = [], set()
    os.makedirs(os.path.join(OUT, "oar"), exist_ok=True)
    os.makedirs(os.path.join(OUT, "liv"), exist_ok=True)
    orgs = json.load(open(os.path.join(ROOT, "viewer", "opensverige", "orgs.json"), encoding="utf-8"))
    afloat = json.load(open(os.path.join(ROOT, "viewer", "opensverige", "utan-adress.json"), encoding="utf-8"))
    for entry in config["maps"]:
        city = entry.get("city", "stockholm")
        if city in seen:
            continue
        seen.add(city)
        island = json.load(open(os.path.join(OAR, entry["id"] + ".json"), encoding="utf-8"))
        for name in (entry["id"] + ".webp", entry["id"] + "-kant.png"):
            shutil.copyfile(os.path.join(OAR, name), os.path.join(OUT, "oar", name))
        # the organisations in this map: those without an address in the water, the others on their house
        water = {org: [round(v["plats"][0]), round(v["plats"][1])] for org, v in sorted(afloat.get(entry["id"], {}).items()) if v.get("vatten")}
        addresses = {o["id"]: o["at"][entry["id"]]["hus"] for o in orgs["orgs"]
                     if o.get("pt") == "exakt" and (o["at"].get(entry["id"]) or {}).get("hus")}
        houses = {}
        for key in sorted(set(addresses.values())):
            house = orgs["hus"][entry["id"]][key]
            name = "hus-" + entry["id"] + "-" + key + ".png"
            if not re.fullmatch(r"[a-z0-9-]+\.png", name):
                raise SystemExit("a house name the picture service would not hand out: " + name)
            shutil.copyfile(os.path.join(ROOT, "viewer", house["picture"]), os.path.join(OUT, "oar", name))
            houses[key] = {"picture": "oar/" + name, "x": house["x"], "y": house["y"], "w": house["w"], "h": house["h"]}
        cities.append({
            "id": city,
            "label": labels[city],
            "water": water,
            "addresses": addresses,
            "houses": houses,
            "life": pack_life(entry["id"]),
            "map": {
                "id": entry["id"],
                "dzi": os.path.basename(entry["dzi"]),
                "heading": entry["headingDegrees"],
                "origin": entry.get("origin", config["origin"]),
                "xMeters": entry["xMeters"],
                "yMeters": entry["yMeters"],
                "groundHeight": entry.get("groundHeight", GROUND_HEIGHT),
                "width": island["width"],
                "height": island["height"],
                "island": "oar/" + entry["id"] + ".webp",
                "edge": "oar/" + entry["id"] + "-kant.png",
            },
        })
    manifest = {"version": 1, "metersPerPixel": config["metersPerPixel"], "cities": cities}
    example = os.path.join(ROOT, "viewer", "opensverige", "exempel-hus-liten.webp")
    if os.path.exists(example):
        shutil.copyfile(example, os.path.join(OUT, "oar", "exempel-hus.webp"))
        manifest["example"] = "oar/exempel-hus.webp"
    with open(os.path.join(OUT, "karta.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    files = ["karta.json"] + sorted("oar/" + n for n in os.listdir(os.path.join(OUT, "oar"))) + sorted("liv/" + n for n in os.listdir(os.path.join(OUT, "liv")))
    shown = [n for n in files if not n.startswith("oar/hus-")]
    print("deploy/site/v1:", ", ".join(f"{n} ({os.path.getsize(os.path.join(OUT, n)):,})" for n in shown),
          f"and {len(files) - len(shown)} house pictures ({sum(os.path.getsize(os.path.join(OUT, n)) for n in files if n not in shown):,})")
    for c in cities:
        print(f"  {c['id']}: {len(c['water'])} in the water, {len(c['addresses'])} with an address in {len(c['houses'])} houses")
    return files


def upload(files, key_file):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from upload_r2 import Bucket
    key = json.load(open(key_file, encoding="utf-8-sig"))
    bucket, failed = Bucket(key), 0
    for name in files:
        kind = os.path.splitext(name)[1]
        body = open(os.path.join(OUT, name), "rb").read()
        # a packed network is megabytes: said before it is sent
        if kind == ".gz":
            print(f"v1/{name}: {len(body):,} bytes ...", flush=True)
        status, answer = bucket.request("PUT", "v1/" + name, body, {"content-type": TYPES[kind], "cache-control": CACHE[kind]})
        if status != 200 or not name.startswith("oar/hus-"):
            print(f"v1/{name}: HTTP {status}" + ("" if status == 200 else " " + answer.decode("utf-8", "replace")[:200]))
        failed += status != 200
    print(f"uploaded {len(files) - failed} of {len(files)}")
    return failed


if __name__ == "__main__":
    made = build()
    if "--upload" in sys.argv:
        sys.exit(1 if upload(made, sys.argv[sys.argv.index("--upload") + 1]) else 0)
