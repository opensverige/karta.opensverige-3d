"""Measure the test canvases: the map's own windows against the windows drawn from the noise fixed to the ground.

usage: python docs/forskning-5x/e1/markbrus/ground_measure.py [canvas ...]      (default: all four; run ground_blend.py first)

Reads   data/<canvas>/: the windows of both versions, the colour crops, and what ground_blend.py wrote. CPU only.
Writes  matning-markbrus.json beside this script, data/<canvas>/classes.png (water blue, trees and grass green, the rest grey)
        and data/<canvas>/fill-change.png (where the fill comes or goes).

Per canvas and version ("map" = the windows in the map today, "ground" = drawn here):
1. Pairs of neighbouring windows, pair_job() of measure_baseline.py (through e1_measure.pair_arrays, which is checked
   against it): how much two windows differ on shared ground, and the edge energy of their cross-fade against their
   own in the middle of the ramp ("softnessMid"). Given for all pairs and for pairs whose shared strip is land.
2. Edge energy of the blend (before any fill, land only) against the windows' own edge energy on the same ground, in
   the middle 64 px where two windows meet, where four meet, and in the window middles (1.00 there by construction).
3. Per window against its colour crop, the measures of block_job(): edge correlation, flat share, invented and lost
   cells, colour shift. Once on the windows as drawn and once on the same footprints of the finished blend with fill.
4. Per noise shift: the edge energy of a window drawn here against the map's window on the same ground.
5. The water fill: how much of the canvas is fill in each version, and where it changes from one to the other.
6. Repetition: the blend minus its 9 x 9 box mean, correlated with itself moved 1024 px (the period of the noise fixed
   to the ground), 768 px (the map's window step, where today's windows repeat their noise) and other distances, on
   water, green (trees and grass) and the rest (houses, roads, rock) separately. Water "as shown" is the fill, whose
   own texture (blend_map.water_texture) repeats every 1024 px in both versions; only "before fill" says anything there.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.dirname(os.path.dirname(HERE))]
import ground_lib as gl  # noqa: E402
import measure_baseline as mb  # noqa: E402
from e1_measure import pair_arrays, window_rows  # noqa: E402

WIN, STEP, SIZE, OVER = gl.WIN, gl.STEP, gl.SIZE, gl.OVER
RAMP_MID = (96, 160)
LAGS = {
    "1024": [(1024, 0), (0, 1024)],
    "768": [(768, 0), (0, 768)],
    "other": [(640, 0), (0, 640), (896, 0), (0, 896), (1152, 0), (0, 1152), (1280, 0), (0, 1280)],
}


def energy(picture):
    return mb.grad(mb.luma(picture))


def box(plane, size):
    """Mean over a square around each pixel, as a row pass and a column pass."""
    t = torch.from_numpy(np.ascontiguousarray(plane, dtype=np.float32))[None, None]
    t = F.avg_pool2d(t, (1, size), 1, (0, size // 2), count_include_pad=False)
    return F.avg_pool2d(t, (size, 1), 1, (size // 2, 0), count_include_pad=False)[0, 0].numpy()


def grey(path):
    return np.asarray(Image.open(path).convert("L"), dtype=np.float32) / 255.0


def classes(models, alpha_map, alpha_ground):
    """0 water (fill in either version), 1 green (trees, bushes, grass), 2 the rest (houses, roads, rock, sand).
    Green is read from the redraw, whose greens are saturated (the colour image's wood is a dark grey-green):
    green at least as large as red and well over blue, in both versions, over half of a 33 px box (the shadows
    between tree crowns are not green, and sunlit crowns are yellow-green)."""
    green = np.ones(alpha_map.shape, dtype=bool)
    for model in models:
        c = model.astype(np.float32)
        green &= (c[..., 1] >= c[..., 0]) & (c[..., 1] > c[..., 2] + 25)
    kind = np.where(box(green, 33) > 0.5, 1, 2).astype(np.uint8)
    kind[np.maximum(alpha_map, alpha_ground) > 0.5] = 0
    return kind


def zones(canvas, windows, model, land):
    e_blend = energy(model)
    acc = np.zeros((SIZE, SIZE), dtype=np.float32)
    count = np.zeros((SIZE, SIZE), dtype=np.float32)
    have = set()
    for (x, y), picture in windows.items():
        rx, ry = x - canvas.x0, y - canvas.y0
        acc[ry : ry + WIN, rx : rx + WIN] += energy(picture)
        count[ry : ry + WIN, rx : rx + WIN] += 1
        have.add((rx // STEP, ry // STEP))
    lone = acc / np.maximum(count, 1)
    rows = []

    def add(kind, rect, needed):
        if not all(n in have for n in needed):
            return
        a, b, c, d = rect
        mask = land[b:d, a:c]
        if mask.mean() < 0.25:
            return
        rows.append({"kind": kind, "box": list(rect), "land": round(float(mask.mean()), 3), "againstOwn": float(e_blend[b:d, a:c][mask].sum() / lone[b:d, a:c][mask].sum())})

    for m in range(1, gl.COLS):
        a0, a1 = STEP * m + RAMP_MID[0], STEP * m + RAMP_MID[1]
        for k in range(gl.COLS):
            c0, c1 = STEP * k + OVER, STEP * k + OVER + 512
            add("two", (a0, c0, a1, c1), [(m - 1, k), (m, k)])
            add("two", (c0, a0, c1, a1), [(k, m - 1), (k, m)])
        for n in range(1, gl.ROWS):
            add("four", (a0, STEP * n + RAMP_MID[0], a1, STEP * n + RAMP_MID[1]), [(m - 1, n - 1), (m, n - 1), (m - 1, n), (m, n)])
    for c, r in sorted(have):
        add("middle", (STEP * c + OVER, STEP * r + OVER, STEP * c + OVER + 512, STEP * r + OVER + 512), [(c, r)])
    return rows, e_blend


def pairs(canvas, windows, land):
    rows = []
    for (x, y) in windows:
        rx, ry = x - canvas.x0, y - canvas.y0
        if (x + STEP, y) in windows:
            strip = land[ry + 256 : ry + 768, rx + STEP : rx + WIN]
            rows.append(pair_arrays(windows[(x, y)], windows[(x + STEP, y)]) | {"pair": f"{x},{y} | {x + STEP},{y}", "land": round(float(strip.mean()), 3)})
        if (x, y + STEP) in windows:
            top, bottom = (np.ascontiguousarray(windows[k].transpose(1, 0, 2)) for k in ((x, y), (x, y + STEP)))
            strip = land[ry + STEP : ry + WIN, rx + 256 : rx + 768]
            rows.append(pair_arrays(top, bottom) | {"pair": f"{x},{y} / {x},{y + STEP}", "land": round(float(strip.mean()), 3)})
    return rows


def repetition(picture, kind):
    """Correlation of the fine detail with itself at the lags, per class (both ends in the class)."""
    luma = mb.luma(picture)
    high = luma - box(luma, 9)
    out = {}
    for label, value in (("water", 0), ("green", 1), ("rest", 2)):
        mask = kind == value
        row = {}
        for name, lags in LAGS.items():
            found = []
            for dx, dy in lags:
                both = mask[: SIZE - dy, : SIZE - dx] & mask[dy:, dx:]
                if int(both.sum()) < 40000:
                    continue
                found.append(mb.corr(high[: SIZE - dy, : SIZE - dx][both], high[dy:, dx:][both]))
            row[name] = None if not found else round(float(np.mean(found)), 4)
            if name == "other" and found:
                row["otherLargest"] = round(float(np.max(np.abs(found))), 4)
        row["sharePx"] = round(float(mask.mean()), 3)
        out[label] = row
    return out


def summary(rows, keys):
    out = {}
    for key in keys:
        values = [r[key] for r in rows]
        out[key] = {"median": round(float(np.median(values)), 4), "mean": round(float(np.mean(values)), 4), "max": round(float(np.max(values)), 4)}
    return out


def mean(values, digits=4):
    values = list(values)
    return None if not values else round(float(np.mean(values)), digits)


def measure(canvas):
    colour = canvas.colour()
    alphas = {v: grey(os.path.join(canvas.dir, f"{v}-alpha.png")) for v in gl.VERSIONS}
    has_water = os.path.exists(os.path.join(canvas.dir, "doubt.png"))
    doubt = grey(os.path.join(canvas.dir, "doubt.png")) if has_water else np.zeros((SIZE, SIZE), dtype=np.float32)
    kind = classes([np.asarray(Image.open(os.path.join(canvas.dir, f"{v}-model.png")).convert("RGB")) for v in gl.VERSIONS], alphas["map"], alphas["ground"])
    palette = np.array([[0, 78, 111], [40, 140, 50], [170, 170, 170]], dtype=np.uint8)
    Image.fromarray(palette[kind], "RGB").resize((SIZE // 4, SIZE // 4), Image.Resampling.NEAREST).save(os.path.join(canvas.dir, "classes.png"))
    land = np.maximum(alphas["map"], alphas["ground"]) < 0.05
    windows = {v: canvas.load(v) for v in gl.VERSIONS}
    result = {
        "what": canvas.what,
        "northCanvasBox": list(canvas.box()),
        "windows": len(canvas.windows),
        "waterWindows": len(canvas.water_windows),
        "groundShare": {name: round(float((kind == value).mean()), 3) for name, value in (("water", 0), ("green", 1), ("rest", 2))},
    }
    blends = {}
    for version in gl.VERSIONS:
        model = np.asarray(Image.open(os.path.join(canvas.dir, f"{version}-model.png")).convert("RGB"))
        out = np.asarray(Image.open(os.path.join(canvas.dir, f"{version}-blend.png")).convert("RGB"))
        blends[version] = (model, out)
        pair_rows = pairs(canvas, windows[version], land)
        on_land = [r for r in pair_rows if r["land"] >= 0.9]
        zone_rows, e_blend = zones(canvas, windows[version], model, land)
        rel = {(x - canvas.x0, y - canvas.y0): picture for (x, y), picture in windows[version].items()}
        own = window_rows(rel, colour)
        after = window_rows({place: out[place[1] : place[1] + WIN, place[0] : place[0] + WIN] for place in rel}, colour)
        keys = ("edgeCorr", "flat8Middle", "invented", "lost", "colourShift", "energyRedraw")
        i0, i1 = gl.INNER
        inner_land = land[i0:i1, i0:i1]
        result[version] = {
            "pairs": len(pair_rows),
            "pairsOnLand": len(on_land),
            "softnessMid": mean(r["softnessMid"] for r in pair_rows),
            "softnessMidLand": mean(r["softnessMid"] for r in on_land),
            "softnessMidRange": [round(min(r["softnessMid"] for r in pair_rows), 4), round(max(r["softnessMid"] for r in pair_rows), 4)],
            "disagree": mean((r["disagree"] for r in pair_rows), 2),
            "disagreeLand": mean((r["disagree"] for r in on_land), 2),
            "disagreeWeightedLand": mean((r["disagreeWeighted"] for r in on_land), 2),
            "zoneTwo": mean(z["againstOwn"] for z in zone_rows if z["kind"] == "two"),
            "zoneFour": mean(z["againstOwn"] for z in zone_rows if z["kind"] == "four"),
            "middle": mean(z["againstOwn"] for z in zone_rows if z["kind"] == "middle"),
            "zonesCounted": {k: sum(z["kind"] == k for z in zone_rows) for k in ("two", "four", "middle")},
            "zoneTwoLowest": round(min((z["againstOwn"] for z in zone_rows if z["kind"] == "two"), default=0.0), 4),
            "edgeEnergyBlendInnerLand": round(float(e_blend[i0:i1, i0:i1][inner_land].mean()), 3),
            "flat8BlendInner": round(mb.flat_share(out[i0:i1, i0:i1], 8), 4),
            "fillShare": round(float(alphas[version].mean()), 4),
            "windowsAsDrawn": summary(own, keys),
            "footprintsAfterBlendAndFill": summary(after, keys),
            "inventedOver2pct": sum(r["invented"] > 0.02 for r in own),
            "lostOver2pct": sum(r["lost"] > 0.02 for r in own),
            "inventedOver2pctAfterFill": sum(r["invented"] > 0.02 for r in after),
            "lostOver2pctAfterFill": sum(r["lost"] > 0.02 for r in after),
            "repetitionBeforeFill": repetition(model, kind),
            "repetitionAsShown": repetition(out, kind),
            "pairRows": pair_rows,
            "zoneRows": zone_rows,
            "windowRows": own,
            "footprintRows": after,
        }
    result["edgeEnergyBlendGroundOverMap"] = round(result["ground"]["edgeEnergyBlendInnerLand"] / result["map"]["edgeEnergyBlendInnerLand"], 4)

    # 4. per window: drawn here against the map's window on the same ground
    per_window = []
    for (x, y) in canvas.windows:
        rx, ry = x - canvas.x0, y - canvas.y0
        mask = land[ry : ry + WIN, rx : rx + WIN]
        e_map, e_ground = energy(windows["map"][(x, y)]), energy(windows["ground"][(x, y)])
        sx, sy = canvas.shift(x, y)
        per_window.append(
            {
                "x": x,
                "y": y,
                "shift": [sx, sy],
                "land": round(float(mask.mean()), 3),
                "edgeEnergyOverMap": round(float(e_ground.mean() / e_map.mean()), 4),
                "edgeEnergyOverMapLand": round(float(e_ground[mask].sum() / e_map[mask].sum()), 4) if mask.mean() > 0.2 else None,
                "meanDifference": round(float(np.abs(windows["ground"][(x, y)] - windows["map"][(x, y)]).mean()), 2),
            }
        )
    result["perWindow"] = per_window

    # 5. the fill
    i0, i1 = gl.INNER
    a_map, a_ground = alphas["map"][i0:i1, i0:i1], alphas["ground"][i0:i1, i0:i1]
    in_doubt = doubt[i0:i1, i0:i1] > 0.5
    comes, goes = (a_ground - a_map) > 0.5, (a_map - a_ground) > 0.5
    changed = comes | goes
    paint = np.zeros((SIZE, SIZE, 3), dtype=np.uint8)
    paint[...] = (np.asarray(blends["map"][1], dtype=np.float32) * 0.45).astype(np.uint8)
    full_change = np.zeros((SIZE, SIZE), dtype=np.int8)
    full_change[i0:i1, i0:i1] = comes.astype(np.int8) - goes.astype(np.int8)
    paint[doubt > 0.5] = (paint[doubt > 0.5] * 0.5 + np.array([90, 90, 0])).astype(np.uint8)
    paint[full_change > 0] = (0, 255, 255)
    paint[full_change < 0] = (255, 60, 60)
    Image.fromarray(paint, "RGB").save(os.path.join(canvas.dir, "fill-change.png"))
    cells = changed.reshape((i1 - i0) // 64, 64, (i1 - i0) // 64, 64).sum(axis=(1, 3))
    order = np.argsort(cells.ravel())[::-1][:6]
    hot = [{"x": int(i0 + (k % cells.shape[1]) * 64 + 32), "y": int(i0 + (k // cells.shape[1]) * 64 + 32), "px": int(cells.ravel()[k])} for k in order if cells.ravel()[k] > 0]
    fill = {
        "fillShareMap": round(float(a_map.mean()), 5),
        "fillShareGround": round(float(a_ground.mean()), 5),
        "meanAbsChange": round(float(np.abs(a_map - a_ground).mean()), 6),
        "pxInDoubt": int(in_doubt.sum()),
        "shareInDoubt": round(float(in_doubt.mean()), 5),
        "pxFillComes": int(comes.sum()),
        "pxFillGoes": int(goes.sum()),
        "squareMetresChanged": round(float(changed.sum()) * 0.0625, 1),
        "changedShareOfDoubt": round(float(changed[in_doubt].mean()), 4) if in_doubt.any() else None,
        "changedOutsideDoubt": int((changed & ~in_doubt).sum()),
        "largestCells64px": hot,
    }
    if has_water:
        for version in gl.VERSIONS:
            vote = grey(os.path.join(canvas.dir, f"{version}-vote.png"))[i0:i1, i0:i1]
            fill[f"voteInDoubt{version.capitalize()}"] = round(float(vote[in_doubt].mean()), 4) if in_doubt.any() else None
            fill[f"voteUndecided{version.capitalize()}"] = round(float(((vote > 0.1) & (vote < 0.9))[in_doubt].mean()), 4) if in_doubt.any() else None
    result["fill"] = fill
    return result


def main():
    names = sys.argv[1:] or list(gl.CANVASES)
    path = os.path.join(HERE, "matning-markbrus.json")
    results = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    for canvas in gl.all_canvases(names):
        results[canvas.name] = measure(canvas)
        print(f"measured {canvas.name}", flush=True)
    # per noise shift over all canvases
    by_shift = {}
    for name in gl.CANVASES:
        for row in results.get(name, {}).get("perWindow", []):
            by_shift.setdefault(tuple(row["shift"]), []).append(row | {"canvas": name})
    shifts = {}
    for (sx, sy), rows in sorted(by_shift.items()):
        land_rows = [r["edgeEnergyOverMapLand"] for r in rows if r["edgeEnergyOverMapLand"] is not None]
        shifts[f"{sx},{sy}"] = {
            "windows": len(rows),
            "edgeEnergyOverMapLand": mean(land_rows),
            "lowest": round(min(land_rows), 4) if land_rows else None,
            "highest": round(max(land_rows), 4) if land_rows else None,
            "meanDifference": mean((r["meanDifference"] for r in rows), 2),
        }
    results["perShift"] = shifts
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=1)

    names = [n for n in gl.CANVASES if n in results]
    print(f"{'':34}" + "".join(f"{n + ' ' + v:>16}" for n in names for v in gl.VERSIONS))
    for key in ("softnessMid", "softnessMidLand", "disagreeLand", "disagreeWeightedLand", "zoneTwo", "zoneFour", "middle", "zoneTwoLowest", "flat8BlendInner", "fillShare", "inventedOver2pct", "lostOver2pct", "inventedOver2pctAfterFill", "lostOver2pctAfterFill"):
        print(f"{key:34}" + "".join(f"{str(results[n][v][key]):>16}" for n in names for v in gl.VERSIONS))
    for group in ("windowsAsDrawn", "footprintsAfterBlendAndFill"):
        for key, stat in (("edgeCorr", "median"), ("flat8Middle", "median"), ("invented", "mean"), ("invented", "max"), ("lost", "mean"), ("lost", "max"), ("colourShift", "median")):
            print(f"{group[:14] + ' ' + key + ' ' + stat:34}" + "".join(f"{results[n][v][group][key][stat]:>16}" for n in names for v in gl.VERSIONS))
    for group in ("repetitionBeforeFill", "repetitionAsShown"):
        for label in ("water", "green", "rest"):
            for lag in ("1024", "768", "other", "otherLargest"):
                print(f"{group[10:] + ' ' + label + ' ' + lag:34}" + "".join(f"{str(results[n][v][group][label].get(lag)):>16}" for n in names for v in gl.VERSIONS))
    print("blend edge energy, ground over map (inner, land):", {n: results[n]["edgeEnergyBlendGroundOverMap"] for n in names})
    print("fill:")
    for n in names:
        print(" ", n, json.dumps(results[n]["fill"]))
    print("per noise shift (edge energy of the window drawn here over the map's window, land):")
    for sy in (0, 16, 32, 48):
        print("  sy", f"{sy:>2}", "".join(f"{str(shifts.get(f'{sx},{sy}', {}).get('edgeEnergyOverMapLand')):>9}" for sx in (0, 16, 32, 48)), "   n", [shifts.get(f"{sx},{sy}", {}).get("windows") for sx in (0, 16, 32, 48)])
    print("  mean difference of the windows with shift 0,0 against the map's:", shifts.get("0,0", {}).get("meanDifference"))


if __name__ == "__main__":
    main()
