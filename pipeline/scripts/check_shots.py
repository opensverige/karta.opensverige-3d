"""Check the grid shots of a map before any window is drawn from them. Read-only on the shots.

usage: python scripts/check_shots.py <shots json> [--sheet] [--out <report.json>]

Reads   the shot list (it names its grid, and with it the folder of the shots: scripts/mapgrid.py)
        and every shot of the list that has its .json, so it can run while shots are still rendered
Writes  renderer/output/shot-check-<grid folder>.json   one record per rendered shot, worst first
        renderer/output/shot-check-<grid folder>.jpg    with --sheet: the flagged shots, bad cells marked

Why: a shot whose 3D tiles had not finished loading shows large blurred shards where streets and
houses should be, and the model then invents what it cannot see. On the first map 3 of 898 shots
were like that; it was found after the redraw, and 30 windows were drawn again (E0, 11 Nov).
The renderer's own "loaded" flag was true for all three.

A shot is flagged when
- its .json says the tiles were not loaded, or a file is missing, unreadable or not 2048 px;
- smooth ground: cells of 64 px (16 m) with almost no fine detail that are not water fill a
  3 x 3 block somewhere, or more than 3% of the shot. On the first map the three unloaded shots
  read 10%, 36% and 52% with blocks of 16 to 225 cells; the best of the other 894 read 1.5% and
  none had a block;
- its height picture is one single value while the colour picture is not all water;
- a border does not fit: the step from its last pixel column or row to the neighbour's first is
  far larger than the steps inside both shots (a shot from another camera or another grid).

ACCEPTED lists places that are flagged for a known reason and left as they are. They are printed
but do not count.

Exit code: 0 every listed shot is rendered and none is flagged, 1 shots are flagged,
2 none flagged but shots of the list are not rendered yet.
"""
from __future__ import annotations

import json
import os
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mapgrid import ROOT, SHOT, Layout  # noqa: E402

Image.MAX_IMAGE_PIXELS = None

CELL = 64
SMOOTH_BELOW = 1.6  # mean step between neighbouring pixels of a cell, in grey levels of 255
SMOOTH_SHARE = 0.03  # of the shot's cells
BORDER_RATIO = 4.0  # the step across a border against the steps beside it
BORDER_MIN = 8.0  # grey levels; below this a border is fine whatever the ratio

# places flagged for a known reason: (latitude, longitude, why)
ACCEPTED = [
    (59.330, 18.039, "a block on Kungsholmen that Google serves blurred; Gustaf 11 Nov: leave it as it is"),
]
ACCEPT_MARGIN = (0.0015, 0.003)  # degrees of latitude and longitude around a shot's box, about 150 m


def scan(job):
    grid_dir, col, row = job
    name = f"shot_{col}_{row}"
    record = {"shot": name, "col": col, "row": row, "problems": []}
    try:
        meta = json.load(open(os.path.join(grid_dir, name + ".json"), encoding="utf-8"))
        colour = np.asarray(Image.open(os.path.join(grid_dir, name + "-color.png")).convert("RGB"), dtype=np.float32)
        height = np.asarray(Image.open(os.path.join(grid_dir, name + "-height.png")).convert("L"))
    except Exception as error:  # a file that is missing or does not decode is a finding, not a crash
        record["problems"].append(f"cannot be read: {error}")
        return record, None
    record.update(loaded=bool(meta.get("loaded")), tiles=meta.get("tilesReady"), seconds=meta.get("loadSeconds"), bbox=meta.get("bbox"))
    if not record["loaded"]:
        record["problems"].append("tiles not loaded")
    if colour.shape[:2] != (SHOT, SHOT) or height.shape != (SHOT, SHOT):
        record["problems"].append(f"size {colour.shape[1]}x{colour.shape[0]}")
        return record, None
    grey = colour.mean(axis=2)
    step = np.pad(np.abs(grey[:, 1:] - grey[:, :-1]), ((0, 0), (0, 1)))
    n = SHOT // CELL
    busy = step.reshape(n, CELL, n, CELL).mean(axis=(1, 3))
    rgb = colour.reshape(n, CELL, n, CELL, 3).mean(axis=(1, 3))
    smooth = busy < SMOOTH_BELOW
    water = (rgb[..., 2] > rgb[..., 0] + 6) & (rgb[..., 2] > rgb[..., 1] - 4) & (rgb.mean(axis=2) < 95)
    bad = smooth & ~water
    # cells whose whole 3 x 3 neighbourhood is bad: the middle of a block
    padded = np.pad(bad, 1)
    core = np.ones_like(bad)
    for dy in range(3):
        for dx in range(3):
            core &= padded[dy : dy + n, dx : dx + n]
    record.update(
        smooth=round(float(smooth.mean()), 3),
        water=round(float(water.mean()), 3),
        smoothNotWater=round(float(bad.mean()), 4),
        blockCells=int(core.sum()),
    )
    if core.any() or bad.mean() > SMOOTH_SHARE:
        record["problems"].append("smooth ground")
        record["badCells"] = [[int(y), int(x)] for y, x in zip(*np.nonzero(bad))]
    if int(height.min()) == int(height.max()) and water.mean() < 0.98:
        record["problems"].append(f"height is {int(height.min())} everywhere")
    # the outer two lines on every side, for the borders
    edges = {
        "left": grey[:, :2].T.copy(),
        "right": grey[:, -2:].T[::-1].copy(),
        "top": grey[:2, :].copy(),
        "bottom": grey[-2:, :][::-1].copy(),
    }
    return record, edges


def border(a, b):
    """Step from one shot's outer line to its neighbour's, against the steps just inside both."""
    across = float(np.abs(a[0] - b[0]).mean())
    beside = (float(np.abs(a[0] - a[1]).mean()) + float(np.abs(b[0] - b[1]).mean())) / 2
    return across, beside


def accepted(record):
    box = record.get("bbox")
    if not box:
        return None
    for lat, lon, why in ACCEPTED:
        if box["south"] - ACCEPT_MARGIN[0] <= lat <= box["north"] + ACCEPT_MARGIN[0] and box["west"] - ACCEPT_MARGIN[1] <= lon <= box["east"] + ACCEPT_MARGIN[1]:
            return why
    return None


def sheet(grid_dir, records, path):
    size, columns = 640, 4
    rows = (len(records) + columns - 1) // columns
    page = Image.new("RGB", (columns * size, rows * (size + 28)), (20, 20, 20))
    pen = ImageDraw.Draw(page)
    scale = size / SHOT
    for index, record in enumerate(records):
        x0, y0 = (index % columns) * size, (index // columns) * (size + 28)
        try:
            thumb = Image.open(os.path.join(grid_dir, record["shot"] + "-color.png")).convert("RGB").resize((size, size), Image.Resampling.BOX)
        except Exception:
            thumb = Image.new("RGB", (size, size), (90, 0, 0))
        page.paste(thumb, (x0, y0 + 28))
        for cy, cx in record.get("badCells", []):
            px, py = x0 + cx * CELL * scale, y0 + 28 + cy * CELL * scale
            pen.rectangle((px + 4, py + 4, px + CELL * scale - 4, py + CELL * scale - 4), outline=(255, 40, 40))
        pen.text((x0 + 6, y0 + 8), f"{record['shot']}  {'; '.join(record['problems'])}"[:100], fill=(255, 255, 255))
    page.save(path, quality=88)


def main():
    args = [value for value in sys.argv[1:] if not value.startswith("--")]
    out = None
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
        args.remove(out)
    if len(args) != 1:
        raise SystemExit("usage: check_shots.py <shots json> [--sheet] [--out <report.json>]")
    layout = Layout(os.path.abspath(args[0]))
    grid_dir = layout.grid_dir
    folder = os.path.basename(grid_dir)
    out = out or os.path.join(ROOT, "renderer", "output", f"shot-check-{folder}.json")
    listed = sorted(layout.shots)
    rendered = [shot for shot in listed if os.path.exists(os.path.join(grid_dir, f"shot_{shot[0]}_{shot[1]}.json"))]
    records, edges = {}, {}
    with Pool(6) as pool:
        for record, edge in pool.imap_unordered(scan, [(grid_dir, col, row) for col, row in rendered], chunksize=8):
            records[(record["col"], record["row"])] = record
            if edge is not None:
                edges[(record["col"], record["row"])] = edge
    # borders: the shot to the right, and the shot below (rows grow up the picture)
    pairs, steps = 0, []
    for (col, row), mine in edges.items():
        for other, a, b in (((col + 1, row), "right", "left"), ((col, row - 1), "bottom", "top")):
            if other not in edges:
                continue
            pairs += 1
            across, beside = border(mine[a], edges[other][b])
            if across > BORDER_MIN and across > BORDER_RATIO * max(beside, 0.5):
                steps.append(((col, row), other, across, beside))
    # a border that does not fit is put on the shot that has another problem; on both when neither has
    faulty = {key for key, record in records.items() if record["problems"]}
    for one, two, across, beside in steps:
        for mine, other in ((one, two), (two, one)):
            if mine in faulty or other not in faulty:
                records[mine]["problems"].append(f"border to shot_{other[0]}_{other[1]} steps {across:.1f} against {beside:.1f} beside it")
    rows = sorted(records.values(), key=lambda record: (-len(record["problems"]), -record.get("smoothNotWater", 1.0)))
    flagged, known = [], []
    for record in rows:
        if not record["problems"]:
            continue
        why = accepted(record)
        if why and record["problems"] == ["smooth ground"]:
            record["accepted"] = why
            known.append(record)
        else:
            flagged.append(record)
    missing = len(listed) - len(rendered)
    report = {
        "shotsFile": os.path.abspath(args[0]),
        "grid": layout.grid,
        "gridDir": grid_dir,
        "listed": len(listed),
        "rendered": len(rendered),
        "notRenderedYet": missing,
        "bordersChecked": pairs,
        "flagged": [record["shot"] for record in flagged],
        "accepted": [record["shot"] for record in known],
        "shots": rows,
    }
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=1)
    print(f"{layout.grid}: listed {len(listed)}, rendered {len(rendered)}, not rendered yet {missing}, borders checked {pairs}")
    print(f"flagged {len(flagged)}, flagged for a known reason {len(known)}")
    for record in flagged:
        print(f"  {record['shot']}: {'; '.join(record['problems'])}"
              f" (smooth and not water {record.get('smoothNotWater', 0) * 100:.1f}%, block {record.get('blockCells', 0)} cells, tiles {record.get('tiles')})")
    for record in known:
        print(f"  {record['shot']}: known, {record['accepted']}")
    if flagged:
        # for renderer/render-shots.ts, with SIMCITY_GRID set to this grid and --out to this folder
        again = " ".join(f"{record['col']},{record['row']}" for record in flagged)
        report["renderAgain"] = again
        with open(out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=1)
        print(f'render again: --shots "{again}" --force')
    if "--sheet" in sys.argv and (flagged or known):
        path = out[: -len(".json")] + ".jpg"
        sheet(grid_dir, (flagged + known)[:24], path)
        print(f"sheet {path}")
    print(f"report {out}")
    if flagged:
        return 1
    return 2 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
