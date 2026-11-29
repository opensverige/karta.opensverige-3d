"""Fill the sliver without ground that the renderer sometimes leaves along a side of a grid shot.

usage: python scripts/fill_shot_edges.py <shots json> <out grid dir> [--min 20]

Reads   the shots of the grid folder the shot list names (renderer/output/grid or grid-north)
Writes  into <out grid dir>, for every shot with such a sliver: shot_<c>_<r>-color.png,
        shot_<c>_<r>-height.png and shot_<c>_<r>.json (the shot's own, with "edgeFilled" added:
        per side the runs of rows that were filled and how deep). Nothing in the grid folder is
        touched; scripts/plan_fix.py and scripts/apply_fix.py take it from there.

What it mends: along the left or right side of some north-up shots the outermost 1 to 8 columns
have no ground on a run of rows (height 0, the backdrop's colour), though the ground goes on in the
neighbouring shot. The model draws that as a thin dark line. A px counts when its side px has
height 0 and the px 8 further in has ground; a side is mended when it has --min such px or more.
Each such row is filled from the first px with ground in the same row (or column, for top and
bottom), colour and height.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mapgrid import Layout  # noqa: E402

REACH = 8


def runs(indices):
    """Sorted indices as [first, last] runs."""
    out = []
    for value in indices:
        value = int(value)
        if out and value == out[-1][1] + 1:
            out[-1][1] = value
        else:
            out.append([value, value])
    return out


def fill_side(colour, height, least):
    """Fill the left side of the given views (rows x columns x channels) in place. Returns (rows filled, deepest gap)."""
    high = height[..., 0]
    gap = np.flatnonzero((high[:, 0] == 0) & (high[:, REACH] > 0))
    if len(gap) < least:
        return [], 0
    deepest = 0
    for row in gap:
        depth = int(np.argmax(high[row, : REACH + 1] > 0))  # the first px with ground
        colour[row, :depth] = colour[row, depth]
        height[row, :depth] = height[row, depth]
        deepest = max(deepest, depth)
    return gap, deepest


def main():
    args = [value for value in sys.argv[1:] if not value.startswith("--")]
    least = int(sys.argv[sys.argv.index("--min") + 1]) if "--min" in sys.argv else 20
    if "--min" in sys.argv:
        args.remove(str(least))
    if len(args) != 2:
        raise SystemExit("usage: fill_shot_edges.py <shots json> <out grid dir> [--min 20]")
    layout = Layout(os.path.abspath(args[0]))
    out_dir = os.path.abspath(args[1])
    os.makedirs(out_dir, exist_ok=True)
    mended = 0
    for name in sorted(n[: -len("-height.png")] for n in os.listdir(layout.grid_dir) if n.endswith("-height.png")):
        # the files keep their own form: the renderer writes the height as grey in an RGB file and the colour as RGBA
        source = Image.open(os.path.join(layout.grid_dir, name + "-height.png"))
        height_mode = source.mode
        height = np.array(source)
        if height.ndim == 2:
            height = height[..., None]
        high = height[..., 0]
        if not ((high[:, 0] == 0).any() or (high[:, -1] == 0).any() or (high[0] == 0).any() or (high[-1] == 0).any()):
            continue
        source = Image.open(os.path.join(layout.grid_dir, name + "-color.png"))
        colour_mode = source.mode
        colour = np.array(source)
        found = {}
        views = {
            "left": (colour, height),
            "right": (colour[:, ::-1], height[:, ::-1]),
            "top": (colour.transpose(1, 0, 2), height.transpose(1, 0, 2)),
            "bottom": (colour.transpose(1, 0, 2)[:, ::-1], height.transpose(1, 0, 2)[:, ::-1]),
        }
        for side, (cview, hview) in views.items():
            rows, deepest = fill_side(cview, hview, least)
            if len(rows):
                found[side] = {"px": int(len(rows)), "deepest": deepest, "runs": runs(rows)}
        if not found:
            continue
        meta = json.load(open(os.path.join(layout.grid_dir, name + ".json"), encoding="utf-8"))
        meta["edgeFilled"] = found
        Image.fromarray(colour, colour_mode).save(os.path.join(out_dir, name + "-color.png"))
        Image.fromarray(height[..., 0] if height_mode == "L" else height, height_mode).save(os.path.join(out_dir, name + "-height.png"))
        with open(os.path.join(out_dir, name + ".json"), "w", encoding="utf-8") as handle:
            handle.write(json.dumps(meta, indent=2) + "\n")
        mended += 1
        print(name + ": " + ", ".join(f"{side} {v['px']} px in {len(v['runs'])} runs, at most {v['deepest']} deep" for side, v in found.items()), flush=True)
    print(f"{mended} shots written to {out_dir}")


if __name__ == "__main__":
    main()
