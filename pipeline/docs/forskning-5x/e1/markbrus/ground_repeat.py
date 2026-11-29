"""How large is the part of the picture that repeats with the noise, at coarser scales than single pixels?

usage: python docs/forskning-5x/e1/markbrus/ground_repeat.py      (after ground_blend.py)

ground_measure.py correlates fine detail (the picture minus its 9 x 9 mean) with itself one period away. A grid or
a weave seen from far off would be a repeat in tone over tens or hundreds of px, so here the blend before the fill
is split in three bands (finer than 9 px; 9 to 65 px; 65 to 257 px) and each band is folded: every pixel is averaged
with the pixels a whole number of periods away. What the ground has is different in every period and averages
towards nothing; what comes from the noise is the same in every period and stays. The standard deviation of the
folded band, in grey levels of 255, is given for the true period (768 px for the map's windows, 1024 px for the
noise fixed to the ground) and for periods that are not (their mean, brought to the same number of tiles: what is
left of the ground itself). "repeatingPart" is the first with the second taken away (as variances): the part of
the band that comes back every period.
Writes upprepning-band.json beside this script. CPU only.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.dirname(os.path.dirname(HERE))]
import ground_lib as gl  # noqa: E402
import measure_baseline as mb  # noqa: E402
from ground_measure import box  # noqa: E402

BANDS = {"finer than 9 px": (1, 9), "9 to 65 px": (9, 65), "65 to 257 px": (65, 257)}
TRUE = {"map": 768, "ground": 1024}
OTHERS = (640, 704, 832, 896, 960, 1088, 1152)
SPAN = 3072  # px folded: four periods of 768 and three of 1024, the same area for every period
MARGIN = 128  # px left out at the canvas edge, so the widest box does not reach outside the canvas


def folded_std(band, period):
    """Fold the top-left SPAN x SPAN px at the period (whole periods only) and give the std of the mean tile."""
    n = SPAN // period
    part = band[: n * period, : n * period].reshape(n, period, n, period)
    return float(part.mean(axis=(0, 2)).std()), n * n


def main():
    out = {}
    for canvas in gl.all_canvases():
        row = {}
        for version in gl.VERSIONS:
            luma = mb.luma(np.asarray(Image.open(os.path.join(canvas.dir, f"{version}-model.png")).convert("RGB")))
            row[version] = {}
            for name, (small, large) in BANDS.items():
                band = (luma if small == 1 else box(luma, small)) - box(luma, large)
                band = band[MARGIN : MARGIN + SPAN, MARGIN : MARGIN + SPAN]
                true_std, tiles = folded_std(band, TRUE[version])
                others = [folded_std(band, p)[0] * np.sqrt(folded_std(band, p)[1] / tiles) for p in OTHERS if p != TRUE[version] and p != TRUE["map"] and p != TRUE["ground"]]
                row[version][name] = {
                    "bandStd": round(float(band.std()), 2),
                    "repeatingStd": round(true_std, 2),
                    "atOtherPeriods": round(float(np.mean(others)), 2),
                    "repeatingPart": round(float(np.sqrt(max(true_std**2 - float(np.mean(others)) ** 2, 0.0))), 2),
                    "tilesFolded": tiles,
                }
        out[canvas.name] = row
    with open(os.path.join(HERE, "upprepning-band.json"), "w", encoding="utf-8") as handle:
        json.dump(out, handle, indent=1)
    for name, row in out.items():
        for band in BANDS:
            print(f"{name:7} {band:16}", "  ".join(f"{v}: band {row[v][band]['bandStd']:6.2f} folded {row[v][band]['repeatingStd']:5.2f} (other periods {row[v][band]['atOtherPeriods']:5.2f}, {row[v][band]['tilesFolded']} tiles) repeating part {row[v][band]['repeatingPart']:5.2f}" for v in gl.VERSIONS))


if __name__ == "__main__":
    main()
