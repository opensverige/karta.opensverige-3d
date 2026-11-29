"""Measure the trial regions: the map's own windows against the windows drawn with run_block.py --ground-noise.

usage: python docs/forskning-5x/e1/regionprov/region_measure.py [norr] [forsta]      (after region_blend.py)

Reads   the trial folders (windows of both versions, color.png, what region_blend.py wrote). CPU only.
Writes  matning-regionprov.json beside this script, and in each trial folder classes.png (a quarter size: water blue,
        trees and grass green, the rest grey) and fill-change.png (where the fill comes or goes).

The measures are those of markbrus/ground_measure.py, for a region of 36 x 4 windows:
1. pair_job() of measure_baseline.py on every pair of neighbouring windows (softnessMid, difference).
2. Edge energy of the blend before fill, land only, against the windows' own on the same ground, in the middle
   64 px where two windows meet and where four meet. Given for all such places and split by the ground under them:
   green (trees and grass over 70 % of the land in the patch), built (under 30 %: houses, streets, quays, rails,
   yards), mixed.
3. Per window against its colour crop, block_job()'s measures: edge correlation, flat share, invented and lost
   cells. As drawn, and the same footprints of the finished blend with fill.
4. Per window, new against the map's: edge energy, mean difference, the noise shift. The windows with shift 0,0
   start from the map's own noise.
5. Candidates for "the new drawing is worse": a window whose invented or lost cells rise by 1 % of the window or
   more, whose edge correlation falls by 0.10 or more, or whose edge energy on land is under 0.85 of the map's. And
   the same the other way round (the map's window worse). region_sheets.py cuts them out to be looked at.
6. The fill: where it changes side, split by the shore it lies at (built: quays, piers, bridges; green).
7. Repetition one period away, as in the earlier test.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import region_lib as rl  # noqa: E402
import measure_baseline as mb  # noqa: E402
from e1_measure import pair_arrays, window_rows  # noqa: E402
from ground_measure import box, energy  # noqa: E402

WIN, STEP, OVER = rl.WIN, rl.STEP, rl.OVER
RAMP_MID = (96, 160)
LAGS = {"1024": [(1024, 0), (0, 1024)], "768": [(768, 0), (0, 768)], "other": [(640, 0), (0, 640), (896, 0), (0, 896), (1152, 0), (0, 1152), (1280, 0), (0, 1280)]}
KEYS = ("edgeCorr", "flat8Middle", "invented", "lost", "colourShift", "energyRedraw")


def grey(path):
    return np.asarray(Image.open(path).convert("L"), dtype=np.float32) / 255.0


def rgb(path):
    return np.asarray(Image.open(path).convert("RGB"))


def classes(models, alpha_map, alpha_ground):
    """0 water (fill in either version), 1 green, 2 the rest; as ground_measure.classes()."""
    green = np.ones(alpha_map.shape, dtype=bool)
    for model in models:
        green &= (model[..., 1].astype(np.int16) >= model[..., 0]) & (model[..., 1].astype(np.int16) > model[..., 2].astype(np.int16) + 25)
    kind = np.where(box(green, 33) > 0.5, 1, 2).astype(np.uint8)
    kind[np.maximum(alpha_map, alpha_ground) > 0.5] = 0
    return kind


def ground_of(kind, land, rect):
    a, b, c, d = rect
    part, mask = kind[b:d, a:c], land[b:d, a:c]
    if mask.sum() == 0:
        return "water"
    share = float((part[mask] == 1).mean())
    return "green" if share > 0.7 else "built" if share < 0.3 else "mixed"


def zones(trial, windows, model, land, kind):
    e_blend = energy(model)
    acc = np.zeros((trial.height, trial.width), dtype=np.float32)
    count = np.zeros((trial.height, trial.width), dtype=np.float32)
    have = set()
    for (x, y), picture in windows.items():
        rx, ry = x - trial.x0, y - trial.y0
        acc[ry : ry + WIN, rx : rx + WIN] += energy(picture)
        count[ry : ry + WIN, rx : rx + WIN] += 1
        have.add((rx // STEP, ry // STEP))
    lone = acc / np.maximum(count, 1)
    del acc, count
    rows = []

    def add(what, rect, needed):
        if not all(n in have for n in needed):
            return
        a, b, c, d = rect
        mask = land[b:d, a:c]
        if mask.mean() < 0.25:
            return
        rows.append({"kind": what, "box": list(rect), "land": round(float(mask.mean()), 3), "ground": ground_of(kind, land, rect), "againstOwn": float(e_blend[b:d, a:c][mask].sum() / lone[b:d, a:c][mask].sum())})

    for m in range(1, trial.cols):
        a0, a1 = STEP * m + RAMP_MID[0], STEP * m + RAMP_MID[1]
        for k in range(trial.rows):
            add("two", (a0, STEP * k + OVER, a1, STEP * k + OVER + 512), [(m - 1, k), (m, k)])
        for n in range(1, trial.rows):
            add("four", (a0, STEP * n + RAMP_MID[0], a1, STEP * n + RAMP_MID[1]), [(m - 1, n - 1), (m, n - 1), (m - 1, n), (m, n)])
    for n in range(1, trial.rows):
        b0, b1 = STEP * n + RAMP_MID[0], STEP * n + RAMP_MID[1]
        for k in range(trial.cols):
            add("two", (STEP * k + OVER, b0, STEP * k + OVER + 512, b1), [(k, n - 1), (k, n)])
    return rows, e_blend


def pairs(trial, windows, land, kind):
    rows = []
    for (x, y) in windows:
        rx, ry = x - trial.x0, y - trial.y0
        if (x + STEP, y) in windows:
            rect = (rx + STEP, ry + 256, rx + WIN, ry + 768)
            rows.append(pair_arrays(windows[(x, y)], windows[(x + STEP, y)]) | {"pair": f"{x},{y} | {x + STEP},{y}", "land": round(float(land[rect[1] : rect[3], rect[0] : rect[2]].mean()), 3), "ground": ground_of(kind, land, rect)})
        if (x, y + STEP) in windows:
            top, bottom = (np.ascontiguousarray(windows[k].transpose(1, 0, 2)) for k in ((x, y), (x, y + STEP)))
            rect = (rx + 256, ry + STEP, rx + 768, ry + WIN)
            rows.append(pair_arrays(top, bottom) | {"pair": f"{x},{y} / {x},{y + STEP}", "land": round(float(land[rect[1] : rect[3], rect[0] : rect[2]].mean()), 3), "ground": ground_of(kind, land, rect)})
    return rows


def repetition(picture, kind):
    luma = mb.luma(picture)
    high = luma - box(luma, 9)
    h, w = high.shape
    out = {}
    for label, value in (("water", 0), ("green", 1), ("rest", 2)):
        mask = kind == value
        row = {}
        for name, lags in LAGS.items():
            found = []
            for dx, dy in lags:
                both = mask[: h - dy, : w - dx] & mask[dy:, dx:]
                if int(both.sum()) < 40000:
                    continue
                found.append(mb.corr(high[: h - dy, : w - dx][both], high[dy:, dx:][both]))
            row[name] = None if not found else round(float(np.mean(found)), 4)
        row["sharePx"] = round(float(mask.mean()), 3)
        out[label] = row
    return out


def mean(values, digits=4):
    values = list(values)
    return None if not values else round(float(np.mean(values)), digits)


def by_ground(rows, key, what=None):
    out = {}
    for ground in ("all", "green", "built", "mixed"):
        values = [r[key] for r in rows if (what is None or r["kind"] == what) and (ground == "all" or r["ground"] == ground)]
        out[ground] = {"n": len(values), "mean": mean(values), "lowest": round(min(values), 4) if values else None}
    return out


def measure(trial):
    colour = np.asarray(trial.colour())
    alphas = {v: grey(os.path.join(trial.dir, f"{v}-alpha.png")) for v in rl.VERSIONS}
    doubt = grey(os.path.join(trial.dir, "doubt.png"))
    models = {v: rgb(os.path.join(trial.dir, f"{v}-model.png")) for v in rl.VERSIONS}
    kind = classes(list(models.values()), alphas["map"], alphas["ground"])
    palette = np.array([[0, 78, 111], [40, 140, 50], [170, 170, 170]], dtype=np.uint8)
    Image.fromarray(palette[kind], "RGB").resize((trial.width // 4, trial.height // 4), Image.Resampling.NEAREST).save(os.path.join(trial.dir, "classes.png"))
    land = np.maximum(alphas["map"], alphas["ground"]) < 0.05
    ix0, ix1, iy0, iy1 = OVER, trial.width - OVER, OVER, trial.height - OVER
    result = {
        "what": trial.what,
        "canvasBox": list(trial.box()),
        "windows": len(trial.windows),
        "waterWindows": len(trial.water_windows),
        "groundShare": {name: round(float((kind == value).mean()), 3) for name, value in (("water", 0), ("green", 1), ("rest", 2))},
    }
    per_version = {}
    for version in rl.VERSIONS:
        windows = trial.load(version)
        out = rgb(os.path.join(trial.dir, f"{version}-blend.png"))
        pair_rows = pairs(trial, windows, land, kind)
        on_land = [r for r in pair_rows if r["land"] >= 0.9]
        zone_rows, e_blend = zones(trial, windows, models[version], land, kind)
        rel = {(x - trial.x0, y - trial.y0): picture for (x, y), picture in windows.items()}
        own = window_rows(rel, colour)
        after = window_rows({place: out[place[1] : place[1] + WIN, place[0] : place[0] + WIN] for place in rel}, colour)
        per_version[version] = {"own": {(r["x"], r["y"]): r for r in own}, "after": {(r["x"], r["y"]): r for r in after}, "energy": {place: energy(picture) for place, picture in rel.items()}, "mean": {place: picture.mean(axis=(0, 1)) for place, picture in rel.items()}}
        inner_land = land[iy0:iy1, ix0:ix1]
        result[version] = {
            "pairs": len(pair_rows),
            "pairsOnLand": len(on_land),
            "softnessMidLand": by_ground([r | {"kind": "pair"} for r in on_land], "softnessMid"),
            "softnessMidRange": [round(min(r["softnessMid"] for r in on_land), 4), round(max(r["softnessMid"] for r in on_land), 4)],
            "disagreeLand": mean((r["disagree"] for r in on_land), 2),
            "disagreeWeightedLand": by_ground([r | {"kind": "pair"} for r in on_land], "disagreeWeighted"),
            "zoneTwo": by_ground(zone_rows, "againstOwn", "two"),
            "zoneFour": by_ground(zone_rows, "againstOwn", "four"),
            "edgeEnergyBlendInnerLand": round(float(e_blend[iy0:iy1, ix0:ix1][inner_land].mean()), 3),
            "flat8BlendInner": round(mb.flat_share(out[iy0:iy1, ix0:ix1], 8), 4),
            "fillShare": round(float(alphas[version][iy0:iy1, ix0:ix1].mean()), 5),
            "windowsAsDrawn": {k: {"median": round(float(np.median([r[k] for r in own])), 4), "mean": round(float(np.mean([r[k] for r in own])), 4), "max": round(float(np.max([r[k] for r in own])), 4)} for k in KEYS},
            "footprintsAfterBlendAndFill": {k: {"median": round(float(np.median([r[k] for r in after])), 4), "mean": round(float(np.mean([r[k] for r in after])), 4), "max": round(float(np.max([r[k] for r in after])), 4)} for k in KEYS},
            "inventedOver2pct": sum(r["invented"] > 0.02 for r in own),
            "lostOver2pct": sum(r["lost"] > 0.02 for r in own),
            "inventedOver2pctAfterFill": sum(r["invented"] > 0.02 for r in after),
            "lostOver2pctAfterFill": sum(r["lost"] > 0.02 for r in after),
            "repetitionBeforeFill": repetition(models[version], kind),
            "pairRows": pair_rows,
            "zoneRows": zone_rows,
        }
        del windows, out, e_blend
    result["edgeEnergyBlendGroundOverMap"] = round(result["ground"]["edgeEnergyBlendInnerLand"] / result["map"]["edgeEnergyBlendInnerLand"], 4)

    # 4 and 5: per window, new against the map's
    per_window, worse, better = [], [], []
    for (x, y) in trial.windows:
        place = (x - trial.x0, y - trial.y0)
        mask = land[place[1] : place[1] + WIN, place[0] : place[0] + WIN]
        e_map, e_new = per_version["map"]["energy"][place], per_version["ground"]["energy"][place]
        a, b = per_version["map"]["own"][place], per_version["ground"]["own"][place]
        fa, fb = per_version["map"]["after"][place], per_version["ground"]["after"][place]
        lx, ly = trial.windows[(x, y)]
        row = {
            "x": x, "y": y, "file": f"w_{lx}_{ly}.png", "shift": list(trial.shift(x, y)), "land": round(float(mask.mean()), 3),
            "edgeEnergyOverMapLand": round(float(e_new[mask].sum() / e_map[mask].sum()), 4) if mask.mean() > 0.2 else None,
            "meanDifference": None,
            "brightnessDifference": round(float(mb.luma(per_version["ground"]["mean"][place][None, None, :])[0, 0] - mb.luma(per_version["map"]["mean"][place][None, None, :])[0, 0]), 2),
            "edgeCorr": [round(a["edgeCorr"], 4), round(b["edgeCorr"], 4)],
            "invented": [round(a["invented"], 4), round(b["invented"], 4)],
            "lost": [round(a["lost"], 4), round(b["lost"], 4)],
            "inventedAfterFill": [round(fa["invented"], 4), round(fb["invented"], 4)],
            "lostAfterFill": [round(fa["lost"], 4), round(fb["lost"], 4)],
            "flat8Middle": [round(a["flat8Middle"], 4), round(b["flat8Middle"], 4)],
        }
        reasons, reverse = [], []
        for key in ("invented", "lost"):
            if row[key][1] - row[key][0] >= 0.01:
                reasons.append(f"{key} {row[key][0]:.3f} -> {row[key][1]:.3f}")
            if row[key][0] - row[key][1] >= 0.01:
                reverse.append(f"{key} {row[key][0]:.3f} -> {row[key][1]:.3f}")
        if row["edgeCorr"][1] <= row["edgeCorr"][0] - 0.10:
            reasons.append(f"edge correlation {row['edgeCorr'][0]:.2f} -> {row['edgeCorr'][1]:.2f}")
        if row["edgeCorr"][0] <= row["edgeCorr"][1] - 0.10:
            reverse.append(f"edge correlation {row['edgeCorr'][0]:.2f} -> {row['edgeCorr'][1]:.2f}")
        ratio = row["edgeEnergyOverMapLand"]
        if ratio is not None and ratio <= 0.85:
            reasons.append(f"edge energy {ratio:.2f} of the map's")
        if ratio is not None and ratio >= 1 / 0.85:
            reverse.append(f"edge energy {ratio:.2f} of the map's")
        if reasons:
            worse.append({"x": x, "y": y, "file": row["file"], "why": reasons})
        if reverse:
            better.append({"x": x, "y": y, "file": row["file"], "why": reverse})
        per_window.append(row)
    del per_version
    for row, (place, new), (_, old) in zip(per_window, trial.load("ground").items(), trial.load("map").items()):
        row["meanDifference"] = round(float(np.abs(new - old).mean()), 2)
    moved = [r for r in per_window if r["shift"] != [0, 0] and r["edgeEnergyOverMapLand"] is not None]
    by_shift = {}
    for r in moved:
        by_shift.setdefault(tuple(r["shift"]), []).append(r["edgeEnergyOverMapLand"])
    shift_means = [float(np.mean(v)) for v in by_shift.values()]
    within = float(np.sqrt(np.mean([np.var(v, ddof=1) for v in by_shift.values() if len(v) > 1])))
    result["perWindow"] = per_window
    result["shiftZero"] = [{"x": r["x"], "y": r["y"], "meanDifference": r["meanDifference"]} for r in per_window if r["shift"] == [0, 0]]
    result["meanDifferenceOthers"] = mean((r["meanDifference"] for r in per_window if r["shift"] != [0, 0]), 2)
    result["edgeEnergyOverMap"] = {
        "windows": len(moved),
        "mean": mean(r["edgeEnergyOverMapLand"] for r in moved),
        "std": round(float(np.std([r["edgeEnergyOverMapLand"] for r in moved])), 4),
        "lowest": min(r["edgeEnergyOverMapLand"] for r in moved),
        "highest": max(r["edgeEnergyOverMapLand"] for r in moved),
        "shiftMeans": {f"{k[0]},{k[1]}": round(float(np.mean(v)), 4) for k, v in sorted(by_shift.items())},
        "shiftMeansRange": [round(min(shift_means), 4), round(max(shift_means), 4)],
        "spreadOfShiftMeans": round(float(np.std(shift_means, ddof=1)), 4),
        "spreadExpectedWithNoEffect": round(within / float(np.sqrt(np.mean([len(v) for v in by_shift.values()]))), 4),
    }
    result["candidatesNewWorse"] = worse
    result["candidatesMapWorse"] = better

    # 6: the fill
    a_map, a_ground = alphas["map"][iy0:iy1, ix0:ix1], alphas["ground"][iy0:iy1, ix0:ix1]
    in_doubt = doubt[iy0:iy1, ix0:ix1] > 0.5
    comes, goes = (a_ground - a_map) > 0.5, (a_map - a_ground) > 0.5
    changed = comes | goes
    # the shore a pixel lies at: built when under 30 % of the land within 65 px is green
    green_near = box((kind == 1).astype(np.float32), 129)[iy0:iy1, ix0:ix1]
    land_near = box((kind != 0).astype(np.float32), 129)[iy0:iy1, ix0:ix1]
    built_shore = green_near < 0.3 * np.maximum(land_near, 1e-6)
    paint = (rgb(os.path.join(trial.dir, "map-blend.png")).astype(np.float32) * 0.45).astype(np.uint8)
    paint[doubt > 0.5] = (paint[doubt > 0.5] * 0.5 + np.array([90, 90, 0])).astype(np.uint8)
    full = np.zeros((trial.height, trial.width), dtype=np.int8)
    full[iy0:iy1, ix0:ix1] = comes.astype(np.int8) - goes.astype(np.int8)
    paint[full > 0] = (0, 255, 255)
    paint[full < 0] = (255, 60, 60)
    Image.fromarray(paint, "RGB").save(os.path.join(trial.dir, "fill-change.png"), compress_level=3)
    cells = changed.reshape((iy1 - iy0) // 64, 64, (ix1 - ix0) // 64, 64).sum(axis=(1, 3))
    order = np.argsort(cells.ravel())[::-1][:12]
    hot = [{"x": int(ix0 + (k % cells.shape[1]) * 64 + 32), "y": int(iy0 + (k // cells.shape[1]) * 64 + 32), "px": int(cells.ravel()[k])} for k in order if cells.ravel()[k] > 0]
    votes = {v: grey(os.path.join(trial.dir, f"{v}-vote.png"))[iy0:iy1, ix0:ix1] for v in rl.VERSIONS}

    def part(mask):
        zone = in_doubt & mask
        return {
            "pxInDoubt": int(zone.sum()),
            "pxFillComes": int((comes & mask).sum()),
            "pxFillGoes": int((goes & mask).sum()),
            "squareMetresChanged": round(float((changed & mask).sum()) * 0.0625, 1),
            "changedShareOfDoubt": round(float(changed[zone].mean()), 4) if zone.any() else None,
            "voteUndecidedMap": round(float(((votes["map"] > 0.1) & (votes["map"] < 0.9))[zone].mean()), 4) if zone.any() else None,
            "voteUndecidedGround": round(float(((votes["ground"] > 0.1) & (votes["ground"] < 0.9))[zone].mean()), 4) if zone.any() else None,
        }

    result["fill"] = {
        "fillShareMap": round(float(a_map.mean()), 5),
        "fillShareGround": round(float(a_ground.mean()), 5),
        "changedShareOfInner": round(float(changed.mean()), 6),
        "changedOutsideDoubt": int((changed & ~in_doubt).sum()),
        "all": part(np.ones(changed.shape, dtype=bool)),
        "builtShore": part(built_shore),
        "greenShore": part(~built_shore),
        "largestCells64px": hot,
    }
    return result


def main():
    names = sys.argv[1:] or list(rl.TRIALS)
    path = os.path.join(HERE, "matning-regionprov.json")
    results = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    for name in names:
        results[name] = measure(rl.Trial(name))
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(results, handle, indent=1)
        r = results[name]
        print(f"== {name}: {r['windows']} windows, ground {r['groundShare']}")
        for key in ("softnessMidLand", "disagreeWeightedLand", "zoneTwo", "zoneFour"):
            for ground in ("all", "green", "built", "mixed"):
                a, b = r["map"][key][ground], r["ground"][key][ground]
                print(f"  {key:22} {ground:6} n {a['n']:4}  map {a['mean']}  ground {b['mean']}  (lowest {a['lowest']} / {b['lowest']})")
        for key in ("pairsOnLand", "softnessMidRange", "disagreeLand", "edgeEnergyBlendInnerLand", "flat8BlendInner", "fillShare", "inventedOver2pct", "lostOver2pct", "inventedOver2pctAfterFill", "lostOver2pctAfterFill"):
            print(f"  {key:30} map {r['map'][key]}  ground {r['ground'][key]}")
        for group in ("windowsAsDrawn", "footprintsAfterBlendAndFill"):
            for key in ("edgeCorr", "flat8Middle", "invented", "lost"):
                print(f"  {group[:14]:14} {key:12} map {r['map'][group][key]}  ground {r['ground'][group][key]}")
        for label in ("water", "green", "rest"):
            print(f"  repetition {label:6} map {r['map']['repetitionBeforeFill'][label]}  ground {r['ground']['repetitionBeforeFill'][label]}")
        print("  blend edge energy, ground over map:", r["edgeEnergyBlendGroundOverMap"])
        print("  shift 0,0 windows:", r["shiftZero"], "others differ by", r["meanDifferenceOthers"])
        print("  edge energy over the map's:", {k: v for k, v in r["edgeEnergyOverMap"].items() if k != "shiftMeans"})
        print("  fill:", json.dumps({k: v for k, v in r["fill"].items() if k != "largestCells64px"}))
        print("  candidates, new worse:", len(r["candidatesNewWorse"]), "map worse:", len(r["candidatesMapWorse"]))
        for row in r["candidatesNewWorse"]:
            print("     new worse?", row["x"], row["y"], row["file"], "; ".join(row["why"]))
        for row in r["candidatesMapWorse"]:
            print("     map worse?", row["x"], row["y"], row["file"], "; ".join(row["why"]))


if __name__ == "__main__":
    main()
