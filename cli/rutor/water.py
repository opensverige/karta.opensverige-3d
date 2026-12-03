"""Open water, found in the source and laid over the redraw where the model drew land on it.

The redraw starts from noise and follows the source where the source shows something. Open water
from edge to edge shows nothing, so the prompt and the style take over and the model draws a town,
islands and piers on it: on stockholm-norr every cell without a shore came out that way, with every
seed tried. Painting the water before the model does not help (test E4 in
pipeline/docs/forskning-5x/rapport.md); the first maps were cured by laying the water after the
model, and this is that step for one cell.

lay() finds the source's open water. Where the model drew it as water, the cell is left exactly as
drawn. Where it drew something else on more than NEEDS of it, all of that water is painted over:
in a colour that follows the source's brightness as the model's own water does, with a faint grain.
The model's drawing stays within INTERIOR of every shore, pier and boat. Everything is measured at
SCALE px and laid at full size, the same way on every machine.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np
    from PIL import Image

SCALE = 384
# A source pixel looks like water when it is smooth (luminance gradient under SMOOTH) and either
# blue, or the dull grey-green of Google's water in Stora Värtan, about (65, 85, 81): blue clearly
# above red, green at most WATER_GREEN above blue, and red more than 1 - WATER_GREY of green.
# Grass and sports turf are as smooth, but far more saturated. Calibrated 2026-12-03 on the 219
# cells drawn on stockholm-norr (see rutor/check.py).
SMOOTH = 6
WATER_GREEN = 16
WATER_GREY = 0.3
# Open water: within GROW_BOX of a place where OPEN_SHARE of an OPEN_BOX box (20 m) looks like
# water. A shadow or a dark roof is never that large and even. From there it grows into connected
# smooth pixels of a looser colour (LOOSE_*), which closes the seams between Google's tiles, whose
# water differs a little in tone, and reaches between the piers of a marina. Measured on all 219
# cells: nothing was found in a cell without water, and nothing on land was taken.
OPEN_BOX = 31
OPEN_SHARE = 0.95
GROW_BOX = 31
GROW_STEPS = 200
LOOSE_ABOVE_RED = 2
LOOSE_GREEN = 24
LOOSE_LUMINANCE = 120
# Google's water has specks a shade greener than the rest, a pixel or two at SCALE. Left out, each
# kept the model's drawing in a disc of INTERIOR around it, and showed as a dark spot in laid water
# (84_4). Open water is closed over gaps up to 2 * CLOSE px (4 m) wide where the source is smooth.
# A boat, a buoy or a pier has an edge, so it is never smooth, and stays out.
CLOSE = 3
# The model's drawing is kept within INTERIOR px (2 m) of anything that is not open water.
INTERIOR = 3
# A redraw pixel is the model's water when blue stands DRAWN_BLUE above red and green at most
# DRAWN_GREEN above blue: its water is blue to dark teal with almost no red, from (2, 49, 110) to
# (40, 94, 102) on the 30 clean cells.
DRAWN_BLUE = 40
DRAWN_GREEN = 15
# The water is laid when the model drew something else on more than NEEDS of the open water away
# from the shore. On the 219 cells: 0.029 % at most where the check passed, 0.73 % and up where it
# found land on the water.
NEEDS = 0.001
# The colour of laid water: per channel, LAY_BASE + LAY_SLOPE * the mean brightness of the source's
# water within LAY_BOX px (42 m). Fitted on the model's own water in the 30 clean cells: brightness
# 55 (Lidingö's dark blue) gives (8, 58, 116), 75 (Stora Värtan) gives (15, 85, 125).
LAY_BASE = (-11.5, -13.5, 92.1)
LAY_SLOPE = (0.355, 1.309, 0.435)
LAY_BOX = 63
GRAIN = 5.0
FEATHER = 6


@dataclass(frozen=True)
class Laid:
    """What lay() found: the share of the cell that is open water, the share of that water the model
    drew as something else, and whether the water was laid."""

    open: float
    drawn_wrong: float
    laid: bool


def small(image: "Image.Image") -> "np.ndarray":
    import numpy as np
    from PIL import Image

    resized = image.convert("RGB").resize((SCALE, SCALE), Image.Resampling.BILINEAR)
    return np.asarray(resized).astype(np.int16)


def _smooth(src: "np.ndarray") -> "np.ndarray":
    import numpy as np

    gy, gx = np.gradient(src.mean(axis=2))
    return np.hypot(gx, gy) < SMOOTH


def looks_like_water(src: "np.ndarray") -> "np.ndarray":
    """Smooth pixels of a source at SCALE px that are blue, or grey-green, and dark: water by colour."""
    r, g, b = src[..., 0], src[..., 1], src[..., 2]
    lum = (r + g + b) / 3
    blue = (b > r + 12) & (b >= g) & (lum < 110)
    # Green is the brightest channel and red the darkest here, so g - r is how much colour it has.
    grey_green = (b > r + 6) & (g >= b) & (g - b < WATER_GREEN) & (g - r < WATER_GREY * g) & (lum < 115)
    return (blue | grey_green) & _smooth(src)


def _loose(src: "np.ndarray") -> "np.ndarray":
    import numpy as np

    r, g, b = src[..., 0], src[..., 1], src[..., 2]
    lum = (r + g + b) / 3
    return (
        (b > r + LOOSE_ABOVE_RED)
        & (g - b < LOOSE_GREEN)
        & (g - r < WATER_GREY * np.maximum(g, 1))
        & (lum < LOOSE_LUMINANCE)
        & _smooth(src)
    )


def _box_mean(plane: "np.ndarray", size: int) -> "np.ndarray":
    """Mean over a size x size box around each pixel, the picture's edge carried outwards."""
    import numpy as np

    half = size // 2
    padded = np.pad(plane.astype(np.float64), half, mode="edge")
    total = np.pad(padded.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    box = total[size:, size:] - total[:-size, size:] - total[size:, :-size] + total[:-size, :-size]
    return box / (size * size)


def _shrink(mask: "np.ndarray", radius: int) -> "np.ndarray":
    """Pixels whose whole disc of the radius is in the mask. Water at the picture's edge goes on."""
    import numpy as np

    height, width = mask.shape
    padded = np.pad(mask, radius, mode="edge")
    inner = mask.copy()
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            if dy * dy + dx * dx <= radius * radius:
                inner &= padded[radius + dy : radius + dy + height, radius + dx : radius + dx + width]
    return inner


def _grow(region: "np.ndarray", allowed: "np.ndarray", steps: int) -> "np.ndarray":
    """region carried, a pixel per step, into the allowed pixels it touches."""
    import numpy as np

    allowed = allowed | region
    for _ in range(steps):
        padded = np.pad(region, 1, mode="edge")
        more = region | padded[:-2, 1:-1] | padded[2:, 1:-1] | padded[1:-1, :-2] | padded[1:-1, 2:]
        more &= allowed
        if np.array_equal(more, region):
            break
        region = more
    return region


def open_water(src: "np.ndarray") -> "np.ndarray":
    """The source's open water, at SCALE px."""
    looks = looks_like_water(src)
    core = _box_mean(looks, OPEN_BOX) >= OPEN_SHARE
    if not core.any():
        return core
    found = looks & (_box_mean(core, GROW_BOX) > 0)
    water = _grow(found, _loose(src), GROW_STEPS)
    # Closing: grown by CLOSE, then shrunk by it, so only gaps narrower than the disc are filled.
    closed = _shrink(~_shrink(~water, CLOSE), CLOSE)
    return water | (closed & _smooth(src))


def drawn_as_water(out: "np.ndarray") -> "np.ndarray":
    """Pixels of a redraw at SCALE px in the model's water colours."""
    r, g, b = out[..., 0], out[..., 1], out[..., 2]
    return (b - r >= DRAWN_BLUE) & (g - b <= DRAWN_GREEN)


def _colour(src: "np.ndarray", water: "np.ndarray", side: int) -> "np.ndarray":
    """The colour of laid water at full size, with its grain."""
    import numpy as np
    from PIL import Image

    lum = src.mean(axis=2)
    share = _box_mean(water, LAY_BOX)
    mean = _box_mean(np.where(water, lum, 0.0), LAY_BOX)
    brightness = np.where(share > 0, mean / np.maximum(share, 1e-9), lum)
    planes = []
    for base, slope in zip(LAY_BASE, LAY_SLOPE):
        plane = np.clip(base + slope * brightness, 0, 255).astype(np.float32)
        planes.append(np.asarray(Image.fromarray(plane).resize((side, side), Image.Resampling.BILINEAR)))
    colour = np.stack(planes, axis=-1)
    ys = (np.arange(side, dtype=np.int64) // 4)[:, None]
    xs = (np.arange(side, dtype=np.int64) // 4)[None, :]
    grain = (((xs * 73856093) ^ (ys * 19349663)) & 255).astype(np.float32) / 255.0 - 0.5
    return colour + grain[..., None] * GRAIN


def lay(source: "Image.Image", redrawn: "Image.Image") -> tuple["Image.Image", Laid]:
    """The redraw with the source's open water laid over it where the model drew land on it.

    Returns the redraw itself, unchanged, when there is no open water or the model drew it as water.
    """
    import numpy as np
    from PIL import Image, ImageFilter

    if source.size != redrawn.size or source.size[0] != source.size[1]:
        return redrawn, Laid(0.0, 0.0, False)
    src = small(source)
    water = open_water(src)
    if not water.any():
        return redrawn, Laid(0.0, 0.0, False)
    inner = _shrink(water, INTERIOR)
    if not inner.any():
        return redrawn, Laid(float(water.mean()), 0.0, False)
    wrong = float((inner & ~drawn_as_water(small(redrawn))).sum() / inner.sum())
    if wrong <= NEEDS:
        return redrawn, Laid(float(water.mean()), wrong, False)
    side = source.size[0]
    mask = Image.fromarray((inner * 255).astype(np.uint8))
    alpha = mask.resize((side, side), Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(FEATHER))
    a = np.asarray(alpha, dtype=np.float32)[..., None] / 255.0
    drawn = np.asarray(redrawn.convert("RGB"), dtype=np.float32)
    out = drawn * (1.0 - a) + _colour(src, water, side) * a
    image = Image.fromarray(np.clip(out, 0, 255).round().astype(np.uint8))
    return image, Laid(float(water.mean()), wrong, True)
