"""The first direction's trial has two changes at once; this takes them apart on 16 windows.

usage: python docs/forskning-5x/e1/regionprov/region_control.py      (after the control windows are drawn; CPU only)

The map's windows of region-2-8 were drawn on 10 Nov, before run_block.py got the KV cache and the decode in one
piece (11 Nov 08:54). The trial region is drawn with today's run_block.py and --ground-noise. So "map against new"
there is old decode against new decode AND the same noise in every window against noise fixed to the ground.
prov-forsta-kontroll holds 4 x 4 of the region's windows (industry and the railway yard) drawn with today's
run_block.py and the option off: today's decode, the map's way of starting. Three versions of the same 16 windows:

  old      the map's windows (10 Nov: tiled decode, no KV cache, every window from the same noise)
  control  today's run_block.py, option off (decode in one piece, KV cache, every window from the same noise)
  ground   today's run_block.py --ground-noise

Prints and writes kontroll-forsta.json: what the decode and cache change (old against control), what the noise
changes (control against ground), and pair_job()'s softnessMid and difference on the 24 pairs for all three.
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
from e1_measure import pair_arrays  # noqa: E402

STEP = rl.STEP


def main():
    trial = rl.Trial("forsta")
    control_dir = os.path.join(HERE, "prov-forsta-kontroll", "windows")
    block = json.load(open(os.path.join(HERE, "prov-forsta-kontroll", "block.json"), encoding="utf-8"))
    places = [(e["x"], e["y"]) for e in block["windows"]]

    def load(folder):
        return {p: np.asarray(Image.open(os.path.join(folder, f"w_{p[0]}_{p[1]}.png")).convert("RGB"), dtype=np.float32) for p in places}

    versions = {"old": load(os.path.join(trial.dir, "map")), "control": load(control_dir), "ground": load(os.path.join(trial.dir, "windows"))}
    energy = {name: {p: float(mb.grad(mb.luma(w)).mean()) for p, w in windows.items()} for name, windows in versions.items()}
    result = {"windows": len(places)}
    for a, b in (("old", "control"), ("control", "ground"), ("old", "ground")):
        rows = []
        for p in places:
            shift = trial.shift(p[0] + trial.x0, p[1] + trial.y0)
            rows.append({"x": p[0], "y": p[1], "shift": list(shift), "meanDifference": float(np.abs(versions[a][p] - versions[b][p]).mean()), "edgeEnergyRatio": energy[b][p] / energy[a][p]})
        moved = [r for r in rows if r["shift"] != [0, 0]]
        result[f"{a}->{b}"] = {
            "meanDifference": round(float(np.mean([r["meanDifference"] for r in rows])), 2),
            "meanDifferenceShiftZero": [round(r["meanDifference"], 2) for r in rows if r["shift"] == [0, 0]],
            "edgeEnergyRatio": round(float(np.mean([r["edgeEnergyRatio"] for r in rows])), 4),
            "edgeEnergyRatioShifted": round(float(np.mean([r["edgeEnergyRatio"] for r in moved])), 4),
            "edgeEnergyRatioRange": [round(min(r["edgeEnergyRatio"] for r in rows), 4), round(max(r["edgeEnergyRatio"] for r in rows), 4)],
        }
    for name, windows in versions.items():
        rows = []
        for (x, y) in places:
            if (x + STEP, y) in windows:
                rows.append(pair_arrays(windows[(x, y)], windows[(x + STEP, y)]))
            if (x, y + STEP) in windows:
                top, bottom = (np.ascontiguousarray(windows[k].transpose(1, 0, 2)) for k in ((x, y), (x, y + STEP)))
                rows.append(pair_arrays(top, bottom))
        result[name] = {
            "pairs": len(rows),
            "softnessMid": round(float(np.mean([r["softnessMid"] for r in rows])), 4),
            "softnessMidRange": [round(min(r["softnessMid"] for r in rows), 4), round(max(r["softnessMid"] for r in rows), 4)],
            "disagree": round(float(np.mean([r["disagree"] for r in rows])), 2),
            "disagreeWeighted": round(float(np.mean([r["disagreeWeighted"] for r in rows])), 2),
            "edgeEnergy": round(float(np.mean(list(energy[name].values()))), 2),
            "flat8Middle": round(float(np.mean([mb.flat_share(w[256:768, 256:768].astype(np.uint8), 8) for w in windows.values()])), 4),
        }
    with open(os.path.join(HERE, "kontroll-forsta.json"), "w", encoding="utf-8") as handle:
        json.dump(result, handle, indent=1)
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
