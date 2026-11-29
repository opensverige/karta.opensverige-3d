"""Build the folder that is published on Vercel: the prototype viewer/opensverige.html with a map small enough to upload.

usage: python scripts/make_vercel_site.py [--profile stor|liten] [--workers 6]
       python scripts/make_vercel_site.py --tiles https://pixelkarta.gustaf-garnow.workers.dev/v1

With --tiles the whole maps are read from that address (the Worker in front of the R2 bucket,
deploy/cloudflare/, filled by scripts/upload_r2.py): maps.json points there, and no tiles are
put in the folder. Without it the folder carries its own cut-down map, as described below.

Why the map is cut down. The two maps are about 9 GB in 460,000 tiles. A Vercel deployment made
with its command-line tool takes at most 1 GB of files on the Pro plan and 100 MB on Hobby, and
15,000 files. So the published map keeps every tile only at the coarse levels. At the fine levels
it keeps the surroundings of the houses where organisations sit, which is where the prototype
sends the camera. The tiles are joined four and four into 512-pixel tiles and saved as WebP
(about 45 % of the JPEG bytes at quality 80).

How the viewer knows which tiles exist. A Deep Zoom file (.dzi) may list DisplayRects: rectangles
of the picture that exist at given levels. OpenSeaDragon reads them and never asks for a tile
outside them at those levels; it draws the coarser level there instead. So the viewer's code is
the same as for the full map, and nothing is asked for that is not there.

Profiles (levels: 18 is 0.25 m per pixel, 17 is 0.5 m, 16 is 1 m, 15 is 2 m, 14 is 4 m):
  stor   every tile to level 15; level 16 within about 2 km of the houses, level 17 within 500 m,
         level 18 within 160 m. About 350 MB, for the Pro plan.
  liten  every tile to level 14; level 15 within 1 km, level 16 within 400 m. Under 100 MB, for
         the Hobby plan.

Reads   viewer/opensverige.html and what it loads (viewer/opensverige/ with the flat map's library,
        script and island picture, osd/openseadragon.js, life*.js, life/, maps.json: Stockholm's
        maps only), tiles/<map>.dzi and tiles/<map>_files/
Writes  deploy/vercel/public/   (everything in it is made here and may be thrown away)
Leaves  deploy/vercel/middleware.js and vercel.json alone: the password gate, written by hand.

Standard library and Pillow only.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VIEWER = os.path.join(ROOT, "viewer")
OUT = os.path.join(ROOT, "deploy", "vercel", "public")
TILE = 512  # the published tile; the source tiles are 256

# quality: WebP quality. full: every tile up to this level. windows: level -> (half width, half
# height) of the part kept around every house, in pixels of the full picture (4 pixels per metre).
PROFILES = {
    "stor": {"quality": 80, "full": 15, "windows": {16: (8192, 5120), 17: (2048, 1280), 18: (640, 480)}},
    "liten": {"quality": 72, "full": 14, "windows": {15: (4096, 2560), 16: (1536, 960)}},
}

PAGE_FILES = ["life.js", "life-more.js", "life-pixels.js", os.path.join("osd", "openseadragon.js")]


ALL_CITIES = False   # set by --tiles: every city's map, its tiles read from the Worker


def prototype_maps():
    """viewer/maps.json with the maps the prototype shows. With --tiles all of them (Stockholm,
    Göteborg, Malmö); without it Stockholm's two only, as the other cities' tiles would not fit in
    a deployment."""
    config = json.load(open(os.path.join(VIEWER, "maps.json"), encoding="utf-8"))
    if not ALL_CITIES:
        config["maps"] = [entry for entry in config["maps"] if "city" not in entry]
    config.pop("cities", None)
    return config


def read_dzi(path):
    text = open(path, encoding="utf-8").read()
    width, height = int(re.search(r'Width="(\d+)"', text).group(1)), int(re.search(r'Height="(\d+)"', text).group(1))
    size, kind = int(re.search(r'TileSize="(\d+)"', text).group(1)), re.search(r'Format="(\w+)"', text).group(1)
    assert size * 2 == TILE and 'Overlap="0"' in text, "the source is expected as 256-pixel tiles without overlap"
    return width, height, kind


def level_size(width, height, level, top):
    scale = 2 ** (top - level)
    return math.ceil(width / scale), math.ceil(height / scale)


def kept_tiles(width, height, top, profile, pins):
    """level -> set of (column, row) of the published tiles."""
    keep = {}
    for level in range(top + 1):
        lw, lh = level_size(width, height, level, top)
        cols, rows = math.ceil(lw / TILE), math.ceil(lh / TILE)
        if level <= profile["full"]:
            keep[level] = {(c, r) for c in range(cols) for r in range(rows)}
            continue
        keep[level] = set()
        half = profile["windows"].get(level)
        if not half:
            continue
        step = TILE * 2 ** (top - level)  # a tile of this level, in pixels of the full picture
        for x, y in pins:
            for c in range(max(0, int((x - half[0]) // step)), min(cols - 1, int((x + half[0]) // step)) + 1):
                for r in range(max(0, int((y - half[1]) // step)), min(rows - 1, int((y + half[1]) // step)) + 1):
                    keep[level].add((c, r))
    return keep


def rects_of(tiles):
    """The tiles of one level as rectangles (column, row, columns, rows): runs along a row, equal runs joined downwards."""
    runs = {}
    for row in sorted({r for _, r in tiles}):
        cols = sorted(c for c, r in tiles if r == row)
        start = prev = cols[0]
        for c in cols[1:] + [None]:
            if c is not None and c == prev + 1:
                prev = c
                continue
            runs.setdefault((start, prev - start + 1), []).append(row)
            if c is not None:
                start = prev = c
    out = []
    for (start, count), rows in runs.items():
        first = last = rows[0]
        for row in rows[1:] + [None]:
            if row is not None and row == last + 1:
                last = row
                continue
            out.append((start, first, count, last - first + 1))
            if row is not None:
                first = last = row
    return sorted(out)


def make_tile(job):
    """Join up to four source tiles into one published tile. Returns its size in bytes."""
    source, target, level, c, r, lw, lh, kind, quality = job
    path = os.path.join(target, str(level), f"{c}_{r}.webp")
    if os.path.exists(path):
        return os.path.getsize(path)
    w, h = min(TILE, lw - c * TILE), min(TILE, lh - r * TILE)
    picture = Image.new("RGB", (w, h))
    for dc in (0, 1):
        for dr in (0, 1):
            part = os.path.join(source, str(level), f"{2 * c + dc}_{2 * r + dr}.{kind}")
            if os.path.exists(part):
                with Image.open(part) as tile:
                    picture.paste(tile.convert("RGB"), (dc * TILE // 2, dr * TILE // 2))
    picture.save(path + ".part", "WEBP", quality=quality, method=5)
    os.replace(path + ".part", path)
    return os.path.getsize(path)


def copy_page():
    os.makedirs(OUT, exist_ok=True)
    shutil.copyfile(os.path.join(VIEWER, "opensverige.html"), os.path.join(OUT, "index.html"))
    for name in PAGE_FILES:
        os.makedirs(os.path.dirname(os.path.join(OUT, name)), exist_ok=True)
        shutil.copyfile(os.path.join(VIEWER, name), os.path.join(OUT, name))
    with open(os.path.join(OUT, "maps.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(prototype_maps(), handle, ensure_ascii=False, indent=2)
    for folder in ("opensverige",):
        shutil.rmtree(os.path.join(OUT, folder), ignore_errors=True)
        shutil.copytree(os.path.join(VIEWER, folder), os.path.join(OUT, folder))
    # the moving layer's files of each map (not the highlights of the ordinary viewer)
    life = os.path.join(OUT, "life")
    shutil.rmtree(life, ignore_errors=True)
    os.makedirs(life)
    for name in os.listdir(os.path.join(VIEWER, "life")):
        path = os.path.join(VIEWER, "life", name)
        if os.path.isfile(path) and "highlights" not in name and name.split("-")[0] in {entry["id"] for entry in prototype_maps()["maps"]}:
            shutil.copyfile(path, os.path.join(life, name))


def main():
    if "--tiles" in sys.argv:
        global ALL_CITIES
        ALL_CITIES = True
        base = sys.argv[sys.argv.index("--tiles") + 1].rstrip("/")
        copy_page()
        config = prototype_maps()
        for entry in config["maps"]:
            entry["dzi"] = base + "/" + os.path.basename(entry["dzi"])
        with open(os.path.join(OUT, "maps.json"), "w", encoding="utf-8", newline="\n") as handle:
            json.dump(config, handle, ensure_ascii=False, indent=2)
        shutil.rmtree(os.path.join(OUT, "tiles"), ignore_errors=True)   # made here, and made again by a run without --tiles
        total = count = 0
        for folder, _, files in os.walk(OUT):
            count += len(files)
            total += sum(os.path.getsize(os.path.join(folder, file)) for file in files)
        print(f"deploy/vercel/public: {count} files, {total / 1e6:.1f} MB, tiles at {base}")
        return
    name = sys.argv[sys.argv.index("--profile") + 1] if "--profile" in sys.argv else "stor"
    workers = int(sys.argv[sys.argv.index("--workers") + 1]) if "--workers" in sys.argv else 6
    profile = PROFILES[name]
    copy_page()
    config = prototype_maps()
    orgs = json.load(open(os.path.join(VIEWER, "opensverige", "orgs.json"), encoding="utf-8"))
    os.makedirs(os.path.join(OUT, "tiles"), exist_ok=True)

    for entry in config["maps"]:
        stem = os.path.splitext(os.path.basename(entry["dzi"]))[0]
        width, height, kind = read_dzi(os.path.join(ROOT, "tiles", stem + ".dzi"))
        top = math.ceil(math.log2(max(width, height)))
        source = os.path.join(ROOT, "tiles", stem + "_files")
        target = os.path.join(OUT, "tiles", stem + "_files")
        pins = sorted({tuple(o["at"][entry["id"]]["pin"]) for o in orgs["orgs"] if o["at"].get(entry["id"], {}).get("hus")})
        keep = kept_tiles(width, height, top, profile, pins)

        # tiles left from an earlier run with another profile go away, so the folder matches the .dzi
        for level in os.listdir(target) if os.path.isdir(target) else []:
            for file in os.listdir(os.path.join(target, level)):
                c, r = file.split(".")[0].split("_")
                if not file.endswith(".webp") or (int(c), int(r)) not in keep.get(int(level), ()):
                    os.remove(os.path.join(target, level, file))
        jobs = []
        for level, tiles in keep.items():
            os.makedirs(os.path.join(target, str(level)), exist_ok=True)
            lw, lh = level_size(width, height, level, top)
            jobs += [(source, target, level, c, r, lw, lh, kind, profile["quality"]) for c, r in sorted(tiles)]
        with ProcessPoolExecutor(workers) as pool:
            sizes = list(pool.map(make_tile, jobs, chunksize=16))

        # the .dzi: the levels above the full ones exist only inside these rectangles. A level
        # with no tile at all gets one empty rectangle, or the viewer would take it as complete.
        rects = []
        for level in range(profile["full"] + 1, top + 1):
            step = TILE * 2 ** (top - level)
            found = rects_of(keep[level]) or [(0, 0, 0, 0)]
            rects += [f'<DisplayRect MinLevel="{level}" MaxLevel="{level}"><Rect X="{c * step}" Y="{r * step}" '
                      f'Width="{n * step}" Height="{m * step}"/></DisplayRect>' for c, r, n, m in found]
        with open(os.path.join(OUT, "tiles", stem + ".dzi"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write('<?xml version="1.0" encoding="UTF-8"?>\n<Image xmlns="http://schemas.microsoft.com/deepzoom/2008" '
                         f'Format="webp" Overlap="0" TileSize="{TILE}">\n<Size Width="{width}" Height="{height}"/>\n'
                         f'<DisplayRects>{"".join(rects)}</DisplayRects>\n</Image>\n')
        per = {}
        for job, size in zip(jobs, sizes):
            per.setdefault(job[2], [0, 0])
            per[job[2]][0] += 1
            per[job[2]][1] += size
        deep = ", ".join(f"level {level}: {n} tiles {b / 1e6:.1f} MB" for level, (n, b) in sorted(per.items()) if level > profile["full"] - 1)
        print(f"{entry['id']}: {len(jobs)} tiles, {sum(sizes) / 1e6:.1f} MB, {len(rects)} rectangles ({deep})", flush=True)

    total = count = 0
    for folder, _, files in os.walk(OUT):
        count += len(files)
        total += sum(os.path.getsize(os.path.join(folder, file)) for file in files)
    print(f"deploy/vercel/public: {count} files, {total / 1e6:.1f} MB (profile {name})")


if __name__ == "__main__":
    main()
