"""As rita_och_jamfor.py, for any north-up map: redraw a 2 x 2 window group from an open render on
the local card with the map's own recipe (start noise from the ground when the map was drawn so),
and lay it beside the map's Google colour and its drawn windows at the same place.

usage: python rita_och_jamfor_karta.py <map dir name> <x0> <y0> <open colour png> <name>
       e.g. goteborg-norr 66816 56832 data/G1-ortofoto.png G1-landala
"""
from __future__ import annotations

import glob
import json
import os
import sys
import time

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "diffusion"))
sys.path.insert(0, HERE)
import rita_och_jamfor as base  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
WIN, SIZE, OFFS = base.WIN, base.SIZE, base.OFFS


def region_at(map_name, x0, y0):
    for path in glob.glob(os.path.join(ROOT, "diffusion", "blocks", map_name, "region-*", "block.json")):
        b = json.load(open(path))
        ox, oy = b["offset"]["x"], b["offset"]["y"]
        if ox <= x0 and oy <= y0 and x0 + SIZE <= ox + b["width"] and y0 + SIZE <= oy + b["height"]:
            return os.path.dirname(path), b
    raise SystemExit("no region holds the whole group")


def main():
    map_name, x0, y0, source_path, name = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5]
    folder, block = region_at(map_name, x0, y0)
    ox, oy = block["offset"]["x"], block["offset"]["y"]
    colour = Image.open(os.path.join(folder, "color.png")).convert("RGB").crop((x0 - ox, y0 - oy, x0 - ox + SIZE, y0 - oy + SIZE))
    old = base.blend([Image.open(os.path.join(folder, "windows", f"w_{x0 - ox + dx}_{y0 - oy + dy}.png")).convert("RGB") for dx, dy in OFFS])
    source = Image.open(source_path).convert("RGB")
    import run_block

    pipe = run_block.load_pipe(local_only=True, model=os.environ.get("SIMCITY_MODEL"))
    ground = bool(block.get("groundNoise"))
    noise = run_block.recipe_noise(pipe, WIN) if ground else None
    started = time.time()
    drawn = []
    for dx, dy in OFFS:
        tile = source.crop((dx, dy, dx + WIN, dy + WIN))
        # the window's place counted from the grid shot corner, as run_block.py counts it
        latents = run_block.ground_latents(noise, ox + (x0 - ox + dx), oy + (y0 - oy + dy), pipe.vae_scale_factor) if ground else None
        drawn.append(run_block.draw_window(pipe, tile, WIN, True, latents))
        print(f"window {len(drawn)}/4 {time.time() - started:.0f}s", flush=True)
    new = base.blend(drawn)
    out_dir = os.path.join(HERE, "resultat")
    os.makedirs(out_dir, exist_ok=True)
    new.save(os.path.join(out_dir, f"{name}-ritad.png"))
    panels = [base.label(colour, "Google: färg"), base.label(old, "Google: ritad (kartan i dag)"),
              base.label(source, "Öppen data + flygfoto: färg"), base.label(new, "Öppen data + flygfoto: ritad")]
    half = [p.resize((SIZE // 2, SIZE // 2), Image.Resampling.LANCZOS) for p in panels]
    sheet = Image.new("RGB", (SIZE + 8, SIZE + 8), (255, 255, 255))
    for i, p in enumerate(half):
        sheet.paste(p, ((i % 2) * (SIZE // 2 + 8), (i // 2) * (SIZE // 2 + 8)))
    sheet.save(os.path.join(out_dir, f"{name}-jamforelse.jpg"), quality=90)
    print("saved", name, f"{(time.time() - started) / 4:.0f}s per window, ground noise {ground}", flush=True)


if __name__ == "__main__":
    main()
