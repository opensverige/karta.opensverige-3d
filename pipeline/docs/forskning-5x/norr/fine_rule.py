"""A second candidate for fine_alpha in diffusion/blend_map.py: today's test, minus rough pixels with something tall close by.

Today's test (near the 1/8 mask, dark blue, at the water's level) also takes shadowed ground at the
water's level: a quay under trees, a garden by the shore. Neither colour nor height tells such
ground from water (docs/run-log.md, 11 Nov). Two things do, together:
- water in the render is smooth (99% of sure water has a grey standard deviation under 2.9 over
  9 x 9 px; 99% of dark blue ground that cannot be water is over 3.3), but water with lily pads,
  shallows over stones and water between boats is rough too, and there is far more of that;
- a shadow needs something that casts it. Rough water in the open has nothing tall near it.
So: smooth pixels are water as before, and a rough pixel is water unless more than TALL_SHARE of
the TALL_BOX around it stands TALL_ABOVE metres or more over the water.
"""
import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageFilter

import blend_map as bm

SMOOTH_BOX = 9      # px, 2.25 m
SMOOTH_STD = 2.5    # grey levels of 255
GROW = 9            # px: smooth water may grow this far into pixels that pass the other tests
TALL_ABOVE = 4.0    # metres over the water level: too high to be water, a tree or a house
TALL_BOX = 65       # px, 16 m
TALL_SHARE = 0.05
ALL_NEAR_TALL = False  # True: every pixel with tall things near is left to the model, smooth ones too
LEVEL_REACH = 6     # cells of the 1/8 map (48 px) the water level is carried onto the ground beside it
MARGIN = 56         # px read around a chunk: the box, and the closing and feather after it


def local_std(grey, size):
    plane = torch.from_numpy(np.ascontiguousarray(grey))[None, None]
    mean = F.avg_pool2d(plane, size, 1, size // 2, count_include_pad=False)
    square = F.avg_pool2d(plane * plane, size, 1, size // 2, count_include_pad=False)
    return torch.sqrt(torch.clamp(square - mean * mean, min=0))[0, 0].numpy()


def box_share(mask, box):
    """Share of True in a box around each pixel, as a row pass and a column pass."""
    plane = torch.from_numpy(np.ascontiguousarray(mask)).float()[None, None]
    plane = F.avg_pool2d(plane, (1, box), 1, (0, box // 2), count_include_pad=False)
    return F.avg_pool2d(plane, (box, 1), 1, (box // 2, 0), count_include_pad=False)[0, 0].numpy()


def levels(small, x0, y0, x1, y1):
    """The water level per pixel of a canvas rectangle, and the same carried out onto the ground beside the water."""
    scale, m = bm.MASK_SCALE, LEVEL_REACH + 2
    sx0, sy0 = max(x0 // scale - m, 0), max(y0 // scale - m, 0)
    sx1, sy1 = min(x1 // scale + m, small.width), min(y1 // scale + m, small.height)
    part = small.crop((sx0, sy0, sx1, sy1))
    wide = part.filter(ImageFilter.MaxFilter(2 * LEVEL_REACH + 1))
    out = []
    for image in (part, wide):
        big = image.resize(((sx1 - sx0) * scale, (sy1 - sy0) * scale), Image.Resampling.NEAREST)
        left, top = x0 - sx0 * scale, y0 - sy0 * scale
        out.append(np.asarray(big.crop((left, top, left + (x1 - x0), top + (y1 - y0))), dtype=np.float32))
    level, around = out
    return level, np.where(level > 0, level, around)


def water_parts(colour, high, level, around):
    """base: today's test before it is tidied. smooth: the smooth part of it, grown a little. shaded: rough, with tall things near."""
    rough = local_std(np.asarray(colour, dtype=np.float32).mean(axis=2), SMOOTH_BOX)
    rgb = np.asarray(colour.filter(ImageFilter.BoxBlur(1)), dtype=np.float32)
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    base = (level > 0) & (blue > red + 6) & (blue > green - 4) & ((red + green + blue) / 3 < 95) & (np.abs(high - level) <= bm.FINE_LEVEL_SPAN)
    smooth = bm.spread(base & (rough < SMOOTH_STD), GROW, True) & base
    tall = (around > 0) & (high - around >= TALL_ABOVE)
    close = base & (box_share(tall, TALL_BOX) > TALL_SHARE)
    if ALL_NEAR_TALL:
        return base, smooth, close  # smooth or not: shaded paving is smooth too
    return base, smooth, close & ~smooth


def tidy(water):
    water = bm.spread(bm.spread(water, 7, True), 7, False)  # close glints and pinholes
    return bm.spread(bm.spread(water, 5, False), 5, True)  # drop specks


def model_water(image):
    """How much a pixel of the model's own drawing is its water colour, 0 to 1.

    The model's water has no red: on sure water in 11 squares of both maps its red is 0 to 5 (12 in one),
    with blue 79 to 163. What it draws on shaded ground is blue-grey with red in it (a shaded yard: red 28).
    """
    red = np.clip((20.0 - image[..., 0]) / 10.0, 0.0, 1.0)
    blue = np.clip((image[..., 2] - image[..., 0] - 55.0) / 20.0, 0.0, 1.0)
    return red * blue


FLOOD_STEP = 7      # px per round: smooth water is followed from the open water in under the tall things
FLOOD_ROUNDS = 22   # 66 px, 16 m
WIDE_MARGIN = 120   # px read around a chunk for the connected variant: flood, box, closing, feather


def fine_alpha_connected(state, x0, y0, x1, y1):
    """Fourth candidate. Returns today's alpha and, 0 to 1, the zone where the model's drawing decides.

    Water for sure: today's test with nothing tall near (open water), and smooth pixels near tall
    things that are joined to the open water through smooth pixels (water under a quay wall, beside
    a bridge, along a wooded shore). Shaded paving is smooth too, but an edge lies between it and
    the water. Everything else that passes today's test is the zone: the render cannot tell there.
    """
    ax0, ay0 = max(x0 - WIDE_MARGIN, 0), max(y0 - WIDE_MARGIN, 0)
    ax1, ay1 = min(x1 + WIDE_MARGIN, state["width"]), min(y1 + WIDE_MARGIN, state["height"])
    level, around = levels(state["level"], ax0, ay0, ax1, ay1)
    if not (level > 0).any():
        return None, None
    reach = around > 0
    rows, cols = np.flatnonzero(reach.any(axis=1)), np.flatnonzero(reach.any(axis=0))
    box = (ax0 + int(cols[0]), ay0 + int(rows[0]), ax0 + int(cols[-1]) + 1, ay0 + int(rows[-1]) + 1)
    colour = bm.shots_canvas(state, ax0, ay0, ax1, ay1, "color", "RGB", box)
    high = np.asarray(bm.shots_canvas(state, ax0, ay0, ax1, ay1, "height", "L", box), dtype=np.float32)
    rough = local_std(np.asarray(colour, dtype=np.float32).mean(axis=2), SMOOTH_BOX)
    rgb = np.asarray(colour.filter(ImageFilter.BoxBlur(1)), dtype=np.float32)
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    base = (level > 0) & (blue > red + 6) & (blue > green - 4) & ((red + green + blue) / 3 < 95) & (np.abs(high - level) <= bm.FINE_LEVEL_SPAN)
    tall = (around > 0) & (high - around >= TALL_ABOVE)
    close = base & (box_share(tall, TALL_BOX) > TALL_SHARE)
    del rgb, red, green, blue, tall
    open_water = base & ~close
    path = close & (rough < SMOOTH_STD)
    joined = open_water
    for _ in range(FLOOD_ROUNDS):
        joined = bm.spread(joined, FLOOD_STEP, True) & (path | open_water)
    sure = open_water | (bm.spread(joined, GROW, True) & base)
    today = tidy(base)
    zone = today & ~tidy(sure)
    cut = lambda picture: np.asarray(picture.crop((x0 - ax0, y0 - ay0, x1 - ax0, y1 - ay0)), dtype=np.float32) / 255.0
    inner = Image.fromarray((bm.spread(today, 5, False) * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.5))
    soft = Image.fromarray((bm.spread(zone, 5, True) * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.5))
    return cut(inner), cut(soft)


def fine_alpha_vote(state, x0, y0, x1, y1):
    """Third candidate. Returns today's alpha and, 0 to 1, where the render cannot tell (rough, tall things near).

    In that zone the model's drawing decides: where it drew water the fill goes in, where it drew
    land its drawing stays. The caller does alpha * (1 - zone * (1 - model_water(drawing))).
    """
    ax0, ay0 = max(x0 - MARGIN, 0), max(y0 - MARGIN, 0)
    ax1, ay1 = min(x1 + MARGIN, state["width"]), min(y1 + MARGIN, state["height"])
    level, around = levels(state["level"], ax0, ay0, ax1, ay1)
    if not (level > 0).any():
        return None, None
    reach = around > 0
    rows, cols = np.flatnonzero(reach.any(axis=1)), np.flatnonzero(reach.any(axis=0))
    box = (ax0 + int(cols[0]), ay0 + int(rows[0]), ax0 + int(cols[-1]) + 1, ay0 + int(rows[-1]) + 1)
    colour = bm.shots_canvas(state, ax0, ay0, ax1, ay1, "color", "RGB", box)
    high = np.asarray(bm.shots_canvas(state, ax0, ay0, ax1, ay1, "height", "L", box), dtype=np.float32)
    base, smooth, shaded = water_parts(colour, high, level, around)
    today = tidy(base)
    zone = today & ~tidy(base & ~shaded)
    cut = lambda picture: np.asarray(picture.crop((x0 - ax0, y0 - ay0, x1 - ax0, y1 - ay0)), dtype=np.float32) / 255.0
    inner = Image.fromarray((bm.spread(today, 5, False) * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.5))
    soft = Image.fromarray((bm.spread(zone, 5, True) * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.5))
    return cut(inner), cut(soft)


def fine_alpha(state, x0, y0, x1, y1):
    ax0, ay0 = max(x0 - MARGIN, 0), max(y0 - MARGIN, 0)
    ax1, ay1 = min(x1 + MARGIN, state["width"]), min(y1 + MARGIN, state["height"])
    level, around = levels(state["level"], ax0, ay0, ax1, ay1)
    near = level > 0
    if not near.any():
        return None
    reach = around > 0
    rows, cols = np.flatnonzero(reach.any(axis=1)), np.flatnonzero(reach.any(axis=0))
    box = (ax0 + int(cols[0]), ay0 + int(rows[0]), ax0 + int(cols[-1]) + 1, ay0 + int(rows[-1]) + 1)
    colour = bm.shots_canvas(state, ax0, ay0, ax1, ay1, "color", "RGB", box)
    high = np.asarray(bm.shots_canvas(state, ax0, ay0, ax1, ay1, "height", "L", box), dtype=np.float32)
    base, smooth, shaded = water_parts(colour, high, level, around)
    water = tidy(base & ~shaded)
    inner = Image.fromarray((bm.spread(water, 5, False) * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.5))
    return np.asarray(inner.crop((x0 - ax0, y0 - ay0, x1 - ax0, y1 - ay0)), dtype=np.float32) / 255.0
