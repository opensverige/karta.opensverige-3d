"""E1: measure the canvases with the measures of measure_baseline.py and put them side by side.

usage: python docs/forskning-5x/e1/e1_measure.py [--lone <run>] [--tag <text>] [run[@lone run] ...]      (default: baseline joint)

Reads   data/<folder>/w_<x>_<y>.png and canvas.png of each run, and the colour canvas. CPU only.
        --lone names the run whose windows are the "windows drawn alone" everything is held
        against (default: baseline); run@lone names them for one run. They must be drawn from the
        same noise as the run they are compared with, or the noise is measured and not the method
        (see e1_noise.py).
Writes  matning-e1.json, kantenergi-profil.png, and for the first two runs given par-full.jpg
        (both canvases at full size) and urklipp-skarvar.jpg (blend zones at twice the size);
        with --tag, "-<text>" is added to each of these names

What is measured, per run:
1. Per pair of neighbouring windows, pair_job() of measure_baseline.py as it stands (6 pairs side
   by side, and the same on the 6 pairs above each other): how much the two windows differ on the
   ground they share, and the edge energy of their cross-fade against their own in the middle of
   the ramp ("softnessMid", 0.84 on the map).
2. On the blended canvas, edge energy against the edge energy that windows drawn alone have ON THE
   SAME GROUND (the baseline run's windows; where several cover a pixel, their mean). Zones and
   window middles are different ground, so they are never compared directly: each is first
   divided by what a lone window gives there.
     zone of two   the middle 64 px of a 256 px overlap of grid A, along the 512 px where two windows meet
     zone of four  the middle 64 x 64 px where four windows of grid A meet
     middle        the 512 x 512 px one window of grid A has to itself in the blend
     B zone        the same middle 64 px for the overlaps of grid B (shifted 384 px), which lie
                   inside the window middles of grid A
   E1 passes when (zone of two) / (middle) is 0.98 or more.
   The same ratio in 32 px bands across the canvas is the profile: a seam shows as a dip.
3. Per window footprint against the colour image, the measures of block_job(): edge correlation,
   flat share (3 x 3 px within 8 levels), invented and lost cells, colour shift.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import e1_lib as lib  # noqa: E402
import measure_baseline as mb  # noqa: E402

WIN, STEP, SIZE = lib.WIN, lib.STEP, lib.SIZE
OVER = WIN - STEP  # 256
SEAMS = [STEP * k for k in range(1, lib.COLS)]  # where an overlap of grid A starts: 768, 1536
MIDS = [(STEP * k + OVER, STEP * k + OVER + 512) for k in range(lib.COLS)]  # one window alone: 256-768, ...
B_FIRST = STEP // 2
B_SEAMS = [B_FIRST + STEP * k for k in range(1, lib.COLS - 1)]  # 1152
B_MIDS = [(B_FIRST + STEP * k + OVER, B_FIRST + STEP * k + OVER + 512) for k in range(lib.COLS - 1)]  # 640-1152, 1408-1920
RAMP_MID = (96, 160)  # the middle of the ramp, as in pair_job()
INNER = (B_FIRST + OVER, SIZE - B_FIRST - OVER)  # 640-1920: what grid B covers at full weight
BAND = 32


def pair_arrays(a_window, b_window):
    """pair_job() of measure_baseline.py on two arrays (left and right window)."""
    a = a_window[256:768, STEP:WIN]
    b = b_window[256:768, 0:OVER]
    ramp = np.linspace(0.0, 1.0, OVER, dtype=np.float32)[None, :, None]
    mix = a * (1 - ramp) + b * ramp
    centre = a_window[256:768, 384:640]
    ea, eb, em, ec = (float(mb.grad(mb.luma(v)).mean()) for v in (a, b, mix, centre))
    mid = slice(*RAMP_MID)
    return {
        "disagree": float(np.abs(a - b).mean()),
        "softness": em / max((ea + eb) / 2, 1e-6),
        "softnessMid": float(mb.grad(mb.luma(mix))[:, mid].mean()) / max(float((mb.grad(mb.luma(a))[:, mid].mean() + mb.grad(mb.luma(b))[:, mid].mean()) / 2), 1e-6),
        "edgeVsCentre": ((ea + eb) / 2) / max(ec, 1e-6),
        "flat4Single": (mb.flat_share(a.astype(np.uint8), 4) + mb.flat_share(b.astype(np.uint8), 4)) / 2,
        "flat4Mix": mb.flat_share(np.rint(mix).astype(np.uint8), 4),
        # the same difference where it counts: weighted by the share the lesser window has in the blend
        "disagreeWeighted": float((np.abs(a - b).mean(axis=(0, 2)) * np.minimum(ramp, 1 - ramp)[0, :, 0]).sum() / np.minimum(ramp, 1 - ramp).sum()),
    }


def pairs_of(folder, windows):
    rows = []
    for x, y in lib.ORIGINS:
        if (x + STEP, y) in windows:
            row = pair_arrays(windows[(x, y)], windows[(x + STEP, y)])
            # the same pair through measure_baseline.py itself, from the files
            ref = mb.pair_job((os.path.join(folder, f"w_{x}_{y}.png"), os.path.join(folder, f"w_{x + STEP}_{y}.png")))
            for key in ref:
                if key in row and abs(row[key] - ref[key]) > 1e-4:
                    raise SystemExit(f"pair_arrays differs from pair_job on {key}: {row[key]} {ref[key]}")
            rows.append(row | {"pair": f"{x},{y} | {x + STEP},{y}"})
        if (x, y + STEP) in windows:
            top, bottom = (np.ascontiguousarray(windows[k].transpose(1, 0, 2)) for k in ((x, y), (x, y + STEP)))
            rows.append(pair_arrays(top, bottom) | {"pair": f"{x},{y} / {x},{y + STEP}"})
    return rows


def patches():
    """(kind, (x0, y0, x1, y1), inner): rectangles of the canvas. inner = inside what grid B covers at full weight."""
    out = []
    for s in SEAMS:
        m0, m1 = s + RAMP_MID[0], s + RAMP_MID[1]
        for k, (c0, c1) in enumerate(MIDS):
            out.append(("two", (m0, c0, m1, c1), k == 1))
            out.append(("two", (c0, m0, c1, m1), k == 1))
        for t in SEAMS:
            out.append(("four", (m0, t + RAMP_MID[0], m1, t + RAMP_MID[1]), True))
    for j, (y0, y1) in enumerate(MIDS):
        for i, (x0, x1) in enumerate(MIDS):
            out.append(("middle", (x0, y0, x1, y1), i == 1 and j == 1))
    for s in B_SEAMS:
        m0, m1 = s + RAMP_MID[0], s + RAMP_MID[1]
        for c0, c1 in B_MIDS:
            out.append(("bTwo", (m0, c0, m1, c1), True))
            out.append(("bTwo", (c0, m0, c1, m1), True))
        for t in B_SEAMS:
            out.append(("bFour", (m0, t + RAMP_MID[0], m1, t + RAMP_MID[1]), True))
    return out


def energy(image):
    return mb.grad(mb.luma(image))


def lone_map(windows):
    """Per pixel of the canvas, the edge energy of the windows drawn alone that cover it (their mean)."""
    acc = np.zeros((SIZE, SIZE), dtype=np.float32)
    count = np.zeros((SIZE, SIZE), dtype=np.float32)
    for (x, y), picture in windows.items():
        acc[y : y + WIN, x : x + WIN] += energy(picture)
        count[y : y + WIN, x : x + WIN] += 1
    return acc / count


def line_ratio(grey, position):
    """Is there a line along the column `position`? The step in grey from one column to the next,
    averaged down the canvas: the largest within 24 px of the position against the median within
    160 px. About 1.2 where nothing is drawn along the column (the largest of 48 against their median)."""
    steps = np.abs(np.diff(grey, axis=1)).mean(axis=0)
    return float(steps[position - 24 : position + 24].max() / np.median(steps[position - 160 : position + 160]))


def lines(canvas):
    """line_ratio at the places where a cut step changes from one window to the next: the middle of
    the overlaps of grid A (896, 1664) and of grid B (1280), upright and lying, and for comparison
    at columns with no such change (512, 2048)."""
    grey = mb.luma(canvas)
    out = {}
    for name, places in (("A", (896, 1664)), ("B", (1280,)), ("none", (512, 2048))):
        out[name] = round(float(np.mean([line_ratio(g, p) for p in places for g in (grey, grey.T)])), 3)
    return out


def window_rows(pictures, colour):
    """block_job() of measure_baseline.py for pictures of one window each, against their colour crops."""
    rows = []
    for (x, y), red in pictures.items():
        red = np.asarray(red, dtype=np.uint8)
        col = colour[y : y + WIN, x : x + WIN]
        lr, lc = mb.luma(red), mb.luma(col)
        gr, gc = mb.grad(lr), mb.grad(lc)
        cr, cc = mb.cells(gr), mb.cells(gc)
        small_r = lr.reshape(256, 4, 256, 4).mean(axis=(1, 3))
        small_c = lc.reshape(256, 4, 256, 4).mean(axis=(1, 3))
        tiny_r = red.reshape(16, 64, 16, 64, 3).mean(axis=(1, 3))
        tiny_c = col.reshape(16, 64, 16, 64, 3).mean(axis=(1, 3))
        rows.append(
            {
                "x": x,
                "y": y,
                "edgeCorr": mb.corr(mb.grad(small_r), mb.grad(small_c)),
                "invented": float(((cc < 2.0) & (cr > 6.0)).mean()),
                "lost": float(((cc > 6.0) & (cr < 2.0)).mean()),
                "colourShift": float(np.abs(tiny_r - tiny_c).mean()),
                "energyRedraw": float(gr.mean()),
                "energyColour": float(gc.mean()),
                "flat8Middle": mb.flat_share(red[256:768, 256:768], 8),
                "flat8Whole": mb.flat_share(red, 8),
                "flat8ColourMiddle": mb.flat_share(col[256:768, 256:768], 8),
            }
        )
    return rows


def median(rows, key):
    return round(float(np.median([r[key] for r in rows])), 4)


def mean(values):
    values = list(values)
    return round(float(np.mean(values)), 4) if values else None


def measure(name, folder, colour, lone):
    windows = lib.load_windows(folder)
    canvas = np.asarray(Image.open(os.path.join(folder, "canvas.png")).convert("RGB"))
    pair_rows = pairs_of(folder, windows)
    e_canvas, e_colour = energy(canvas), energy(colour)
    zones = []
    for kind, (x0, y0, x1, y1), inner in patches():
        here = float(e_canvas[y0:y1, x0:x1].mean())
        zones.append(
            {
                "kind": kind,
                "box": [x0, y0, x1, y1],
                "inner": inner,
                "againstLone": here / float(lone[y0:y1, x0:x1].mean()),
                "againstColour": here / float(e_colour[y0:y1, x0:x1].mean()),
                "flat8": mb.flat_share(canvas[y0:y1, x0:x1], 8),
            }
        )

    def share(kind, key="againstLone", inner=False):
        return mean(z[key] for z in zones if z["kind"] == kind and (z["inner"] or not inner))

    def span(kind):
        values = [z["againstLone"] for z in zones if z["kind"] == kind]
        return [round(min(values), 4), round(max(values), 4)]

    # the profile across the canvas, over the rows (columns) that both grids cover at full weight
    i0, i1 = INNER
    across = [float(e_canvas[i0:i1, x : x + BAND].mean() / lone[i0:i1, x : x + BAND].mean()) for x in range(0, SIZE, BAND)]
    down = [float(e_canvas[y : y + BAND, i0:i1].mean() / lone[y : y + BAND, i0:i1].mean()) for y in range(0, SIZE, BAND)]
    own = window_rows(windows, colour)
    cut = window_rows({(x, y): canvas[y : y + WIN, x : x + WIN] for x, y in lib.ORIGINS}, colour)
    small = lambda picture: mb.luma(picture).reshape(SIZE // 4, 4, SIZE // 4, 4).mean(axis=(1, 3))  # noqa: E731
    keys = ("edgeCorr", "flat8Middle", "flat8Whole", "invented", "lost", "colourShift", "energyRedraw")
    result = {
        "run": name,
        "pairs": len(pair_rows),
        "pairDisagree": mean(r["disagree"] for r in pair_rows),
        "pairDisagreeWeighted": mean(r["disagreeWeighted"] for r in pair_rows),
        "pairSoftnessMid": mean(r["softnessMid"] for r in pair_rows),
        "pairSoftnessMidRange": [round(min(r["softnessMid"] for r in pair_rows), 4), round(max(r["softnessMid"] for r in pair_rows), 4)],
        "pairEdgeVsCentre": mean(r["edgeVsCentre"] for r in pair_rows),
        "zoneTwoAgainstLone": share("two"),
        "zoneFourAgainstLone": share("four"),
        "middleAgainstLone": share("middle"),
        "bZoneTwoAgainstLone": share("bTwo"),
        "bZoneFourAgainstLone": share("bFour"),
        "zoneTwoOverMiddle": round(share("two") / share("middle"), 4),
        "zoneFourOverMiddle": round(share("four") / share("middle"), 4),
        "innerZoneTwoOverMiddle": round(share("two", inner=True) / share("middle", inner=True), 4),
        "zoneTwoRange": span("two"),
        "middleRange": span("middle"),
        "canvasAgainstLone": round(float(e_canvas.mean() / lone.mean()), 4),
        "innerAgainstLone": round(float(e_canvas[i0:i1, i0:i1].mean() / lone[i0:i1, i0:i1].mean()), 4),
        "p99AgainstLone": round(float(np.percentile(e_canvas, 99) / np.percentile(lone, 99)), 4),
        "p50AgainstLone": round(float(np.percentile(e_canvas, 50) / np.percentile(lone, 50)), 4),
        "flat8ZoneTwo": share("two", "flat8"),
        "flat8Middle": share("middle", "flat8"),
        "flat8Canvas": round(mb.flat_share(canvas, 8), 4),
        "flat8ColourCanvas": round(mb.flat_share(colour, 8), 4),
        "edgeCorrCanvas": round(mb.corr(mb.grad(small(canvas)), mb.grad(small(colour))), 4),
        "edgeEnergyCanvas": round(float(e_canvas.mean()), 3),
        "edgeEnergyColour": round(float(e_colour.mean()), 3),
        "lines": lines(canvas),
        "linesColour": lines(colour),
        "windowsAlone": {k: median(own, k) for k in keys},
        "footprintsInCanvas": {k: median(cut, k) for k in keys},
        "profileAcross": [round(v, 4) for v in across],
        "profileDown": [round(v, 4) for v in down],
        "pairRows": pair_rows,
        "zones": zones,
        "windowRows": own,
    }
    run_file = os.path.join(folder, "run.json")
    if os.path.exists(run_file):
        run = json.load(open(run_file, encoding="utf-8"))
        result["run.json"] = {k: run[k] for k in ("schedule", "calls", "secondsTotal", "secondsPerWindow", "secondsPerWindowAfterFirst", "secondsPerCallMedian", "peakGB") if k in run}
    return result, canvas


def label(draw, x, y, text, font):
    box = draw.textbbox((x, y), text, font=font)
    draw.rectangle((box[0] - 8, box[1] - 6, box[2] + 8, box[3] + 6), fill=(255, 255, 255))
    draw.text((x, y), text, fill=(0, 0, 0), font=font)


def profile_chart(results, names, file_name):
    """Edge energy against windows drawn alone, in 32 px bands from left to right over the canvas."""
    colours = [(200, 60, 40), (30, 110, 200), (40, 150, 70), (150, 90, 180), (120, 120, 120), (220, 150, 30)]
    rows_of_names = (len(names) + 1) // 2
    width, left, top, bottom = 1500, 90, 30 + 30 * rows_of_names, 90
    height = top + 470 + bottom
    lo, hi = 0.5, 1.15
    page = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(page)
    font = ImageFont.truetype("arial.ttf", 20)
    px = lambda x: left + (width - left - 30) * x / SIZE  # noqa: E731
    py = lambda v: top + (height - top - bottom) * (hi - v) / (hi - lo)  # noqa: E731
    for s in SEAMS:  # the blend zones of grid A
        draw.rectangle((px(s), top, px(s + OVER), height - bottom), fill=(238, 238, 238))
    for v in (0.6, 0.7, 0.8, 0.9, 1.0, 1.1):
        draw.line((left, py(v), width - 30, py(v)), fill=(205, 205, 205) if v != 1.0 else (90, 90, 90))
        draw.text((left - 50, py(v) - 11), f"{v:.1f}".replace(".", ","), fill=(0, 0, 0), font=font)
    for x in range(0, SIZE + 1, 256):
        draw.text((px(x) - 18, height - bottom + 8), str(x), fill=(0, 0, 0), font=font)
    for index, name in enumerate(names):
        values = results[name]["profileAcross"]
        points = [(px(i * BAND + BAND / 2), py(min(max(v, lo), hi))) for i, v in enumerate(values)]
        draw.line(points, fill=colours[index % len(colours)], width=3)
        lx, ly = left + 20 + (index % 2) * 680, 22 + (index // 2) * 30
        draw.line((lx, ly, lx + 40, ly), fill=colours[index % len(colours)], width=4)
        draw.text((lx + 48, ly - 12), LABELS.get(name, name), fill=(0, 0, 0), font=font)
    draw.text((left, height - 44), "px från dukens vänsterkant. Grå band: där två fönster tonas ihop. 1,0 = samma kantenergi som fönster ritade för sig från samma brus.", fill=(0, 0, 0), font=font)
    page.save(os.path.join(HERE, file_name))


LABELS = {
    "baseline": "som kartan ritas nu",
    "baseline-canvas-noise": "som nu, nytt brus fast i marken",
    "baseline-tiled-noise": "som nu, receptets brus fast i marken",
    "joint-tiled": "gemensam latent, receptets brus",
    "joint": "gemensam latent, nytt brus",
    "joint-alternate": "gemensam latent, växelvis rutnät",
    "joint-a": "gemensam latent, bara rutnät A",
    "joint-cut": "gemensam latent, ett fönster per pixel på slutet",
    "joint-allcut": "gemensam latent, ett fönster per pixel",
}


def sheets(colour, now, new, names, tag=""):
    font = ImageFont.truetype("arial.ttf", 40)
    gap = 32
    page = Image.new("RGB", (2 * SIZE + gap, SIZE), (255, 255, 255))
    page.paste(Image.fromarray(now), (0, 0))
    page.paste(Image.fromarray(new), (SIZE + gap, 0))
    draw = ImageDraw.Draw(page)
    label(draw, 24, 20, names[0], font)
    label(draw, SIZE + gap + 24, 20, names[1], font)
    page.save(os.path.join(HERE, f"par-full{tag}.jpg"), quality=93, subsampling=0)
    # the blend zones at twice the size: two zones of two, one zone of four, and a window middle
    spots = [
        ("två fönster möts (lodrät skarv)", SEAMS[0] + OVER // 2, 1280),
        ("två fönster möts (vågrät skarv)", 1280, SEAMS[1] + OVER // 2),
        ("fyra fönster möts", SEAMS[1] + OVER // 2, SEAMS[0] + OVER // 2),
        ("mitt i ett fönster", 1280, 1280),
    ]
    side, zoom = 384, 2
    cell = side * zoom
    sheet = Image.new("RGB", (3 * cell + 2 * gap, len(spots) * (cell + gap) - gap), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    small_font = ImageFont.truetype("arial.ttf", 28)
    for row, (title, cx, cy) in enumerate(spots):
        box = (cx - side // 2, cy - side // 2, cx + side // 2, cy + side // 2)
        for col, (picture, text) in enumerate(((colour, "färgbilden"), (now, names[0]), (new, names[1]))):
            crop = Image.fromarray(picture).crop(box).resize((cell, cell), Image.Resampling.NEAREST)
            sheet.paste(crop, (col * (cell + gap), row * (cell + gap)))
            label(draw, col * (cell + gap) + 16, row * (cell + gap) + 12, f"{text}: {title}" if col == 0 else text, small_font)
    sheet.save(os.path.join(HERE, f"urklipp-skarvar{tag}.jpg"), quality=92)


def main():
    args = sys.argv[1:]
    tag, lone_name = "", "baseline"
    if "--tag" in args:  # goes into the names of the files written, so two comparisons can stand side by side
        tag = "-" + args.pop(args.index("--tag") + 1)
        args.remove("--tag")
    if "--lone" in args:  # the run whose windows are the "windows drawn alone" (default: baseline)
        lone_name = args.pop(args.index("--lone") + 1)
        args.remove("--lone")
    # a run can name its own lone windows as run@lone
    wanted = [(entry.split("@")[0], entry.split("@")[1] if "@" in entry else lone_name) for entry in (args or ["baseline", "joint"])]
    names = [name for name, _ in wanted]
    colour = np.asarray(lib.colour_canvas())
    lone_maps, results, canvases = {}, {}, {}
    for name, lone_of in wanted:
        if lone_of not in lone_maps:
            lone_maps[lone_of] = lone_map(lib.load_windows(os.path.join(lib.DATA, lone_of)))
        results[name], canvases[name] = measure(name, os.path.join(lib.DATA, name), colour, lone_maps[lone_of])
        results[name]["loneWindowsFrom"] = lone_of
    with open(os.path.join(HERE, f"matning-e1{tag}.json"), "w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=1)
    profile_chart(results, names, f"kantenergi-profil{tag}.png")
    if len(names) > 1:
        sheets(colour, canvases[names[0]], canvases[names[1]], tuple(LABELS.get(n, n) for n in names[:2]), tag)
    print("windows drawn alone: " + ", ".join(f"{name} against {lone_of}" for name, lone_of in wanted))
    rows = (
        "pairDisagree", "pairDisagreeWeighted", "pairSoftnessMid", "zoneTwoAgainstLone", "zoneFourAgainstLone", "middleAgainstLone",
        "bZoneTwoAgainstLone", "bZoneFourAgainstLone", "zoneTwoOverMiddle", "zoneFourOverMiddle", "innerZoneTwoOverMiddle",
        "canvasAgainstLone", "innerAgainstLone", "p50AgainstLone", "p99AgainstLone", "flat8Canvas", "flat8Middle", "flat8ZoneTwo", "edgeCorrCanvas",
    )
    print(f"{'':28}" + "".join(f"{n:>18}" for n in names))
    for key in rows:
        print(f"{key:28}" + "".join(f"{results[n][key]:>18}" for n in names))
    for key in ("edgeCorr", "flat8Middle", "invented", "lost", "colourShift"):
        print(f"{'windows alone ' + key:28}" + "".join(f"{results[n]['windowsAlone'][key]:>18}" for n in names))
    for key in ("A", "B", "none"):
        print(f"{'line at cuts of ' + key:28}" + "".join(f"{results[n]['lines'][key]:>18}" for n in names))
    print(f"{'the same in the colour image':28}", results[names[0]]["linesColour"])
    for key in ("calls", "secondsPerWindow", "secondsPerCallMedian", "peakGB"):
        print(f"{key:28}" + "".join(f"{str(results[n].get('run.json', {}).get(key, '')):>18}" for n in names))


if __name__ == "__main__":
    main()
