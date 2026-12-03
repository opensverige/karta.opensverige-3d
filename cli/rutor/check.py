"""Quality check for a redrawn cell, run before anything is uploaded.

A redraw passes when it has the source's size, is not blank, black, white or
posterised, differs from the source (it was actually redrawn), lines up with
the source, and keeps the source's open water as water. Alignment is skipped for a source with almost no edges (open water),
and the blank and colour tests for a source that is mostly open water. Every limit is a named constant so calibration changes one line.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rutor.water import SCALE as WATER_SCALE
from rutor.water import looks_like_water, small

if TYPE_CHECKING:
    import numpy as np
    from PIL import Image

SIDE = 1536
CORE = 1024
MIN_BRIGHTNESS_SPREAD = 8.0
MAX_NEAR_BLACK = 0.05
MAX_NEAR_WHITE = 0.05
NEAR_BLACK = 10
NEAR_WHITE = 245
MIN_COLOURS = 2000
MIN_MEAN_DIFFERENCE = 6.0
ALIGN_SCALE = 512
MAX_SHIFT_PX = 4
# Calibrated 2026-11-19 on 100 L4 redraws: correct pairs 0.088 and up, the wrong
# cell 0.011 to 0.018. The limit sits in the gap.
MIN_MATCH_PEAK = 0.04
# Share of the source core with a clear edge (Sobel above EDGE at 512 px). Open water
# has almost none, so there is nothing to align against: 0.020 for a harbour cell,
# 0.039 and up for every cell where the alignment test held.
EDGE = 60.0
MIN_STRUCTURE = 0.03
# Open water in the source must stay water: the model can fill a calm bay with invented
# islands and houses that still line up well enough to pass the alignment test. rutor redraw
# lays water over such a bay (rutor/water.py); this test is what stops one it missed. Measured
# on the whole picture at WATER_SCALE px. Source water is dark and smooth, and either blue or a
# dull grey-green: Google's water in Stora Värtan is about (65, 85, 81), green a little above
# blue, and the first version of this check saw none of it, so ten cells of invented town in
# open water passed. water.looks_like_water says which. The water is shrunk by WATER_SHRINK px
# so a shoreline drawn a little off does not count. A redraw pixel is land when green or red
# stands more than LAND_MARGIN above blue: water drawn dark teal has green 5 to 7 above blue,
# invented trees and roofs 22 and up. Calibrated 2026-12-03 on 57 stockholm-norr redraws with
# water: clean ones 0.00023 and below, ones with invented land 0.0026 (green specks along a
# shore) and up. The limit sits in the gap. Below MIN_WATER of open water there is too little
# to judge.
WATER_SHRINK = 6
LAND_MARGIN = 10
MIN_WATER = 0.05
MAX_WATER_TO_LAND = 0.001
# Open water is rightly even: the model's own water has a brightness spread of 1.4 to 6.7, and
# laid water less. On a cell that is at least MOSTLY_WATER open water the blank and colour tests
# would measure the water, so they are left out; black, white and land in the water still count.
MOSTLY_WATER = 0.5


def _rgb(image: "Image.Image") -> "np.ndarray":
    import numpy as np

    return np.asarray(image.convert("RGB"))


def _core(array: "np.ndarray") -> "np.ndarray":
    start = (SIDE - CORE) // 2
    return array[start : start + CORE, start : start + CORE]


def _luminance(array: "np.ndarray") -> "np.ndarray":
    import numpy as np

    return array.astype(np.float64) @ np.array((0.299, 0.587, 0.114))


def _gradient(array: "np.ndarray") -> "np.ndarray":
    """Sobel gradient magnitude of the core, downscaled for the alignment test."""
    import numpy as np
    from PIL import Image

    small = Image.fromarray(_core(array)).resize((ALIGN_SCALE, ALIGN_SCALE), Image.Resampling.BOX)
    lum = _luminance(np.asarray(small))
    padded = np.pad(lum, 1, mode="edge")
    gx = (
        padded[:-2, 2:] + 2 * padded[1:-1, 2:] + padded[2:, 2:]
        - padded[:-2, :-2] - 2 * padded[1:-1, :-2] - padded[2:, :-2]
    )
    gy = (
        padded[2:, :-2] + 2 * padded[2:, 1:-1] + padded[2:, 2:]
        - padded[:-2, :-2] - 2 * padded[:-2, 1:-1] - padded[:-2, 2:]
    )
    return np.hypot(gx, gy)


def _shift(source: "np.ndarray", redrawn: "np.ndarray") -> tuple[int, int, float]:
    """Phase correlation: how far the redraw sits from the source, at full size, and the peak height."""
    import numpy as np

    window = np.outer(np.hanning(ALIGN_SCALE), np.hanning(ALIGN_SCALE))
    a = np.fft.fft2((_gradient(source) - _gradient(source).mean()) * window)
    b = np.fft.fft2((_gradient(redrawn) - _gradient(redrawn).mean()) * window)
    cross = b * np.conj(a)
    magnitude = np.abs(cross)
    if not np.any(magnitude > 1e-12):
        return 0, 0, 0.0
    surface = np.real(np.fft.ifft2(cross / np.maximum(magnitude, 1e-12)))
    peak_y, peak_x = np.unravel_index(int(np.argmax(surface)), surface.shape)
    dy = peak_y - ALIGN_SCALE if peak_y > ALIGN_SCALE // 2 else peak_y
    dx = peak_x - ALIGN_SCALE if peak_x > ALIGN_SCALE // 2 else peak_x
    factor = CORE // ALIGN_SCALE
    return int(dx) * factor, int(dy) * factor, float(surface[peak_y, peak_x])


def _water(source: "Image.Image", redrawn: "Image.Image") -> tuple[float, float]:
    """Share of the picture that is open water in the source, and the share of that water the
    redraw turned into something green or brown."""
    import numpy as np

    src, out = small(source), small(redrawn)
    water = looks_like_water(src)
    padded = np.pad(water, WATER_SHRINK, constant_values=False)
    core = water.copy()
    s = WATER_SHRINK
    for dy, dx in ((-s, 0), (s, 0), (0, -s), (0, s)):
        core &= padded[s + dy : s + dy + WATER_SCALE, s + dx : s + dx + WATER_SCALE]
    if not core.any():
        return 0.0, 0.0
    r, g, b = out[..., 0], out[..., 1], out[..., 2]
    land = (g > b + LAND_MARGIN) | (r > b + LAND_MARGIN)
    return float(core.mean()), float((core & land).sum() / core.sum())


def measure(source: "Image.Image", redrawn: "Image.Image") -> dict[str, float]:
    """Every value the check looks at. Sizes must already match."""
    import numpy as np

    src = _rgb(source)
    out = _rgb(redrawn)
    lum = _luminance(out)
    core = _core(out)
    packed = (core[..., 0].astype(np.int64) << 16) | (core[..., 1].astype(np.int64) << 8) | core[..., 2]
    dx, dy, peak = _shift(src, out)
    structure = float((_gradient(src) > EDGE).mean())
    water, water_to_land = _water(source, redrawn)
    return {
        "water": water,
        "water_to_land": water_to_land,
        "structure": structure,
        "brightness_spread": float(lum.std()),
        "near_black": float((lum < NEAR_BLACK).mean()),
        "near_white": float((lum > NEAR_WHITE).mean()),
        "colours": float(np.unique(packed).size),
        "mean_difference": float(np.abs(core.astype(np.int16) - _core(src).astype(np.int16)).mean()),
        "shift_x": float(dx),
        "shift_y": float(dy),
        "match_peak": peak,
    }


def problems(source: "Image.Image", redrawn: "Image.Image") -> list[str]:
    """One sentence per failed check. An empty list means the redraw may be uploaded."""
    if source.size != (SIDE, SIDE) or redrawn.size != source.size:
        return [
            f"wrong size: the redraw is {redrawn.size[0]}x{redrawn.size[1]} and the source "
            f"{source.size[0]}x{source.size[1]}, both must be {SIDE}x{SIDE}"
        ]
    values = measure(source, redrawn)
    found: list[str] = []
    mostly_water = values["water"] >= MOSTLY_WATER
    if values["brightness_spread"] < MIN_BRIGHTNESS_SPREAD and not mostly_water:
        found.append(f"blank: brightness spread {values['brightness_spread']:.1f} (limit {MIN_BRIGHTNESS_SPREAD:.0f})")
    if values["near_black"] >= MAX_NEAR_BLACK:
        found.append(f"too dark: {values['near_black']:.0%} of pixels are near black (limit {MAX_NEAR_BLACK:.0%})")
    if values["near_white"] >= MAX_NEAR_WHITE:
        found.append(f"too bright: {values['near_white']:.0%} of pixels are near white (limit {MAX_NEAR_WHITE:.0%})")
    if values["colours"] < MIN_COLOURS and not mostly_water:
        found.append(f"too few colours: {values['colours']:.0f} in the centre (limit {MIN_COLOURS})")
    if values["mean_difference"] < MIN_MEAN_DIFFERENCE:
        found.append(
            f"not redrawn: mean difference {values['mean_difference']:.1f} from the source "
            f"(limit {MIN_MEAN_DIFFERENCE:.0f})"
        )
    if values["water"] >= MIN_WATER and values["water_to_land"] > MAX_WATER_TO_LAND:
        found.append(
            f"land in the water: {values['water_to_land']:.2%} of the source's open water is drawn "
            f"as land (limit {MAX_WATER_TO_LAND:.1%})"
        )
    if values["structure"] < MIN_STRUCTURE:
        # Mostly water: alignment cannot be measured, the other checks still apply.
        return found
    if abs(values["shift_x"]) > MAX_SHIFT_PX or abs(values["shift_y"]) > MAX_SHIFT_PX:
        found.append(
            f"shifted: {abs(values['shift_x']):.0f} px east-west and {abs(values['shift_y']):.0f} px "
            f"north-south against the source (limit {MAX_SHIFT_PX} px)"
        )
    if values["match_peak"] < MIN_MATCH_PEAK:
        found.append(f"no match with the source: peak {values['match_peak']:.3f} (limit {MIN_MATCH_PEAK})")
    return found
