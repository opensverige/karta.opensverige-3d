"""Blend the whole-city map and write it straight into a Deep Zoom pyramid. CPU only.

usage: python diffusion/blend_map.py <map name> <shots json> <out .dzi> [--allow-missing] [--mask-only] [--workers N]
                                     [--old-water] [--no-model-vote] [--only x0,y0,x1,y1]

Reads   the windows of the regions (diffusion/blocks/<map name>/region-*), for the first
        direction also those of the inner-city canvas (diffusion/blocks/innerstad/band-*), and
        the grid shots for the water mask. The shot list names its grid (scripts/mapgrid.py).
Writes  <out>.dzi and <out>_files/ (JPEG tiles, quality 90), and in diffusion/blocks/<map name>/:
        map-preview.jpg (1/16 size), water-small.png, deep-small.png, skipped-small.png,
        lakes.json, blend.json

The map is far too large for one picture in memory (about 6 gigapixels in its bounding box), so
it is blended in chunks of 4096 px, several at a time in worker processes, and each chunk is cut
into tiles at once. The lower levels are then made from the tiles of the level above.

Every pixel is one of: drawn by a window (blended, and open water gets the water fill); inside a
window that was left out because it is all water (water fill); or outside the map (background).

Water: the sea and Mälaren are the dark blue cells within 4 m of the most common dark blue height.
Lakes lie higher, each at its own height, so every other large flat dark blue body is tested on
its own: it is a lake when it is flat and nothing close around it lies lower (a dark roof has
lower ground around it). --mask-only stops after the mask and lakes.json, to check the lakes.

Since 11 Nov the water is handled in two more ways, both measured on 13 windows that day (E4 in
docs/run-log.md). --old-water turns both off and gives the tiles as they were before.
- The fill goes right up to the shore. Each chunk gets a water mask at full resolution from the
  grid shots: near the 1/8 mask, dark blue, and at the level of the water beside it. Before, the
  fill stopped 24 m out, and what the model drew on the water inside that band stayed.
- A window that is mostly water counts for little where another window covers the same ground.
  Such windows draw their strip of land in the wrong place; the neighbour with more land has it right.
- Since the evening of 11 Nov the fill to the shore asks the model where the grid shots cannot tell.
  Shaded ground at the water's level (a quay under trees, a promenade behind a house, a lawn, the
  beach under a wooded shore) is dark blue and at the level too, and the first version filled it.
  A shadow needs something that casts it, so only pixels with something tall close by are in doubt.
  Of those, smooth ones joined to the open water through smooth pixels are still water. The rest
  is filled where the model itself drew water and left as drawn where it drew land.
  --no-model-vote gives the fill of the morning of 11 Nov (everything that passes the test).

--only x0,y0,x1,y1 blends just the chunks that touch that canvas rectangle and writes their
top-level tiles, without the lower levels: a trial into a folder of its own.
"""
from __future__ import annotations

import io
import json
import math
import os
import sys
import time
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
from mapgrid import ROOT, SHOT, WIN, Layout, old_windows, region_blocks  # noqa: E402

Image.MAX_IMAGE_PIXELS = None

TILE = 256
CHUNK = 4096
MASK_SCALE = 8  # as scripts/plan_block.py; one mask cell is 2 m
PREVIEW_SCALE = 16
SHORE_PULL_BACK = 96  # px, 24 m
FEATHER = 24  # px
WATER_COLOUR = np.array([0.0, 78.0, 111.0], dtype=np.float32)
BACKGROUND = np.array([27.0, 33.0, 24.0], dtype=np.float32)  # the viewer's own background

# a lake that is not at sea level
LAKE_MIN_CELLS = 1500  # 6000 m2
LAKE_FLAT_SHARE = 0.7  # of its cells within 2 m of its own level (0.8 until Nacka: a lake there reads 0.77)
SEA_AROUND_SHARE = 0.9  # a dark blue body below sea level with this much sea around it is sea
SEA_BESIDE_SHARE = 0.4  # ... and one up to 8 m above it with this much, when no other ground around lies lower
LAKE_RING = 40  # cells, 80 m: the ground looked at around the body
LAKE_LOWER_SHARE = 0.05  # at most this much of that ground may lie 3 m or more below the body

# the fill to the shore: a water mask at full resolution, per chunk
FINE_MARGIN = 24  # px read around a chunk, so the mask is the same on both sides of a chunk border
FINE_LEVEL_SPAN = 3.0  # metres a water pixel may lie from the level of the water beside it
# where the shots cannot tell shaded ground from water (measured 11 Nov, docs/forskning-5x/norr/)
SMOOTH_BOX = 9  # px: water is smooth, 99% of sure water has a grey standard deviation under 2.9 over this box
SMOOTH_STD = 2.5  # grey levels of 255
SMOOTH_GROW = 9  # px smooth water may grow into pixels that pass the test (the last ones before a shore are never smooth)
TALL_ABOVE = 4.0  # metres over the water: too high to be water, a tree or a house
TALL_BOX = 65  # px, 16 m: something tall is close when more than TALL_SHARE of this box is tall
TALL_SHARE = 0.05
LEVEL_REACH = 6  # cells of the 1/8 map (48 px) the water level is carried onto the ground beside it
JOIN_STEP = 7  # px per round that smooth water is followed from the open water in under the tall things
JOIN_ROUNDS = 22  # 66 px, 16 m
VOTE_MARGIN = 120  # px read around a chunk: the following, the box, the closing and the feather
# a window with this share of water or more counts LIGHT_MIN where others cover the ground;
# the weight rises to full over LIGHT_SPAN below that
LIGHT_FROM = 0.95
LIGHT_SPAN = 0.25
LIGHT_MIN = 0.02
# a grid with "seaGrow": metres over the water's level that a pixel of any colour may lie and still be water
SEA_GROW_UP = float(os.environ.get("SIMCITY_SEA_GROW_UP", "0"))
GROW_FILL_ROUNDS = 60  # steps of 8 px (2 m) the fill is carried into the model's own water: 120 m (60 m until 08:20)
GROW_MARGIN = 512  # px read around a chunk for that: the reach (480 px) and the boxes at the rim

_state: dict = {}


def window_weight():
    edge = (WIN - 512) // 2
    ramp = np.linspace(0.0, 1.0, edge + 1, dtype=np.float32)[1:]
    line = np.ones(WIN, dtype=np.float32)
    line[:edge] = ramp
    line[-edge:] = ramp[::-1]
    return np.maximum(line[:, None] * line[None, :], 1e-3)[:, :, None]


def water_texture(height, width, x0, y0):
    ys = ((np.arange(height, dtype=np.int64) + y0) // 4)[:, None]
    xs = ((np.arange(width, dtype=np.int64) + x0) // 4)[None, :]
    mixed = (xs * 73856093) ^ (ys * 19349663)
    return ((mixed & 255).astype(np.float32) / 255.0 - 0.5) * 5.0


def shot_small(shot):
    col, row = shot
    cell = SHOT // MASK_SCALE
    grid_dir = _state["grid_dir"]
    colour = Image.open(os.path.join(grid_dir, f"shot_{col}_{row}-color.png")).convert("RGB").resize((cell, cell), Image.Resampling.BOX)
    height = Image.open(os.path.join(grid_dir, f"shot_{col}_{row}-height.png")).convert("L").resize((cell, cell), Image.Resampling.BOX)
    return col, row, colour.tobytes(), height.tobytes()


def small_maps(layout, pool):
    """Colour, height and shot coverage of the whole canvas at 1/8 size."""
    cell = SHOT // MASK_SCALE
    size = (layout.width // MASK_SCALE, layout.height // MASK_SCALE)
    colour = Image.new("RGB", size)
    height = Image.new("L", size)
    covered = Image.new("L", size, 0)
    block = Image.new("L", (cell, cell), 255)
    shots = [shot for shot in sorted(layout.shots) if os.path.exists(os.path.join(layout.grid_dir, f"shot_{shot[0]}_{shot[1]}.json"))]
    for col, row, colour_bytes, height_bytes in pool.imap_unordered(shot_small, shots, chunksize=8):
        x, y = layout.shot_origin(col, row)
        place = (x // MASK_SCALE, y // MASK_SCALE)
        colour.paste(Image.frombytes("RGB", (cell, cell), colour_bytes), place)
        height.paste(Image.frombytes("L", (cell, cell), height_bytes), place)
        covered.paste(block, place)
    return colour, height, covered


def spread(mask, size, grow):
    """Grow or shrink a boolean array by a square of the given size. Same result as one square
    max filter, done as a row pass and a column pass."""
    import torch
    import torch.nn.functional as F

    plane = torch.from_numpy(np.ascontiguousarray(mask)).float()[None, None]
    pad = size // 2
    if not grow:
        plane = -plane
    plane = F.max_pool2d(plane, (1, size), stride=1, padding=(0, pad))
    plane = F.max_pool2d(plane, (size, 1), stride=1, padding=(pad, 0))
    if not grow:
        plane = -plane
    return (plane[0, 0] > 0.5).numpy()


def box_mean(plane, size):
    """Mean over a square around each pixel, as a row pass and a column pass. Takes and gives a torch plane."""
    import torch.nn.functional as F

    plane = F.avg_pool2d(plane, (1, size), 1, (0, size // 2), count_include_pad=False)
    return F.avg_pool2d(plane, (size, 1), 1, (size // 2, 0), count_include_pad=False)


def local_std(grey, size):
    """Standard deviation of a float32 picture over a square around each pixel."""
    import torch

    plane = torch.from_numpy(np.ascontiguousarray(grey))[None, None]
    mean = box_mean(plane, size)
    return torch.sqrt(torch.clamp(box_mean(plane * plane, size) - mean * mean, min=0))[0, 0].numpy()


def box_share(mask, size):
    """Share of True in a square around each pixel."""
    import torch

    return box_mean(torch.from_numpy(np.ascontiguousarray(mask)).float()[None, None], size)[0, 0].numpy()


def tidy(water):
    """Close pinholes and keep bodies at least about 40 m across (as scripts/plan_block.py)."""
    water = spread(spread(water, 3, True), 3, False)
    body = spread(spread(water, 21, False), 21, True)
    return water & spread(body, 9, True)


def groups(mask):
    """Connected groups of True cells, four neighbours. Yields (rows, columns) per group."""
    height, width = mask.shape
    todo = bytearray(mask.astype(np.uint8).tobytes())
    start = -1
    while True:
        start = todo.find(1, start + 1)
        if start < 0:
            return
        todo[start] = 0
        stack = [start]
        cells = []
        while stack:
            index = stack.pop()
            cells.append(index)
            x = index % width
            if x > 0 and todo[index - 1]:
                todo[index - 1] = 0
                stack.append(index - 1)
            if x < width - 1 and todo[index + 1]:
                todo[index + 1] = 0
                stack.append(index + 1)
            if index >= width and todo[index - width]:
                todo[index - width] = 0
                stack.append(index - width)
            if index < (height - 1) * width and todo[index + width]:
                todo[index + width] = 0
                stack.append(index + width)
        flat = np.array(cells, dtype=np.int64)
        yield flat // width, flat % width


def canvas_water(colour_small, height_small, covered_small, given=None):
    """Water of the whole canvas at 1/8 size: the sea level body and every lake at its own level.

    Returns the boolean mask, the sea level, and one record per body that was tested as a lake.
    given: (sea mask, sea level, cells that may be a lake) from sea_canvas(), for a grid whose sea is not
    one colour; then only the lakes are found here, among those cells, each tested as before.
    """
    covered = np.asarray(covered_small) > 0
    low = np.asarray(height_small, dtype=np.float32)
    if given is not None:
        return lake_bodies(given[2], low, covered, given[0], given[1])
    rgb = np.asarray(colour_small, dtype=np.float32)
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    dark_blue = (blue > red + 6) & (blue > green - 4) & ((red + green + blue) / 3 < 95)
    del rgb, red, green, blue
    values = low[dark_blue & covered]
    if values.size == 0:
        return np.zeros(low.shape, dtype=bool), None, []
    # The sea is not at one height in Google's model: Mälaren reads 22 to 24 m and the water east
    # of Nacka 25 to 27 m. The level is the middle of the run of heights around the most common
    # one that hold at least a quarter as many cells, so the 4 m band covers all of the sea. (The
    # most common height alone moved from 24 to 26 m when Nacka was added, which would have
    # dropped the lowest water and let dark ground at 29 and 30 m count as sea.)
    counts = np.bincount(values.round().astype(np.int64))
    mode = int(counts.argmax())
    lowest = highest = mode
    while lowest > 0 and counts[lowest - 1] >= counts[mode] / 4:
        lowest -= 1
    while highest + 1 < len(counts) and counts[highest + 1] >= counts[mode] / 4:
        highest += 1
    sea_level = float((lowest + highest) // 2)
    del values, counts
    sea = tidy(dark_blue & (np.abs(low - sea_level) <= 4.0)) & covered
    return lake_bodies(dark_blue, low, covered, sea, sea_level)


def lake_bodies(dark_blue, low, covered, sea, sea_level):
    """The second half of canvas_water(): every large dark blue body that is not sea, tested on its own."""
    if sea_level is None:
        sea_level = 0.0
    # every other large dark blue body, each tested on its own
    bodies = spread(spread(dark_blue & covered, 21, False), 21, True) & dark_blue & covered & ~sea
    lakes = np.zeros(low.shape, dtype=bool)
    records = []
    rows_total, cols_total = low.shape
    for ys, xs in groups(bodies):
        if ys.size < LAKE_MIN_CELLS:
            continue
        heights = low[ys, xs]
        by_height = np.bincount(heights.round().astype(np.int64))
        level = float(by_height.argmax())
        flat_share = float((np.abs(heights - level) <= 2.0).mean())
        # Google's model can have a step in a lake (one in Nacka reads 48 m, and 52 m in a few
        # rectangles). The lake's water is the run of heights around its level that hold at least
        # a quarter as many cells, at most 4 m either way, and never less than 3 m around the level.
        bottom = top = int(level)
        while bottom > level - 4 and bottom > 0 and by_height[bottom - 1] >= by_height[int(level)] / 4:
            bottom -= 1
        while top < level + 4 and top + 1 < len(by_height) and by_height[top + 1] >= by_height[int(level)] / 4:
            top += 1
        span_low, span_high = min(level - 3.0, bottom - 1.5), max(level + 3.0, top + 1.5)
        margin = LAKE_RING + 4
        y0, y1 = max(int(ys.min()) - margin, 0), min(int(ys.max()) + margin + 1, rows_total)
        x0, x1 = max(int(xs.min()) - margin, 0), min(int(xs.max()) + margin + 1, cols_total)
        body = np.zeros((y1 - y0, x1 - x0), dtype=bool)
        body[ys - y0, xs - x0] = True
        low_box = low[y0:y1, x0:x1]
        near = dark_blue[y0:y1, x0:x1] & (low_box >= span_low) & (low_box <= span_high) & covered[y0:y1, x0:x1]
        # the ground around: within 80 m of the body, but not the body or water at its level
        ring = spread(body, 2 * LAKE_RING + 1, True) & ~spread(body, 5, True) & ~near & covered[y0:y1, x0:x1]
        lower_share = float((low_box[ring] < level - 3.0).mean()) if ring.any() else 1.0
        # a lake lies above the sea; a dark body below sea level is a dock or a pit
        is_lake = level > sea_level + 4.0 and flat_share >= LAKE_FLAT_SHARE and lower_share <= LAKE_LOWER_SHARE
        # ... unless the sea lies all around it: then it is a patch of sea that Google's model has
        # too low (35 hectares at 18 m east of Nacka), and it is filled like the sea around it.
        # The model also has patches of sea too high (Mälaren at 29 and 30 m at the west edge):
        # a body up to 8 m above the sea, with sea on much of its rim and no other ground around
        # lying lower (a roof by a quay has the quay below it), is sea too.
        sea_box = sea[y0:y1, x0:x1]
        around = spread(body, 2 * LAKE_RING + 1, True) & ~spread(body, 5, True) & covered[y0:y1, x0:x1]
        sea_share = float(sea_box[around].mean()) if around.any() else 0.0
        land = ring & ~sea_box
        lower_land = float((low_box[land] < level - 3.0).mean()) if land.any() else 0.0
        in_sea = not is_lake and (
            (level < sea_level and sea_share >= SEA_AROUND_SHARE)
            or (sea_level <= level <= sea_level + 8.0 and sea_share >= SEA_BESIDE_SHARE and lower_land <= LAKE_LOWER_SHARE)
        )
        records.append(
            {
                "x": int(xs.mean()) * MASK_SCALE,
                "y": int(ys.mean()) * MASK_SCALE,
                "box": [x0 * MASK_SCALE, y0 * MASK_SCALE, x1 * MASK_SCALE, y1 * MASK_SCALE],
                "hectares": round(ys.size * (MASK_SCALE * 0.25) ** 2 / 10000, 1),
                "levelMeters": level,
                "waterFromMeters": span_low,
                "waterToMeters": span_high,
                "flatShare": round(flat_share, 3),
                "lowerGroundShare": round(lower_share, 3),
                "seaAroundShare": round(sea_share, 3),
                "lake": bool(is_lake),
                "lowerLandShare": round(lower_land, 3),
                "seaPatch": bool(in_sea),
            }
        )
        if in_sea:
            # everything dark blue here that is not above the sea band: the patch has no level of its own
            lakes[y0:y1, x0:x1] |= dark_blue[y0:y1, x0:x1] & (low_box <= max(sea_level + 4.0, span_high)) & covered[y0:y1, x0:x1] & spread(body, 9, True)
        elif is_lake:
            # the water at this level in and just around the body
            lakes[y0:y1, x0:x1] |= near & spread(body, 9, True)
    water = sea | (tidy(lakes) & covered)
    return water, sea_level, records


def sea_block(job):
    """One block of sea_canvas(): the plan's sea rule on the block and its margin; gives back the block's part
    of the sea mask and of the cells that may be a lake."""
    from plan_block import sea_cells, smooth_cells

    y0, x0, y1, x1, ay0, ax0, rgb8, low, top = job
    rgb = rgb8.astype(np.float32)
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    dark_blue = (blue > red + 6) & (blue > green - 4) & ((red + green + blue) / 3 < 95)
    parts = {}
    water, level = sea_cells(rgb, low, dark_blue, top, lakes=False, parts=parts)
    # a lake: dark blue, really blue (not teal crops), smooth, and above the sea
    maybe_lake = dark_blue & smooth_cells(rgb) & (blue > green + 8) & (low > top)
    cut = (slice(y0 - ay0, y1 - ay0), slice(x0 - ax0, x1 - ax0))
    glint = parts.get("glint")
    glint = glint[cut].copy() if glint is not None else np.zeros((y1 - y0, x1 - x0), dtype=bool)
    calm = parts.get("calm")
    calm = calm[cut].copy() if calm is not None else np.zeros((y1 - y0, x1 - x0), dtype=bool)
    return y0, x0, y1, x1, water[cut].copy(), maybe_lake[cut].copy(), glint, calm, level


def sea_canvas(colour_small, height_small, covered_small, top, pool, block=2048):
    """Water of the whole 1/8 canvas for a grid whose sea is not one colour (Gothenburg: "seaGrow" in
    scripts/mapgrid.py, whose value is `top`, the highest the sea stands in the grid's shots).

    The plan's rule, scripts/plan_block.py sea_cells(), block by block (4 km) with a margin of 1.26 km, the
    blocks shared out over the pool: the sea, the river and the lagoons by colour, smoothness and height,
    and water of other colours at their level. Returns the sea mask, the most common level of the low
    water, and the cells that may be a lake (canvas_water() tests each lake on its own).
    """
    from plan_block import FAR_REACH

    rgb_all = np.asarray(colour_small)
    low_all = np.asarray(height_small, dtype=np.float32)
    rows, cols = low_all.shape
    margin = FAR_REACH + 30

    def jobs():
        for y0 in range(0, rows, block):
            for x0 in range(0, cols, block):
                y1, x1 = min(y0 + block, rows), min(x0 + block, cols)
                ay0, ax0 = max(y0 - margin, 0), max(x0 - margin, 0)
                ay1, ax1 = min(y1 + margin, rows), min(x1 + margin, cols)
                low = low_all[ay0:ay1, ax0:ax1]
                if (low > 0).any():
                    yield y0, x0, y1, x1, ay0, ax0, rgb_all[ay0:ay1, ax0:ax1], low, top

    sea = np.zeros((rows, cols), dtype=bool)
    maybe_lake = np.zeros((rows, cols), dtype=bool)
    glint = np.zeros((rows, cols), dtype=bool)
    calm = np.zeros((rows, cols), dtype=bool)
    levels = []
    for y0, x0, y1, x1, water, lake, shine, still, level in pool.imap_unordered(sea_block, jobs()):
        sea[y0:y1, x0:x1] = water
        maybe_lake[y0:y1, x0:x1] = lake
        glint[y0:y1, x0:x1] = shine
        calm[y0:y1, x0:x1] = still
        if level is not None and level <= top:
            levels.append(level)
    covered = np.asarray(covered_small) > 0
    sea_level = float(np.bincount(np.array(levels, dtype=np.int64)).argmax()) if levels else None
    # pinholes closed (cells of a lake that are not smooth), or lake_bodies() finds no solid body to test
    maybe_lake = spread(spread(maybe_lake, 3, True), 3, False)
    return sea & covered, sea_level, maybe_lake & covered, glint & covered, calm & covered


def by_height(level, high, red, green, blue, smooth=None):
    """Pixels that are water by their height, for a grid with "seaGrow": at or up to 3 m under the level of
    the water beside them (SEA_GROW_UP metres over it at most), and neither green, brown nor teal, as
    scripts/plan_block.py grow_by_height has it; grey river water and the white of sun glint pass. Where
    `smooth` is given, smooth dark pixels pass whatever their colour unless green (a lagoon of brown water)."""
    import torch

    grey = (red + green + blue) / 3
    is_green = (green - blue > 18) & (green > red + 6)
    is_brown = (red - blue > 10) & (grey < 135)
    is_teal = (green - red > 19) & (blue - green < 12)
    if _state.get("teal_sea"):
        is_teal = np.zeros(is_teal.shape, dtype=bool)
    # as the plan's rule since 08:20: not blue means dark or glint-white; teal is crops only where not smooth
    tone = (grey < 90) | (blue > red + 8) | (grey > 140)
    colour = ~is_green & ~is_brown & tone
    if smooth is not None:
        colour &= ~is_teal | smooth
        colour |= smooth & (grey < 115) & ~is_green
    else:
        colour &= ~is_teal
    # The height is read as the mean over 9 px: the model's heights are whole metres, so water standing at
    # 36.4 m reads 36 and 37 pixel by pixel, and a test of the single pixel left the fill in dashes. A quay
    # a metre over the water reads a whole metre more over the 9 px and stays out.
    around = box_mean(torch.from_numpy(np.ascontiguousarray(high, dtype=np.float32))[None, None], 9)[0, 0].numpy()
    return (level > 0) & (high > 0) & (around <= level + 0.9 + SEA_GROW_UP) & (around >= level - 3.5) & colour


def grow_fill(alpha, image, bright=None, murky=None):
    """For a grid with "seaGrow": the fill carried on into what the windows themselves drew as water.

    alpha is the fill of one chunk (0 to 1), image what the windows drew. In Gothenburg the model draws the
    river teal and lakes a brighter blue than the fill, so wherever the fill stops short of the shore (a
    basin narrower than the mask knows, the last metres under a quay) two blues meet along a blocky line.
    From the fill outwards, up to GROW_FILL_ROUNDS steps of 8 px, every pixel is taken that the model drew
    as water: its water colour as model_water() has it, or teal and smooth (the river's lighter teal has
    some red in it; the leaves of a tree in shade can be teal but are not smooth). Nothing is taken that
    does not hang together with the fill, so a teal roof inland stays.
    """
    full = alpha > 0.5
    if not full.any() or full.all():
        return alpha
    red, green, blue = image[..., 0], image[..., 1], image[..., 2]
    teal = (blue - red > 45.0) & (green - red > 25.0) & (red < 100.0) & (blue > green - 30.0)
    way = (model_water(image) > 0.5) | (teal & (local_std(image.mean(axis=2), 9) < 8.0))
    if bright is not None and bright.any():
        # Near sun glint (`bright`, within 150 m of the mask's glint): the model draws dim glint between
        # islets as pale cyan shallows and white dashes, and the shots cannot tell that water from pale
        # ground (it is neither dark nor white there). So here the model's cyan and white count as water
        # too, where they hang together with the fill.
        cyan = (blue - red > 45.0) & (green - red > 35.0) & (blue > green - 30.0)
        white = (image.mean(axis=2) > 200.0) & (np.abs(red - blue) < 30.0)
        way |= bright & (cyan | white)
        del cyan, white
    if murky is not None and murky.any():
        # Near a lagoon of smooth brown water (`murky`, within 80 m of the mask's calm cells): the model
        # draws that water olive (93, 101, 64) or dark grey-green (41, 69, 50), perfectly smooth. Meadows
        # around it are far greener (green 90 over red) and have grain.
        grey = image.mean(axis=2)
        still = (local_std(grey, 9) < 2.5) & (grey < 100.0) & (green - red < 40.0) & (green - blue < 50.0) & (red - blue < 45.0)
        way |= murky & still
        del grey, still
    del red, green, blue, teal
    # The following is done at a quarter of the size (cells of 4 px: a cell is water when half of it is), which
    # is sixteen times less work per round, and brought back to full size at the end. Until 09:25 on 13 Nov
    # it ran at full size and a chunk with much shore took over three minutes.
    way |= full
    h4, w4 = way.shape[0] // 4, way.shape[1] // 4
    way4 = way[: h4 * 4, : w4 * 4].reshape(h4, 4, w4, 4).mean(axis=(1, 3)) >= 0.5
    joined4 = full[: h4 * 4, : w4 * 4].reshape(h4, 4, w4, 4).mean(axis=(1, 3)) >= 0.5
    reached = int(joined4.sum())
    for _ in range(GROW_FILL_ROUNDS):
        joined4 = spread(joined4, 5, True) & way4
        count = int(joined4.sum())
        if count == reached:
            break
        reached = count
    joined = np.zeros(way.shape, dtype=bool)
    joined[: h4 * 4, : w4 * 4] = np.repeat(np.repeat(joined4, 4, axis=0), 4, axis=1)
    del way4, joined4
    joined = (joined & way) | full
    for _ in range(2):  # the last pixels to the edge of the model's water, at full size
        joined = spread(joined, 9, True) & way
    if bright is not None and bright.any():
        # the dots and dashes the model put into that water: holes up to 2 m in the fill are closed there
        joined |= spread(spread(joined, 9, True), 9, False) & bright
    if joined.sum() == full.sum():
        return alpha
    soft = Image.fromarray((joined * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.5))
    return np.maximum(alpha, np.asarray(soft, dtype=np.float32) / 255.0)


def upsample(small, x0, y0, x1, y1, resample):
    """Cut a canvas rectangle out of a 1/8 map and bring it to full size, with a margin against edge effects."""
    m = 2
    sx0, sy0 = max(x0 // MASK_SCALE - m, 0), max(y0 // MASK_SCALE - m, 0)
    sx1, sy1 = min(x1 // MASK_SCALE + m, small.width), min(y1 // MASK_SCALE + m, small.height)
    part = small.crop((sx0, sy0, sx1, sy1)).resize(((sx1 - sx0) * MASK_SCALE, (sy1 - sy0) * MASK_SCALE), resample)
    left, top = x0 - sx0 * MASK_SCALE, y0 - sy0 * MASK_SCALE
    return np.asarray(part.crop((left, top, left + (x1 - x0), top + (y1 - y0))))


def save_tile(array, path):
    Image.fromarray(array, "RGB").save(path, quality=90, subsampling=0)


def init_worker(map_dir, top_dir, width, height, grid_dir, cmin=0, rmax=0, old_water=True, vote=True, sea_grow=False, teal_sea=False):
    if teal_sea:
        # a grid whose sea is teal (Malmö): the plan's rule and by_height() below do not take teal as crops
        import plan_block

        plan_block.TEAL_IS_SEA = True
    if sea_grow:
        # several workers each with every core for torch get in each other's way: two threads a worker
        import torch

        torch.set_num_threads(2)
    _state.update(map_dir=map_dir, top_dir=top_dir, width=width, height=height, grid_dir=grid_dir, cmin=cmin, rmax=rmax, old_water=old_water, vote=vote, sea_grow=sea_grow, teal_sea=teal_sea)


def chunk_state():
    if "deep" not in _state:
        for key in ("deep", "skipped") + (() if _state["old_water"] else ("level",)):
            image = Image.open(os.path.join(_state["map_dir"], f"{key}-small.png"))
            image.load()
            _state[key] = image
        glint_path = os.path.join(_state["map_dir"], "glint-small.png")
        if _state.get("sea_grow") and os.path.exists(glint_path):
            image = Image.open(glint_path)
            image.load()
            _state["glint"] = image
        wide_path = os.path.join(_state["map_dir"], "glint-wide-small.png")
        if _state.get("sea_grow") and os.path.exists(wide_path):
            image = Image.open(wide_path)
            image.load()
            _state["glint_wide"] = image
        murky_path = os.path.join(_state["map_dir"], "murky-wide-small.png")
        if _state.get("sea_grow") and os.path.exists(murky_path):
            image = Image.open(murky_path)
            image.load()
            _state["murky_wide"] = image
        _state["weight"] = window_weight()
    return _state


def shots_canvas(state, x0, y0, x1, y1, suffix, mode, box):
    """The grid shots under a canvas rectangle, side by side. Only shots that touch `box` are read."""
    canvas = Image.new(mode, (x1 - x0, y1 - y0))
    bx0, by0, bx1, by1 = box
    for sx in range(bx0 // SHOT, (bx1 - 1) // SHOT + 1):
        for sy in range(by0 // SHOT, (by1 - 1) // SHOT + 1):
            path = os.path.join(state["grid_dir"], f"shot_{state['cmin'] + sx}_{state['rmax'] - sy}-{suffix}.png")
            if os.path.exists(path):
                canvas.paste(Image.open(path).convert(mode), (sx * SHOT - x0, sy * SHOT - y0))
    return canvas


def fine_alpha(state, x0, y0, x1, y1):
    """Water of one chunk at full resolution, feathered inside the shore. None when no water is near.

    A pixel is water when it lies within two mask cells of the 1/8 water mask, is dark blue, and
    is at the level of the water beside it. Glints and pinholes are closed and specks dropped.
    """
    ax0, ay0 = max(x0 - FINE_MARGIN, 0), max(y0 - FINE_MARGIN, 0)
    ax1, ay1 = min(x1 + FINE_MARGIN, state["width"]), min(y1 + FINE_MARGIN, state["height"])
    level = upsample(state["level"], ax0, ay0, ax1, ay1, Image.Resampling.NEAREST).astype(np.float32)
    near = level > 0
    if not near.any():
        return None
    rows, cols = np.flatnonzero(near.any(axis=1)), np.flatnonzero(near.any(axis=0))
    box = (ax0 + int(cols[0]), ay0 + int(rows[0]), ax0 + int(cols[-1]) + 1, ay0 + int(rows[-1]) + 1)
    colour = shots_canvas(state, ax0, ay0, ax1, ay1, "color", "RGB", box)
    high = np.asarray(shots_canvas(state, ax0, ay0, ax1, ay1, "height", "L", box), dtype=np.float32)
    rgb = np.asarray(colour.filter(ImageFilter.BoxBlur(1)), dtype=np.float32)
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    water = near & (blue > red + 6) & (blue > green - 4) & ((red + green + blue) / 3 < 95) & (np.abs(high - level) <= FINE_LEVEL_SPAN)
    if state.get("sea_grow"):
        water |= by_height(level, high, red, green, blue)
    del rgb, red, green, blue, high, level, near
    water = spread(spread(water, 7, True), 7, False)  # close glints and pinholes
    water = spread(spread(water, 5, False), 5, True)  # drop specks
    inner = Image.fromarray((spread(water, 5, False) * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.5))
    return np.asarray(inner.crop((x0 - ax0, y0 - ay0, x1 - ax0, y1 - ay0)), dtype=np.float32) / 255.0


def shore_levels(small, x0, y0, x1, y1):
    """The water level per pixel of a canvas rectangle (0 = no water near), and the same carried out
    LEVEL_REACH cells onto the ground beside the water, to tell how high that ground stands over it."""
    m = LEVEL_REACH + 2
    sx0, sy0 = max(x0 // MASK_SCALE - m, 0), max(y0 // MASK_SCALE - m, 0)
    sx1, sy1 = min(x1 // MASK_SCALE + m, small.width), min(y1 // MASK_SCALE + m, small.height)
    part = small.crop((sx0, sy0, sx1, sy1))
    out = []
    for image in (part, part.filter(ImageFilter.MaxFilter(2 * LEVEL_REACH + 1))):
        big = image.resize(((sx1 - sx0) * MASK_SCALE, (sy1 - sy0) * MASK_SCALE), Image.Resampling.NEAREST)
        left, top = x0 - sx0 * MASK_SCALE, y0 - sy0 * MASK_SCALE
        out.append(np.asarray(big.crop((left, top, left + (x1 - x0), top + (y1 - y0))), dtype=np.float32))
    level, around = out
    return level, np.where(level > 0, level, around)


def shore_alpha(state, x0, y0, x1, y1):
    """Water of one chunk at full resolution as fine_alpha gives it, and where the model is to decide.

    Returns (alpha, doubt), both 0 to 1, or (None, None) when no water is near. alpha is fine_alpha's.
    doubt marks what passes that test but is not surely water. Surely water is
    - open water: nothing tall close by (a shadow needs something that casts it), and
    - smooth pixels with tall things close by that are joined to the open water through smooth
      pixels: water under a quay wall, beside a bridge, along a wooded shore. Shaded paving is
      smooth too, but an edge lies between it and the water.
    The caller fills alpha * (1 - doubt * (1 - model_water(what the windows drew))).
    """
    ax0, ay0 = max(x0 - VOTE_MARGIN, 0), max(y0 - VOTE_MARGIN, 0)
    ax1, ay1 = min(x1 + VOTE_MARGIN, state["width"]), min(y1 + VOTE_MARGIN, state["height"])
    level, around = shore_levels(state["level"], ax0, ay0, ax1, ay1)
    if not (level > 0).any():
        return None, None
    reach = around > 0
    rows, cols = np.flatnonzero(reach.any(axis=1)), np.flatnonzero(reach.any(axis=0))
    box = (ax0 + int(cols[0]), ay0 + int(rows[0]), ax0 + int(cols[-1]) + 1, ay0 + int(rows[-1]) + 1)
    del reach
    colour = shots_canvas(state, ax0, ay0, ax1, ay1, "color", "RGB", box)
    high = np.asarray(shots_canvas(state, ax0, ay0, ax1, ay1, "height", "L", box), dtype=np.float32)
    smooth = local_std(np.asarray(colour, dtype=np.float32).mean(axis=2), SMOOTH_BOX) < SMOOTH_STD
    rgb = np.asarray(colour.filter(ImageFilter.BoxBlur(1)), dtype=np.float32)
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    base = (level > 0) & (blue > red + 6) & (blue > green - 4) & ((red + green + blue) / 3 < 95) & (np.abs(high - level) <= FINE_LEVEL_SPAN)
    # For a grid with "seaGrow": water that is not dark blue is water by its height (by_height). That test
    # cannot tell a shadow on a low quay from the river beside it (seen as dark notches on car parks in
    # the trial blends of the centre), so those pixels are never "surely water": they go in as doubt, and
    # the fill takes them only where the windows drew water (the model draws the grey river teal).
    other = by_height(level, high, red, green, blue, smooth) & ~base if state.get("sea_grow") else None
    del rgb, red, green, blue, colour
    close = base & (box_share((around > 0) & (high - around >= TALL_ABOVE), TALL_BOX) > TALL_SHARE)
    del high, level, around
    open_water = base & ~close
    way = (close & smooth) | open_water
    joined = open_water
    for _ in range(JOIN_ROUNDS):
        joined = spread(joined, JOIN_STEP, True) & way
    sure = open_water | (spread(joined, SMOOTH_GROW, True) & base)
    del close, smooth, way, joined, open_water
    if other is not None:
        base = base | other
        del other

    def finish(mask):
        mask = spread(spread(mask, 7, True), 7, False)  # close glints and pinholes
        return spread(spread(mask, 5, False), 5, True)  # drop specks

    water = finish(base)
    doubt = water & ~finish(sure)
    del base, sure
    cut = (x0 - ax0, y0 - ay0, x1 - ax0, y1 - ay0)
    inner = Image.fromarray((spread(water, 5, False) * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.5))
    soft = Image.fromarray((spread(doubt, 5, True) * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.5))
    return np.asarray(inner.crop(cut), dtype=np.float32) / 255.0, np.asarray(soft.crop(cut), dtype=np.float32) / 255.0


def model_water(image):
    """How much a pixel of the windows' own drawing is the model's water colour, 0 to 1.

    The model's water has no red: on sure water in 11 squares of both maps its red is 0 to 5 (12 in
    one) and its blue 79 to 163. What it draws on shaded ground is blue-grey with red in it (28 on a
    shaded promenade), or green, or grey.
    """
    red = np.clip((20.0 - image[..., 0]) / 10.0, 0.0, 1.0)
    blue = np.clip((image[..., 2] - image[..., 0] - 55.0) / 20.0, 0.0, 1.0)
    return red * blue


def blend_chunk(job):
    """Blend one chunk of the canvas and write its tiles. Returns the counts and a small copy."""
    cx, cy, inside = job
    state = chunk_state()
    width, height, top_dir, weight = state["width"], state["height"], state["top_dir"], state["weight"]
    x0, y0 = cx * CHUNK, cy * CHUNK
    x1, y1 = min(x0 + CHUNK, width), min(y0 + CHUNK, height)
    w, h = x1 - x0, y1 - y0
    skip_here = upsample(state["skipped"], x0, y0, x1, y1, Image.Resampling.NEAREST) > 0
    if not inside and not skip_here.any():
        # nothing of the map here: the same background tile everywhere
        for ty in range(y0 // TILE, math.ceil(y1 / TILE)):
            for tx in range(x0 // TILE, math.ceil(x1 / TILE)):
                tw, th = min(TILE, width - tx * TILE), min(TILE, height - ty * TILE)
                key = ("background", tw, th)
                if key not in state:
                    tile = np.empty((th, tw, 3), dtype=np.uint8)
                    tile[:] = BACKGROUND.astype(np.uint8)
                    buffer = io.BytesIO()
                    Image.fromarray(tile, "RGB").save(buffer, "JPEG", quality=90, subsampling=0)
                    state[key] = buffer.getvalue()
                with open(os.path.join(top_dir, f"{tx}_{ty}.jpg"), "wb") as handle:
                    handle.write(state[key])
        return cx, cy, 0, 0, None
    # For a grid with "seaGrow" the chunk is worked out with a margin around it (bx0 .. by1) and cut to the
    # chunk afterwards, so that the fill carried into the model's own water (grow_fill) comes out the same
    # on both sides of a chunk border. Without it the margin is 0 and everything is as it was.
    m = GROW_MARGIN if state.get("sea_grow") and not state["old_water"] else 0
    bx0, by0 = max(x0 - m, 0), max(y0 - m, 0)
    bx1, by1 = min(x1 + m, width), min(y1 + m, height)
    acc = np.zeros((by1 - by0, bx1 - bx0, 3), dtype=np.float32)
    wsum = np.zeros((by1 - by0, bx1 - bx0, 1), dtype=np.float32)
    for wx, wy, path, light in inside:
        ax, bx = max(wx, bx0), min(wx + WIN, bx1)
        ay, by = max(wy, by0), min(wy + WIN, by1)
        if ax >= bx or ay >= by:
            continue
        pixels = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)
        part = weight[ay - wy : by - wy, ax - wx : bx - wx] * light
        acc[ay - by0 : by - by0, ax - bx0 : bx - bx0] += pixels[ay - wy : by - wy, ax - wx : bx - wx] * part
        wsum[ay - by0 : by - by0, ax - bx0 : bx - bx0] += part
    is_drawn = wsum[..., 0] > 0
    image = acc / np.maximum(wsum, 1e-6)
    del acc, wsum
    alpha = upsample(state["deep"], bx0, by0, bx1, by1, Image.Resampling.BILINEAR).astype(np.float32)[..., None] / 255.0
    if not state["old_water"]:
        if state["vote"]:
            shore, doubt = shore_alpha(state, bx0, by0, bx1, by1)
            if shore is not None:
                # where the shots cannot tell, the fill goes in only where the windows drew water
                shore = shore * (1.0 - doubt * (1.0 - model_water(image)))
        else:
            shore = fine_alpha(state, bx0, by0, bx1, by1)
        if shore is not None:
            alpha = np.maximum(alpha, shore[..., None])
        if state.get("sea_grow"):
            if "glint" in state:
                zone = upsample(state["glint"], bx0, by0, bx1, by1, Image.Resampling.BILINEAR).astype(np.float32) / 255.0
                alpha = np.maximum(alpha, np.clip((zone - 0.35) / 0.3, 0.0, 1.0)[..., None])
                del zone
            bright = None
            if "glint_wide" in state:
                bright = upsample(state["glint_wide"], bx0, by0, bx1, by1, Image.Resampling.NEAREST) > 0
            murky = None
            if "murky_wide" in state:
                murky = upsample(state["murky_wide"], bx0, by0, bx1, by1, Image.Resampling.NEAREST) > 0
            alpha = grow_fill(alpha[..., 0], image, bright, murky)[..., None]
            del bright, murky
    if m:
        cut = (slice(y0 - by0, y1 - by0), slice(x0 - bx0, x1 - bx0))
        image, alpha, is_drawn = image[cut], alpha[cut], is_drawn[cut]
    alpha = np.where(is_drawn[..., None], alpha, 0.0)
    fill = WATER_COLOUR[None, None, :] + water_texture(h, w, x0, y0)[..., None]
    image = image * (1.0 - alpha) + fill * alpha
    only_water = ~is_drawn & skip_here
    image[only_water] = fill[only_water]
    outside = ~is_drawn & ~skip_here
    image[outside] = BACKGROUND
    drawn_px, filled_px = int(is_drawn.sum()), int(only_water.sum())
    out = np.clip(np.rint(image), 0, 255).astype(np.uint8)
    del image, fill, alpha
    for ty in range(y0 // TILE, math.ceil(y1 / TILE)):
        for tx in range(x0 // TILE, math.ceil(x1 / TILE)):
            px, py = tx * TILE - x0, ty * TILE - y0
            save_tile(out[py : py + TILE, px : px + TILE], os.path.join(top_dir, f"{tx}_{ty}.jpg"))
    small = Image.fromarray(out, "RGB").resize((w // PREVIEW_SCALE, h // PREVIEW_SCALE), Image.Resampling.BOX)
    return cx, cy, drawn_px, filled_px, (small.width, small.height, small.tobytes())


def level_row(job):
    """One row of tiles of a lower level, each from four tiles of the level above."""
    above, here, ty, lw, pw, ph = job
    background = tuple(int(v) for v in BACKGROUND)
    count = 0
    for tx in range(math.ceil(lw / TILE)):
        mw, mh = min(2 * TILE, pw - 2 * tx * TILE), min(2 * TILE, ph - 2 * ty * TILE)
        mosaic = Image.new("RGB", (mw, mh), background)
        for dy in (0, 1):
            for dx in (0, 1):
                child = os.path.join(above, f"{2 * tx + dx}_{2 * ty + dy}.jpg")
                if os.path.exists(child):
                    mosaic.paste(Image.open(child), (dx * TILE, dy * TILE))
        tile = mosaic.resize((max(1, math.ceil(mw / 2)), max(1, math.ceil(mh / 2))), Image.Resampling.BOX)
        tile.save(os.path.join(here, f"{tx}_{ty}.jpg"), quality=90, subsampling=0)
        count += 1
    return count


def main():
    args = [value for value in sys.argv[1:] if not value.startswith("--")]
    allow_missing = "--allow-missing" in sys.argv
    mask_only = "--mask-only" in sys.argv
    old_water = "--old-water" in sys.argv
    vote = "--no-model-vote" not in sys.argv
    workers = 5
    if "--workers" in sys.argv:
        workers = int(sys.argv[sys.argv.index("--workers") + 1])
        args.remove(str(workers))
    only = None
    if "--only" in sys.argv:
        value = sys.argv[sys.argv.index("--only") + 1]
        only = tuple(int(part) for part in value.split(","))
        args.remove(value)
        if len(only) != 4:
            raise SystemExit("--only x0,y0,x1,y1")
    if len(args) < 3:
        raise SystemExit("usage: blend_map.py <map name> <shots json> <out .dzi> [--allow-missing] [--mask-only] [--workers N] [--old-water] [--no-model-vote] [--only x0,y0,x1,y1] [--reuse-mask] [--water-only]")
    name, shots_file, dzi_path = args[0], args[1], os.path.abspath(args[2])
    map_dir = os.path.join(ROOT, "diffusion", "blocks", name)
    layout = Layout(shots_file)
    width, height = layout.width, layout.height
    started = time.time()

    # every window with its place in the canvas
    drawn, water_windows = old_windows(layout)
    windows = dict(drawn)
    missing = []
    for block in region_blocks(map_dir, layout):
        if block.get("grid", layout.grid) != layout.grid:
            raise SystemExit(f"{block['dir']} was planned on {block['grid']}, the shot list is on {layout.grid}")
        ox, oy = block["offset"]["x"], block["offset"]["y"]
        for entry in block["windows"]:
            path = os.path.join(block["dir"], "windows", f"w_{entry['x']}_{entry['y']}.png")
            if os.path.exists(path):
                windows[(entry["x"] + ox, entry["y"] + oy)] = path
            else:
                missing.append(f"{entry['x'] + ox},{entry['y'] + oy}")
        for entry in block["waterWindows"]:
            water_windows.add((entry["x"] + ox, entry["y"] + oy))
    if missing and not allow_missing and not mask_only:
        raise SystemExit(f"{len(missing)} windows are not drawn yet")
    print(f"canvas {width}x{height} windows {len(windows)} water windows {len(water_windows)} missing {len(missing)}", flush=True)

    top = math.ceil(math.log2(max(width, height)))
    folder = dzi_path[: -len(".dzi")] + "_files"
    top_dir = os.path.join(folder, str(top))
    with Pool(workers, initializer=init_worker, initargs=(map_dir, top_dir, width, height, layout.grid_dir, layout.cmin, layout.rmax, old_water, vote, layout.sea_grow, layout.teal_sea)) as pool:
        # one water mask for the whole canvas, at 1/8 size
        # --reuse-mask: the water mask of the last run is taken as it lies in the map folder (water-small.png,
        # level-small.png, deep-small.png, mask.json), for trial blends of a few chunks with --only. It is only
        # right when neither the shots nor the water rule have changed since.
        mask_files = [os.path.join(map_dir, name) for name in ("water-small.png", "level-small.png", "deep-small.png", "mask.json")]
        reuse_mask = "--reuse-mask" in sys.argv and all(os.path.exists(path) for path in mask_files)
        if reuse_mask:
            water = np.asarray(Image.open(mask_files[0]).convert("L")) > 127
            saved = json.load(open(mask_files[3], encoding="utf-8"))
            water_level, covered_cells = saved["waterLevelMeters"], saved["coveredCells"]
            lake_records = json.load(open(os.path.join(map_dir, "lakes.json"), encoding="utf-8"))
            mask_small = Image.fromarray((water * 255).astype(np.uint8), "L")
            print(f"water mask of the last run taken from {map_dir}, {time.time() - started:.0f}s", flush=True)
        else:
            colour_small, height_small, covered_small = small_maps(layout, pool)
            print(f"small maps {time.time() - started:.0f}s", flush=True)
            if layout.sea_grow:
                # a grid whose sea is not one colour: the plan's own rule for the sea, then every lake tested
                sea, sea_level, maybe_lake, glint, calm = sea_canvas(colour_small, height_small, covered_small, float(layout.sea_grow), pool)
                print(f"sea by the rule for this grid: {int(sea.sum())} cells, {time.time() - started:.0f}s", flush=True)
                water, water_level, lake_records = canvas_water(colour_small, height_small, covered_small, (sea, sea_level, maybe_lake))
                # Where the sea is sun glint, Google's surface is bumpy (35 to 45 m where the water stands at 36),
                # so no test of a pixel's height holds there. The mask's water within 16 m of a glint cell is
                # filled as the mask has it (glint-small.png, read by blend_chunk()).
                # The same for a lagoon of smooth brown water (the "calm" cells): its colour is no water colour,
                # so the mask is taken as it stands there too.
                Image.fromarray(((water & (spread(glint, 17, True) | spread(calm, 17, True))) * 255).astype(np.uint8), "L").save(os.path.join(map_dir, "glint-small.png"), compress_level=3)
                # ... and everything within 150 m of the glint, and within 80 m of the calm cells, for grow_fill()
                Image.fromarray((spread(glint, 151, True) * 255).astype(np.uint8), "L").save(os.path.join(map_dir, "glint-wide-small.png"), compress_level=3)
                Image.fromarray((spread(calm, 81, True) * 255).astype(np.uint8), "L").save(os.path.join(map_dir, "murky-wide-small.png"), compress_level=3)
                del sea, maybe_lake, glint, calm
            else:
                water, water_level, lake_records = canvas_water(colour_small, height_small, covered_small)
            covered_cells = int((np.asarray(covered_small) > 0).sum())
            # the level of the water at and within two cells of every water cell (0 = no water near): the
            # lowest water cell around, so a cell that is half shore does not lift it. Read by fine_alpha.
            level_small = Image.fromarray(np.where(water, np.asarray(height_small), 255).astype(np.uint8), "L").filter(ImageFilter.MinFilter(5))
            level_small = Image.fromarray(np.where(np.asarray(level_small) == 255, 0, np.asarray(level_small)).astype(np.uint8), "L")
            level_small.save(os.path.join(map_dir, "level-small.png"), compress_level=3)
            del colour_small, height_small, covered_small, level_small
            mask_small = Image.fromarray((water * 255).astype(np.uint8), "L")
            mask_small.save(os.path.join(map_dir, "water-small.png"))
            with open(os.path.join(map_dir, "lakes.json"), "w", encoding="utf-8") as handle:
                json.dump(lake_records, handle, indent=1)
            pull = SHORE_PULL_BACK // MASK_SCALE
            solid = mask_small
            if layout.sea_grow:
                # holes up to 16 m in the mask (a buoy, a wave, a cell that is not smooth) are closed first, or
                # each of them eats a notch 48 m across out of the fill
                solid = mask_small.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))
            deep_small = solid.filter(ImageFilter.MinFilter(2 * pull + 1)).filter(ImageFilter.GaussianBlur(FEATHER / MASK_SCALE))
            del solid
            deep_small.save(os.path.join(map_dir, "deep-small.png"), compress_level=3)
            del deep_small
            with open(os.path.join(map_dir, "mask.json"), "w", encoding="utf-8") as handle:
                json.dump({"waterLevelMeters": water_level, "coveredCells": covered_cells}, handle)
        # how much each window counts: full, or little when it is mostly water
        light = {}
        for wx, wy in windows:
            share = float(water[wy // MASK_SCALE : (wy + WIN) // MASK_SCALE, wx // MASK_SCALE : (wx + WIN) // MASK_SCALE].mean())
            light[(wx, wy)] = 1.0 if old_water else float(np.clip((LIGHT_FROM - share) / LIGHT_SPAN, LIGHT_MIN, 1.0))
        light_windows = sum(value < 1.0 for value in light.values())
        lakes_found = sum(record["lake"] for record in lake_records)
        # where a left-out water window lies, everything is water
        skipped = np.zeros((height // MASK_SCALE, width // MASK_SCALE), dtype=np.uint8)
        step = WIN // MASK_SCALE
        for x, y in water_windows:
            skipped[y // MASK_SCALE : y // MASK_SCALE + step, x // MASK_SCALE : x // MASK_SCALE + step] = 255
        Image.fromarray(skipped, "L").save(os.path.join(map_dir, "skipped-small.png"), compress_level=3)
        water_share = float(water.sum()) / max(covered_cells, 1)
        del skipped, mask_small, water
        print(
            f"sea level {water_level} m, lakes {lakes_found} of {len(lake_records)} bodies tested, "
            f"water {water_share * 100:.1f}% of the map, {time.time() - started:.0f}s",
            flush=True,
        )
        if mask_only:
            return

        os.makedirs(top_dir, exist_ok=True)
        by_cell: dict[tuple[int, int], list] = {}
        reach = GROW_MARGIN if layout.sea_grow and not old_water else 0  # see blend_chunk()
        for (wx, wy), path in windows.items():
            for cx in range(max(wx - reach, 0) // CHUNK, (wx + WIN - 1 + reach) // CHUNK + 1):
                for cy in range(max(wy - reach, 0) // CHUNK, (wy + WIN - 1 + reach) // CHUNK + 1):
                    by_cell.setdefault((cx, cy), []).append((wx, wy, path, light[(wx, wy)]))
        preview = np.zeros((height // PREVIEW_SCALE, width // PREVIEW_SCALE, 3), dtype=np.uint8)
        preview[:] = BACKGROUND.astype(np.uint8)
        preview_path = os.path.join(map_dir, "map-preview.jpg")
        if "--water-only" in sys.argv and os.path.exists(preview_path):
            # the chunks that are not blended again keep their part of the last preview
            last = np.asarray(Image.open(preview_path).convert("RGB"))
            if last.shape == preview.shape:
                preview = last.copy()
        jobs = [(cx, cy, by_cell.get((cx, cy), [])) for cy in range(math.ceil(height / CHUNK)) for cx in range(math.ceil(width / CHUNK))]
        if "--water-only" in sys.argv:
            # Only the chunks with water in or near them (within 800 px: the margins of blend_chunk and of
            # the shore test). The out folder must already hold the tiles of the others, from a blend of
            # the same windows; a chunk without water comes out the same whatever the water rules are.
            near = np.asarray(Image.open(os.path.join(map_dir, "level-small.png"))) > 0
            near |= np.asarray(Image.open(os.path.join(map_dir, "deep-small.png"))) > 0
            near |= np.asarray(Image.open(os.path.join(map_dir, "skipped-small.png"))) > 0
            reach, cell = 800 // MASK_SCALE, CHUNK // MASK_SCALE
            wet = [job for job in jobs if near[max(job[1] * cell - reach, 0) : (job[1] + 1) * cell + reach, max(job[0] * cell - reach, 0) : (job[0] + 1) * cell + reach].any()]
            print(f"water only: {len(wet)} of {len(jobs)} chunks", flush=True)
            jobs = wet
            del near
        if only:
            jobs = [job for job in jobs if job[0] * CHUNK < only[2] and (job[0] + 1) * CHUNK > only[0] and job[1] * CHUNK < only[3] and (job[1] + 1) * CHUNK > only[1]]
            for _ in pool.imap_unordered(blend_chunk, jobs):
                pass
            how = "old water" if old_water else "fill to the shore" + (", the model decides where in doubt" if vote else "") + ", light water windows"
            print(f"trial: {len(jobs)} chunks into {top_dir}, {how}, {time.time() - started:.0f}s", flush=True)
            return
        drawn_px = filled_px = done = 0
        for cx, cy, drawn_here, filled_here, small in pool.imap_unordered(blend_chunk, jobs):
            drawn_px += drawn_here
            filled_px += filled_here
            if small is not None:
                sw, sh, data = small
                px, py = cx * CHUNK // PREVIEW_SCALE, cy * CHUNK // PREVIEW_SCALE
                preview[py : py + sh, px : px + sw] = np.frombuffer(data, dtype=np.uint8).reshape(sh, sw, 3)
            done += 1
            if done % 50 == 0 or done == len(jobs):
                print(f"chunks {done}/{len(jobs)} {time.time() - started:.0f}s", flush=True)
        Image.fromarray(preview, "RGB").save(os.path.join(map_dir, "map-preview.jpg"), quality=88)

        # the lower levels, each from the tiles of the level above
        count = 0
        lw, lh = width, height
        for level in range(top - 1, -1, -1):
            pw, ph = lw, lh
            lw, lh = max(1, math.ceil(pw / 2)), max(1, math.ceil(ph / 2))
            above = os.path.join(folder, str(level + 1))
            here = os.path.join(folder, str(level))
            os.makedirs(here, exist_ok=True)
            rows = [(above, here, ty, lw, pw, ph) for ty in range(math.ceil(lh / TILE))]
            count += sum(pool.imap_unordered(level_row, rows, chunksize=2))
            print(f"level {level} {lw}x{lh} {time.time() - started:.0f}s", flush=True)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Image xmlns="http://schemas.microsoft.com/deepzoom/2008"\n'
        f'  Format="jpg" Overlap="0" TileSize="{TILE}">\n'
        f'  <Size Width="{width}" Height="{height}"/>\n'
        "</Image>\n"
    )
    with open(dzi_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(xml)
    report = {
        "width": width,
        "height": height,
        "windows": len(windows),
        "windowsMissing": len(missing),
        "waterWindows": len(water_windows),
        "waterLevelMeters": water_level,
        "lakes": lakes_found,
        "waterShareOfMap": round(water_share, 4),
        "waterFill": "24 m from the shore" if old_water else "to the shore, the model decides where in doubt" if vote else "to the shore",
        "lightWaterWindows": light_windows,
        "drawnMegapixels": round(drawn_px / 1e6),
        "waterOnlyMegapixels": round(filled_px / 1e6),
        "lowerLevelTiles": count,
        "seconds": round(time.time() - started),
    }
    if "--water-only" in sys.argv:
        # the megapixel counts above are then of the blended chunks only
        report["waterOnlyChunks"] = len(jobs)
    with open(os.path.join(map_dir, "blend.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=1)
    print(f"wrote {dzi_path}", flush=True)
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
