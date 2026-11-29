"""Make the whole maps ready for hosting: every tile, as 512-pixel WebP, in tiles-webp/.

usage: python scripts/make_webp_tiles.py [map ...] [--workers 6] [--quality 80] [--out tiles-webp]
       map: the name of a .dzi in tiles/ without the ending (default: every map of viewer/maps.json)

The maps in tiles/ are 256-pixel JPEG tiles (about 19 GB and 840,000 files for the four maps).
For hosting they are joined four and four into 512-pixel tiles and saved as WebP, the same way
as the published prototype's cut-down map (scripts/make_vercel_site.py, whose tile maker is used
here): a quarter of the files and somewhat under half the bytes. Nothing is left out: every
level, every tile.

A tile that already exists is left alone, so a stopped run can be started again. The .dzi of a
map is written when all its tiles are there. The workers run at low priority, so the computer
can be used meanwhile.

Reads   viewer/maps.json, tiles/<map>.dzi, tiles/<map>_files/
Writes  <out>/<map>.dzi, <out>/<map>_files/<level>/<column>_<row>.webp, <out>/convert.log

Standard library and Pillow only.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

from make_vercel_site import ROOT, TILE, VIEWER, level_size, make_tile, read_dzi


def low_priority():
    """Below normal priority for this process (Windows), so the work gives way to whatever else runs."""
    try:
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00004000)
    except Exception:
        pass


def option(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main():
    workers, quality = int(option("--workers", 6)), int(option("--quality", 80))
    out = os.path.join(ROOT, option("--out", "tiles-webp"))
    named = [a for i, a in enumerate(sys.argv[1:], 1) if not a.startswith("--") and not sys.argv[i - 1].startswith("--")]
    config = json.load(open(os.path.join(VIEWER, "maps.json"), encoding="utf-8"))
    stems = named or [os.path.splitext(os.path.basename(entry["dzi"]))[0] for entry in config["maps"]]
    os.makedirs(out, exist_ok=True)
    log = open(os.path.join(out, "convert.log"), "a", encoding="utf-8")

    def say(text):
        line = time.strftime("%H:%M:%S ") + text
        print(line, flush=True)
        log.write(line + "\n")
        log.flush()

    low_priority()
    with ProcessPoolExecutor(workers, initializer=low_priority) as pool:
        for stem in stems:
            width, height, kind = read_dzi(os.path.join(ROOT, "tiles", stem + ".dzi"))
            top = math.ceil(math.log2(max(width, height)))
            source = os.path.join(ROOT, "tiles", stem + "_files")
            target = os.path.join(out, stem + "_files")
            jobs = []
            for level in range(top + 1):
                os.makedirs(os.path.join(target, str(level)), exist_ok=True)
                lw, lh = level_size(width, height, level, top)
                jobs += [(source, target, level, c, r, lw, lh, kind, quality)
                         for c in range(math.ceil(lw / TILE)) for r in range(math.ceil(lh / TILE))]
            say(f"{stem}: {width} x {height}, {len(jobs)} tiles to have")
            done = size = 0
            t0 = last = time.time()
            for n in pool.map(make_tile, jobs, chunksize=32):
                done += 1
                size += n
                if time.time() - last > 60:
                    last = time.time()
                    say(f"{stem}: {done} of {len(jobs)} ({100 * done / len(jobs):.0f} %), {size / 1e9:.2f} GB")
            with open(os.path.join(out, stem + ".dzi"), "w", encoding="utf-8", newline="\n") as handle:
                handle.write('<?xml version="1.0" encoding="UTF-8"?>\n<Image xmlns="http://schemas.microsoft.com/deepzoom/2008" '
                             f'Format="webp" Overlap="0" TileSize="{TILE}">\n<Size Width="{width}" Height="{height}"/>\n</Image>\n')
            say(f"{stem}: done, {len(jobs)} tiles, {size / 1e9:.2f} GB, {(time.time() - t0) / 60:.0f} min")
    say("all done")


if __name__ == "__main__":
    main()
