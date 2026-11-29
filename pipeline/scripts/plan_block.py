"""Put grid shots together into one block, find the open water, and list the redraw windows.

usage: python scripts/plan_block.py <name> <col> <row> <cols> <rows>

Reads   renderer/output/grid/shot_<c>_<r>-color.png and -height.png
Writes  diffusion/blocks/<name>/color.png      the colour canvas, shots side by side
        diffusion/blocks/<name>/height.png     metres above the ellipsoid, one grey level per metre
        diffusion/blocks/<name>/water.png      255 where the canvas is water
        diffusion/blocks/<name>/block.json     grid position, windows to draw, windows that are water
        diffusion/blocks/<name>/plan-preview.jpg

Water is what is dark blue in the colour canvas, lies at the water level, and is part of a body
at least 40 m across. A window that is almost all water is not sent to the model: on such
windows the model paints forests and streets. Those windows are filled with a water colour when
the block is blended.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

Image.MAX_IMAGE_PIXELS = None

ROOT = os.environ.get("SIMCITY_ROOT", r"C:\Users\<user>\Documents\SimCIty-AIkarta")
SHOT = 2048
MPP = 0.25
WIN = 1024
STEP = 768
WATER_WINDOW_SHARE = 0.92  # at or above this share of water a window is not drawn
MASK_SCALE = 8  # the mask is worked out at 1/8 size: one cell is 2 m


def origins(length):
    points = list(range(0, max(length - WIN, 0) + 1, STEP))
    last = max(length - WIN, 0)
    if points[-1] != last:
        points.append(last)
    return points


def pool(mask, size, grow):
    plane = mask.float()[None, None]
    pad = size // 2
    if grow:
        return F.max_pool2d(plane, size, stride=1, padding=pad)[0, 0] > 0.5
    return (-F.max_pool2d(-plane, size, stride=1, padding=pad))[0, 0] > 0.5


GROW_REACH = 150  # cells (300 m): how far from water found by colour the height rule below looks for its level
# Set by the caller for a grid with "tealSea" (scripts/mapgrid.py; Malmö): teal that is not smooth is then
# sea like any other, not crops. Off Malmö the sea is teal and rippled; its fields lie 8 m higher.
TEAL_IS_SEA = False
SMOOTH_ROUGH = 1.2  # grey levels per cell (2 m): under this a low cell is smooth enough to be water of any colour
FAR_REACH = 600  # cells (1.2 km): how far the open-sea rule of grow_by_height looks
FAR_SHARE = 0.3  # of the ground within FAR_REACH must be water found already for a cell to lie in open sea
GLINT_SEA = 5000  # cells of low water (2 ha) within FAR_REACH for a pale cell at the sea's height to be glint


def box_sum(plane, reach):
    """Sum of a 2D array over the square of 2 * reach + 1 cells around every cell (clipped at the sides)."""
    total = np.cumsum(np.cumsum(np.pad(plane.astype(np.float64), ((1, 0), (1, 0))), axis=0), axis=1)
    h, w = plane.shape
    y0, y1 = np.clip(np.arange(h) - reach, 0, h), np.clip(np.arange(h) + reach + 1, 0, h)
    x0, x1 = np.clip(np.arange(w) - reach, 0, w), np.clip(np.arange(w) + reach + 1, 0, w)
    return total[y1][:, x1] - total[y0][:, x1] - total[y1][:, x0] + total[y0][:, x0]


def grow_by_height(water, rgb, low, top=None, parts=None):
    """Water of any colour beside water already found (added 13 Nov for Gothenburg, where the sea is dark
    blue, grey-green or white from sun glint, and the river grey).

    Around every cell the level of the water is the most common height of the water cells within
    GROW_REACH. A cell at or up to 3 m under that level is water unless it is green (low meadows:
    more green than blue by 18 and than red by 6) or brown and not pale (reed beds and mud at the
    water's level, and shallows with the bottom showing: more red than blue by 10, mean under 135).
    Grey water and the white-grey of sun glint are neither.
    A cell 1 m over it is water only when it is bluish and dark: the sea's surface wanders a metre,
    and quays lie a metre over the water but are pale grey.
    top: water higher than this many metres (a lake, or a blue roof or a dark field taken for one) is
    left as it is and nothing grows from it.

    Open sea (with `top` only, added 13 Nov 03:20): the middle of a sun glint strip a kilometre wide lies
    further than GROW_REACH from any water found, and far out in the south-west the sea is nearly black and
    stands anywhere between 10 and 28 m in Google's model. Where at least FAR_SHARE of the ground within
    FAR_REACH is water found already, a cell is water when it is neither green, brown nor teal and no
    higher than a metre over the height under which 90 % of that water lies. No lower limit there: nothing
    in open sea is land for lying too low. Beside a river through a town the share is far under 30 %, so
    pits and ramps below the water's level stay land.
    """
    if int(water.sum()) < 200:
        return water
    high = np.rint(low).astype(np.int16)
    values = high[water]
    best = np.zeros(high.shape, dtype=np.float64)
    level = np.zeros(high.shape, dtype=np.int16)
    # a height with fewer than 50 water cells can never be a known level (see `known`), so it is not tried
    for value in np.flatnonzero(np.bincount(values.astype(np.int64)) >= 50):
        if top is not None and value > top:
            continue
        near = box_sum(water & (high == value), GROW_REACH)
        better = near > best
        level[better] = value
        best[better] = near[better]
    known = best >= 50
    red, green, blue = rgb[..., 0].astype(np.float32), rgb[..., 1].astype(np.float32), rgb[..., 2].astype(np.float32)
    is_green = (green - blue > 18) & (green > red + 6)
    is_brown = (red - blue > 10) & ((red + green + blue) / 3 < 135)
    is_teal = (green - red > 19) & (blue - green < 12)  # dark blue-green crops, see sea_cells()
    # Since 08:20 on 13 Nov, after the first blended map: a pale grey meadow at the river's height by Nordre
    # älv (102, 104, 98) had come in, and the river's own green water there (65, 86, 78) had been left out
    # as teal. Water that is not blue is dark (grey under 90) or the white of glint (over 140); what lies
    # between and is not bluish is ground. And teal counts as crops only where it is not smooth.
    grey = (red + green + blue) / 3
    tone = (grey < 90) | (blue > red + 8) | (grey > 140)
    not_crops = ~is_teal | smooth_cells(np.stack([red, green, blue], axis=2))
    if TEAL_IS_SEA:
        not_crops = np.ones(high.shape, dtype=bool)
    below = known & (high > 0) & (high <= level) & (high >= level - 3) & ~is_green & ~is_brown & not_crops & tone
    one_up = known & (high == level + 1) & (blue > red + 4) & ((red + green + blue) / 3 < 105)
    grown = water | below | one_up
    if top is None:
        return grown
    low_water = water & (high > 0) & (high <= top)
    total = box_sum(low_water, FAR_REACH)
    open_sea = total >= FAR_SHARE * box_sum(np.ones(high.shape, dtype=bool), FAR_REACH)
    sea_near = total >= GLINT_SEA  # for the glint rule below
    if not sea_near.any():
        return grown
    lies_under = np.zeros(high.shape, dtype=np.float64)
    envelope = np.zeros(high.shape, dtype=np.int16)
    found = np.zeros(high.shape, dtype=bool)
    for value in np.flatnonzero(np.bincount(high[low_water].astype(np.int64)) >= 50):
        lies_under += box_sum(low_water & (high == value), FAR_REACH)
        hit = ~found & (total > 0) & (lies_under >= 0.9 * total)
        envelope[hit] = value
        found |= hit
    colour = ~is_green & ~is_brown & not_crops
    far = open_sea & found & (high > 0) & (high <= envelope + 1) & colour
    # Sun glint among islands: the strip through the southern archipelago is over a kilometre wide and full
    # of islands, so less than FAR_SHARE of the ground around its middle is water found. Glint is pale
    # (grey over 140; quays a metre over the river read 114, the pits by the station 99). A pale cell at the
    # sea's height (up to a metre over the envelope, at most 3 m under it) is water when at least GLINT_SEA
    # cells of low water lie within FAR_REACH.
    glint = sea_near & found & (high > 0) & (high <= envelope + 1) & (high >= envelope - 3) & ((red + green + blue) / 3 > 140) & colour
    # ... and only what hangs together with a solid square of glint 80 m across. Pale concrete along a quay,
    # a metre over the river, passes the test cell by cell (seen in the first trial blend of the centre: the
    # fill lay on quay edges and on a car park in blocks); a strip of quay never holds such a square. From
    # the squares the glint is followed outwards through glint cells, so the last metres to an island's
    # shore come along.
    if glint.any():
        closed = pool(pool(torch.from_numpy(glint), 3, True), 3, False)
        body = pool(pool(closed, 41, False), 41, True) & closed
        if bool(body.any()):
            for _ in range(200):
                wider = pool(body, 9, True) & closed
                if int(wider.sum()) == int(body.sum()):
                    break
                body = wider
        glint = glint & body.numpy()
    if parts is not None:
        parts["glint"] = glint  # for the blend: where the mask is to be taken as it stands (blend_map.py)
    return grown | far | glint


def tidy_cells(water):
    """Close pinholes and keep bodies at least about 40 m across. Takes and gives a torch plane."""
    water = pool(pool(water, 3, True), 3, False)
    body = pool(pool(water, 21, False), 21, True)
    return water & pool(body, 9, True)


def smooth_cells(rgb):
    """Cells whose grey value changes less than SMOOTH_ROUGH to the next cell (rgb as float32, 1/8 size)."""
    down, across = np.gradient(rgb.mean(axis=2))
    return np.hypot(down, across) < SMOOTH_ROUGH


def calm_cells(rgb, low, top, smooth=None):
    """Smooth low water of any colour, in bodies: smooth, no higher than `top`, dark, and brown or grey
    rather than green (smooth meadows beside Nordre älv, shot -5,20, pale or dark green, are not water;
    green-grey sea is dark blue and needs no help here), where 80 % of the 100 m around is the same."""
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    if smooth is None:
        smooth = smooth_cells(rgb)
    calm = smooth & (low > 0) & (low <= top) & ((red + green + blue) / 3 < 115) & (green - blue <= 20) & (red >= green - 3)
    return calm & (box_sum(calm, 25) >= 0.8 * 51 * 51)


def sea_cells(rgb, low, dark_blue, top, lakes=True, parts=None):
    """Water for a grid whose sea is not one colour (Gothenburg, 13 Nov): returns the mask and its level.

    The sea, the river and the lagoons lie no higher than `top` metres in the grid's shots. Down there a
    cell is water when it is dark blue, or smooth in a smooth neighbourhood whatever its colour
    (Torslandaviken is 1.5 km of brown water with no blue in it; smooth = the grey value changes less
    than SMOOTH_ROUGH to the next cell, where ploughed fields read 3 or more; 80 % of the 100 m around
    must be smooth and low too). Then water of other colours at the level of that water is added
    (grow_by_height). Above `top` only a lake counts: dark blue at the most common height of the dark blue
    cells, as the old rule has it, and smooth. Dark blue-green fields and blue roofs a few metres over
    the river were water by the old rule alone (seen at shots -5,20 and 3,5); they are not smooth
    lakes and not low enough to be sea.
    lakes=False leaves the lakes out (the blend tests every lake on its own, diffusion/blend_map.py).
    """
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    smooth = smooth_cells(rgb)
    lowland = (low > 0) & (low <= top)
    calm_body = calm_cells(rgb, low, top, smooth)
    # Dark blue-green crops on the low fields beside Nordre älv (shots -4,20 and -5,20) pass the dark blue
    # test and lie as low as the river. They are teal: much more green than red, and hardly more blue than
    # green (62, 90, 95). The sea is either blue (40, 63, 91) or grey-green with little more green than
    # red (58, 74, 76). What is left of such a field is too sparse to survive tidy_cells().
    is_teal = (green - red > 19) & (blue - green < 12)
    # Far out at the west edge (shots -32,-13 to -32,-15) Google has no photographs of the sea, only a
    # coarse light blue (78, 98, 158), too light for the dark blue test: smooth, low and plainly blue.
    plain_blue = smooth & lowland & (blue > red + 30) & (blue > green + 20)
    # (Dark teal sea is smooth, the crops are not: the teal test is for cells that are not smooth.)
    if TEAL_IS_SEA:
        is_teal = np.zeros(low.shape, dtype=bool)
    sea = (dark_blue & lowland & (~is_teal | smooth)) | calm_body | plain_blue
    lake = np.zeros(low.shape, dtype=bool)
    values = low[dark_blue]
    level = None
    if values.size:
        level = float(np.bincount(values.round().astype(np.int64)).argmax())
        if level > top and lakes:
            # really blue, not teal: smooth dark blue-green crops at 40 m (shot -5,20) pass the dark blue test
            lake = dark_blue & smooth & (blue > green + 8) & (np.abs(low - level) <= 4.0)
    water = tidy_cells(torch.from_numpy(sea | lake)).numpy()
    if water.any() and (level is None or level > top):
        low_water = low[water & lowland]
        if low_water.size:
            level = float(np.bincount(low_water.round().astype(np.int64)).argmax())
    water = grow_by_height(water, rgb, low, top, parts)
    water = tidy_cells(torch.from_numpy(water)).numpy()
    if parts is not None and "glint" in parts:
        parts["glint"] = parts["glint"] & water
    if parts is not None:
        parts["calm"] = calm_body & water  # smooth water of any colour: a lagoon (blend_map.py)
    return water, level


def water_cells(rgb_small, height_small, grow=0):
    """Water as a boolean array at 1/8 size, from colour and height already at that size.
    grow: 0 for the rule as it has been (dark blue at the water's level), or the highest the sea stands in
    the shots of this grid in metres; then sea_cells() decides."""
    rgb = torch.from_numpy(np.ascontiguousarray(rgb_small, dtype=np.float32))
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    dark_blue = (blue > red + 6) & (blue > green - 4) & ((red + green + blue) / 3 < 95)
    low = np.asarray(height_small, dtype=np.float32)
    if grow:
        return sea_cells(rgb.numpy(), low, dark_blue.numpy(), float(grow))
    # the water level is the most common height among the dark blue cells
    values = low[dark_blue.numpy()]
    if values.size == 0:
        return np.zeros(low.shape, dtype=bool), None
    level = float(np.bincount(values.round().astype(np.int64)).argmax())
    at_level = torch.from_numpy(np.abs(low - level) <= 4.0)
    water = dark_blue & at_level
    water = pool(pool(water, 3, True), 3, False)  # close pinholes
    body = pool(pool(water, 21, False), 21, True)  # keep bodies at least about 40 m across
    water = water & pool(body, 9, True)
    return water.numpy(), level


def water_mask(color, height, grow=False):
    small = color.resize((color.width // MASK_SCALE, color.height // MASK_SCALE), Image.Resampling.BOX)
    low = height.resize((height.width // MASK_SCALE, height.height // MASK_SCALE), Image.Resampling.BOX)
    water, level = water_cells(np.asarray(small), np.asarray(low), grow)
    mask = Image.fromarray((water * 255).astype(np.uint8), "L")
    return mask.resize(color.size, Image.Resampling.NEAREST), level


def main():
    if len(sys.argv) != 6:
        raise SystemExit("usage: plan_block.py <name> <col> <row> <cols> <rows>")
    name = sys.argv[1]
    col, row, cols, rows = (int(value) for value in sys.argv[2:6])
    # SIMCITY_GRID_DIR points at the shots of another grid (renderer/output/grid-north)
    grid_dir = os.environ.get("SIMCITY_GRID_DIR") or os.path.join(ROOT, "renderer", "output", "grid")
    out_dir = os.path.join(ROOT, "diffusion", "blocks", name)
    os.makedirs(out_dir, exist_ok=True)
    width, height_px = cols * SHOT, rows * SHOT
    color = Image.new("RGB", (width, height_px))
    height = Image.new("L", (width, height_px))
    not_loaded = []
    for r in range(rows):
        for c in range(cols):
            shot = f"shot_{col + c}_{row + r}"
            meta = json.load(open(os.path.join(grid_dir, shot + ".json"), encoding="utf-8"))
            if not meta.get("loaded"):
                not_loaded.append(shot)
            # row grows up the picture, so the highest row is at the top of the canvas
            x, y = c * SHOT, (rows - 1 - r) * SHOT
            color.paste(Image.open(os.path.join(grid_dir, shot + "-color.png")).convert("RGB"), (x, y))
            height.paste(Image.open(os.path.join(grid_dir, shot + "-height.png")).convert("L"), (x, y))
    if not_loaded:
        raise SystemExit("shots with unfinished tiles: " + " ".join(not_loaded))
    color.save(os.path.join(out_dir, "color.png"))
    height.save(os.path.join(out_dir, "height.png"))
    mask, level = water_mask(color, height)
    mask.save(os.path.join(out_dir, "water.png"))
    water = np.asarray(mask, dtype=np.float32) / 255.0

    draw, skip = [], []
    for y in origins(height_px):
        for x in origins(width):
            share = float(water[y : y + WIN, x : x + WIN].mean())
            entry = {"x": x, "y": y, "water": round(share, 3)}
            (skip if share >= WATER_WINDOW_SHARE else draw).append(entry)
    size_m = SHOT * MPP
    block = {
        "name": name,
        "grid": "stockholm-grid-1",
        "col": col,
        "row": row,
        "cols": cols,
        "rows": rows,
        "width": width,
        "height": height_px,
        "metersPerPixel": MPP,
        "imagePlaneMeters": {
            "xMin": col * size_m,
            "xMax": (col + cols) * size_m,
            "yMin": row * size_m,
            "yMax": (row + rows) * size_m,
        },
        "window": WIN,
        "step": STEP,
        "waterLevelMeters": level,
        "waterShare": round(float(water.mean()), 4),
        "waterWindowShare": WATER_WINDOW_SHARE,
        "windows": draw,
        "waterWindows": skip,
    }
    with open(os.path.join(out_dir, "block.json"), "w", encoding="utf-8") as handle:
        json.dump(block, handle, indent=1)

    # preview: colour canvas with the water mask tinted and the skipped windows outlined
    scale = 2048 / width
    preview = color.resize((2048, int(height_px * scale)), Image.Resampling.BOX)
    tint = Image.new("RGB", preview.size, (255, 0, 200))
    alpha = mask.resize(preview.size, Image.Resampling.BOX).point(lambda value: int(value * 0.35))
    preview = Image.composite(tint, preview, alpha)
    from PIL import ImageDraw

    pen = ImageDraw.Draw(preview)
    for entry in skip:
        x0, y0 = entry["x"] * scale, entry["y"] * scale
        pen.rectangle((x0 + 3, y0 + 3, x0 + WIN * scale - 3, y0 + WIN * scale - 3), outline=(255, 255, 0), width=3)
    preview.save(os.path.join(out_dir, "plan-preview.jpg"), quality=86)
    print(
        f"block {name} {width}x{height_px} water level {level} m water share {block['waterShare']:.3f} "
        f"windows to draw {len(draw)} water windows {len(skip)}"
    )


if __name__ == "__main__":
    main()
