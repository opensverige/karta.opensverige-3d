"""Trees and grass the redraw has put where the colour image has none: per window, the map's against the new.

usage: python docs/forskning-5x/e1/regionprov/region_green.py [norr] [forsta]      (CPU only)

block_job()'s "invented" only counts cells where the colour image is flat, so a tree drawn on a paved quay or a
yard is not caught by it. Here a pixel is invented green when the redraw is saturated green there (green more
than 25 over red and over blue) and the colour image has nothing green within 12 px (its green, blurred over
5 px, is not above both red and blue by more than 6; grey paving reads 2 to 4, wood 12 and more). Blobs of at least 400 px (25 m2, a small tree) are counted.
The same is counted on the two blends as they would be shown, split by how many windows cover a pixel: where
windows overlap, a tree only one of them drew is faint in the blend, and a tree all of them drew is solid.
Writes pahittat-gront.json beside this script, <version>-invented-green.png in the trial folder, sheets
pahittat-gront-<trial>-<n>.jpg (half size: colour image, the map's window, the new window, the new with what
counts in magenta) of the windows where the new drawing has more, and prints the windows where the new drawing has 2,000 px more of it
than the map's window, and the other way round.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import region_lib as rl  # noqa: E402

bm = rl.bm
WIN = rl.WIN
BLOB = 400
MORE = 2000


def invented(redraw, colour):
    r = redraw.astype(np.int16)
    green = (r[..., 1] > r[..., 0] + 25) & (r[..., 1] > r[..., 2] + 25)
    c = np.asarray(Image.fromarray(colour).filter(ImageFilter.BoxBlur(2)), dtype=np.int16)
    veg = (c[..., 1] > c[..., 0] + 6) & (c[..., 1] > c[..., 2] + 6)
    mask = green & ~bm.spread(veg, 25, True)
    mask = bm.spread(bm.spread(mask, 5, False), 5, True)  # drop specks and thin rims
    blobs = [ys.size for ys, _ in bm.groups(mask) if ys.size >= BLOB]
    return int(sum(blobs)), len(blobs), mask


def main():
    path = os.path.join(HERE, "pahittat-gront.json")
    results = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    for name in sys.argv[1:] or list(rl.TRIALS):
        trial = rl.Trial(name)
        colour = np.asarray(trial.colour())
        rows = []
        for (x, y), (lx, ly) in trial.windows.items():
            tile = np.ascontiguousarray(colour[ly : ly + WIN, lx : lx + WIN])
            row = {"x": x, "y": y, "file": f"w_{lx}_{ly}.png"}
            for version in rl.VERSIONS:
                px, count, _ = invented(np.asarray(Image.open(trial.path(version, x, y)).convert("RGB")), tile)
                row[version] = {"px": px, "blobs": count}
            rows.append(row)
        new_more = sorted((r for r in rows if r["ground"]["px"] - r["map"]["px"] >= MORE), key=lambda r: r["map"]["px"] - r["ground"]["px"])
        map_more = sorted((r for r in rows if r["map"]["px"] - r["ground"]["px"] >= MORE), key=lambda r: r["ground"]["px"] - r["map"]["px"])
        # the same on the blends as they would be shown, split by how many windows cover a pixel
        cover = np.zeros((trial.height, trial.width), dtype=np.uint8)
        for (x, y) in trial.windows:
            cover[y - trial.y0 : y - trial.y0 + WIN, x - trial.x0 : x - trial.x0 + WIN] += 1
        shown = {}
        for version in rl.VERSIONS:
            blend = np.asarray(Image.open(os.path.join(trial.dir, f"{version}-blend.png")).convert("RGB"))
            px, count, mask = invented(blend, colour)
            shown[version] = {"px": px, "blobs": count, "allPxWhereOneWindow": int((mask & (cover == 1)).sum()), "allPxWhereTwo": int((mask & (cover == 2)).sum()), "allPxWhereFour": int((mask & (cover == 4)).sum())}  # "px" is in blobs of 400 px and more; the split counts every pixel
            Image.fromarray((mask * 255).astype(np.uint8), "L").save(os.path.join(trial.dir, f"{version}-invented-green.png"))
            del blend, mask
        areas = {"one": int((cover == 1).sum()), "two": int((cover == 2).sum()), "four": int((cover == 4).sum())}
        # the windows where the new drawing has more, to be looked at: colour, the map's window, the new, and the new with what counts marked
        from PIL import ImageDraw, ImageFont

        font = ImageFont.truetype("arial.ttf", 22)
        for start in range(0, len(new_more), 3):
            part = new_more[start : start + 3]
            sheet = Image.new("RGB", (4 * (WIN + 16) - 16, len(part) * (WIN + 16) - 16), (255, 255, 255))
            draw = ImageDraw.Draw(sheet)
            for k, row in enumerate(part):
                lx, ly = trial.windows[(row["x"], row["y"])]
                tile = np.ascontiguousarray(colour[ly : ly + WIN, lx : lx + WIN])
                old_w = np.asarray(Image.open(trial.path("map", row["x"], row["y"])).convert("RGB"))
                new_w = np.asarray(Image.open(trial.path("ground", row["x"], row["y"])).convert("RGB"))
                marked = (new_w * 0.5).astype(np.uint8)
                mask = invented(new_w, tile)[2]
                marked[mask] = (255, 0, 255)
                for col, picture in enumerate((tile, old_w, new_w, marked)):
                    sheet.paste(Image.fromarray(picture), (col * (WIN + 16), k * (WIN + 16)))
                draw.rectangle((0, k * (WIN + 16), 760, k * (WIN + 16) + 30), fill=(255, 255, 255))
                draw.text((6, k * (WIN + 16) + 3), f"fönster {row['x']},{row['y']}: påhittat grönt {row['map']['px']} px i kartans, {row['ground']['px']} px i det nya", fill=(0, 0, 0), font=font)
            sheet.resize((sheet.width // 2, sheet.height // 2), Image.Resampling.LANCZOS).save(os.path.join(HERE, f"pahittat-gront-{name}-{start // 3 + 1}.jpg"), quality=90)
        results[name] = {
            "inTheBlend": shown,
            "pxCoveredBy": areas,
            "windows": len(rows),
            "pxMap": sum(r["map"]["px"] for r in rows),
            "pxGround": sum(r["ground"]["px"] for r in rows),
            "blobsMap": sum(r["map"]["blobs"] for r in rows),
            "blobsGround": sum(r["ground"]["blobs"] for r in rows),
            "windowsWithAnyMap": sum(r["map"]["blobs"] > 0 for r in rows),
            "windowsWithAnyGround": sum(r["ground"]["blobs"] > 0 for r in rows),
            "newHasMore": new_more,
            "mapHasMore": map_more,
            "rows": rows,
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(results, handle, indent=1)
        r = results[name]
        print(f"{name}: invented green in the blend as shown: map {shown['map']}, new {shown['ground']}; px covered by one, two, four windows {areas}")
        print(f"{name}: invented green, map {r['pxMap']} px in {r['blobsMap']} blobs ({r['windowsWithAnyMap']} windows), new {r['pxGround']} px in {r['blobsGround']} blobs ({r['windowsWithAnyGround']} windows)")
        for row in new_more:
            print(f"   new has more: {row['x']},{row['y']} {row['file']} map {row['map']} new {row['ground']}")
        for row in map_more:
            print(f"   map has more: {row['x']},{row['y']} {row['file']} map {row['map']} new {row['ground']}")


if __name__ == "__main__":
    main()
