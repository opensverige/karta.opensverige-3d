"""A candidate for fine_alpha in diffusion/blend_map.py: the same test, and the render must be smooth there.

Shadowed ground at the water's level (a low quay under trees or a bridge) is dark blue and at the level,
so the present test fills it. Water in the render is smooth; such ground is not.
"""
import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageFilter
import blend_map as bm

SMOOTH_BOX = 9      # px, 2.25 m
SMOOTH_STD = 2.5    # grey levels of 255
GROW = 9            # px: smooth water may grow this far into pixels that pass the other tests


def local_std(grey, size):
    plane = torch.from_numpy(np.ascontiguousarray(grey))[None, None]
    mean = F.avg_pool2d(plane, size, 1, size // 2, count_include_pad=False)
    square = F.avg_pool2d(plane * plane, size, 1, size // 2, count_include_pad=False)
    return torch.sqrt(torch.clamp(square - mean * mean, min=0))[0, 0].numpy()


def fine_alpha(state, x0, y0, x1, y1):
    margin = bm.FINE_MARGIN
    ax0, ay0 = max(x0 - margin, 0), max(y0 - margin, 0)
    ax1, ay1 = min(x1 + margin, state["width"]), min(y1 + margin, state["height"])
    level = bm.upsample(state["level"], ax0, ay0, ax1, ay1, Image.Resampling.NEAREST).astype(np.float32)
    near = level > 0
    if not near.any():
        return None
    rows, cols = np.flatnonzero(near.any(axis=1)), np.flatnonzero(near.any(axis=0))
    box = (ax0 + int(cols[0]), ay0 + int(rows[0]), ax0 + int(cols[-1]) + 1, ay0 + int(rows[-1]) + 1)
    colour = bm.shots_canvas(state, ax0, ay0, ax1, ay1, "color", "RGB", box)
    high = np.asarray(bm.shots_canvas(state, ax0, ay0, ax1, ay1, "height", "L", box), dtype=np.float32)
    rough = local_std(np.asarray(colour, dtype=np.float32).mean(axis=2), SMOOTH_BOX)
    rgb = np.asarray(colour.filter(ImageFilter.BoxBlur(1)), dtype=np.float32)
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    base = near & (blue > red + 6) & (blue > green - 4) & ((red + green + blue) / 3 < 95) & (np.abs(high - level) <= bm.FINE_LEVEL_SPAN)
    del rgb, red, green, blue, high, level, near
    # smooth water, and what passes the other tests right beside it (the last pixels before the shore are never smooth)
    water = bm.spread(base & (rough < SMOOTH_STD), GROW, True) & base
    water = bm.spread(bm.spread(water, 7, True), 7, False) & base | water  # close glints and pinholes, inside the old test only
    water = bm.spread(bm.spread(water, 5, False), 5, True)  # drop specks
    inner = Image.fromarray((bm.spread(water, 5, False) * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.5))
    return np.asarray(inner.crop((x0 - ax0, y0 - ay0, x1 - ax0, y1 - ay0)), dtype=np.float32) / 255.0
