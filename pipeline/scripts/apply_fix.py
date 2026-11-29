"""Put a finished fix into the map: the shots rendered again and the windows drawn again.

usage: python scripts/apply_fix.py <fix name> [--dry-run] [--skip-blocks name,name]

Reads   diffusion/blocks/<fix name>/block.json and windows/, and the fixed shots
Writes  the fixed shots into the grid folder the shot list names, renderer/output/grid or
        grid-north (the old ones go to <that folder>-before-<fix name>/), each new window over the old one (the old
        ones go to windows-before-<fix name>/ beside them), and the colour canvas of every
        block that holds a fixed shot. applied.json in the fix folder lists what was done.

Nothing is blended here. Run diffusion/blend_map.py afterwards.

--skip-blocks leaves the windows and the colour canvas of those blocks alone, for regions a
dispatcher is still drawing; run again without it when they are done. Windows already applied
are not touched twice.
"""
from __future__ import annotations

import json
import os
import shutil
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mapgrid import ROOT, SHOT, Layout, region_blocks  # noqa: E402

Image.MAX_IMAGE_PIXELS = None


def replace_file(source, target):
    shutil.copyfile(source, target + ".tmp")
    os.replace(target + ".tmp", target)


def main():
    args = [value for value in sys.argv[1:] if not value.startswith("--")]
    dry = "--dry-run" in sys.argv
    skip_blocks = set()
    if "--skip-blocks" in sys.argv:
        value = sys.argv[sys.argv.index("--skip-blocks") + 1]
        skip_blocks = set(value.split(","))
        args.remove(value)
    if len(args) != 1:
        raise SystemExit("usage: apply_fix.py <fix name> [--dry-run] [--skip-blocks name,name]")
    fix_name = args[0]
    fix_dir = os.path.join(ROOT, "diffusion", "blocks", fix_name)
    fix = json.load(open(os.path.join(fix_dir, "block.json"), encoding="utf-8"))
    layout = Layout(os.path.join(ROOT, fix["shotsFile"]))
    # the grid folder comes from the shot list: renderer/output/grid, or grid-north for north up
    GRID_DIR = layout.grid_dir
    grid_name = os.path.basename(GRID_DIR)
    fixed_dir = os.path.join(ROOT, fix["fixedGridDir"])
    map_dir = os.path.join(ROOT, "diffusion", "blocks", fix["map"])
    applied_path = os.path.join(fix_dir, "applied.json")
    applied = json.load(open(applied_path, encoding="utf-8")) if os.path.exists(applied_path) else {"shots": [], "windows": [], "canvases": []}

    # "now": "keep" in block.json leaves a window as it is in the map (a redraw that came out worse)
    changed = [entry for entry in fix["windows"] if {entry["now"], entry["was"]} == {"draw", "water"}]
    if any("innerstad" in (entry.get("file") or "") for entry in fix["windows"]):
        print("note: the fix has inner-city windows; the colour canvases of the bands are not updated here", flush=True)
    if changed:
        raise SystemExit(f"{len(changed)} windows change between drawn and water; block.json of their regions must be edited by hand first")
    missing = [entry for entry in fix["windows"] if entry["now"] == "draw" and not os.path.exists(os.path.join(fix_dir, "windows", f"w_{entry['x']}_{entry['y']}.png"))]
    if missing:
        raise SystemExit(f"{len(missing)} windows of the fix are not drawn yet")

    # 1. the shots
    before_grid = os.path.join(ROOT, "renderer", "output", f"{grid_name}-before-{fix_name}")
    for col, row in fix["fixedShots"]:
        name = f"shot_{col}_{row}"
        if name in applied["shots"]:
            continue
        print(f"shot {name}: new files into renderer/output/{grid_name}", flush=True)
        if dry:
            continue
        os.makedirs(before_grid, exist_ok=True)
        for suffix in ("-color.png", "-height.png", ".json"):
            old = os.path.join(GRID_DIR, name + suffix)
            if os.path.exists(old) and not os.path.exists(os.path.join(before_grid, name + suffix)):
                shutil.copyfile(old, os.path.join(before_grid, name + suffix))
        for suffix in ("-color.png", "-height.png"):
            replace_file(os.path.join(fixed_dir, name + suffix), os.path.join(GRID_DIR, name + suffix))
        meta = json.load(open(os.path.join(fixed_dir, name + ".json"), encoding="utf-8"))
        meta["files"] = {"color": os.path.join(GRID_DIR, name + "-color.png"), "height": os.path.join(GRID_DIR, name + "-height.png")}
        meta["renderedAgainFor"] = fix_name
        with open(os.path.join(GRID_DIR, name + ".json.tmp"), "w", encoding="utf-8") as handle:
            handle.write(json.dumps(meta, indent=2) + "\n")
        os.replace(os.path.join(GRID_DIR, name + ".json.tmp"), os.path.join(GRID_DIR, name + ".json"))
        applied["shots"].append(name)

    # 2. the windows
    done = skipped = 0
    for entry in fix["windows"]:
        if entry["now"] != "draw":
            continue
        key = f"{entry['x']},{entry['y']}"
        if key in applied["windows"]:
            continue
        if entry.get("block") in skip_blocks:
            skipped += 1
            continue
        target = os.path.join(ROOT, entry["file"])
        source = os.path.join(fix_dir, "windows", f"w_{entry['x']}_{entry['y']}.png")
        if not dry:
            if os.path.exists(target):
                keep = os.path.join(os.path.dirname(os.path.dirname(target)), f"windows-before-{fix_name}")
                os.makedirs(keep, exist_ok=True)
                if not os.path.exists(os.path.join(keep, os.path.basename(target))):
                    shutil.copyfile(target, os.path.join(keep, os.path.basename(target)))
            replace_file(source, target)
            applied["windows"].append(key)
        done += 1
    print(f"windows put in: {done}, left for later (skipped blocks): {skipped}", flush=True)

    # 3. the colour canvas of every block that holds a fixed shot
    blocks = {block["name"]: block for block in region_blocks(map_dir, layout)}
    for name, block in sorted(blocks.items()):
        if name in skip_blocks or name in applied["canvases"]:
            continue
        canvas_path = os.path.join(block["dir"], "color.png")
        if not os.path.exists(canvas_path):
            continue
        ox, oy = block["offset"]["x"], block["offset"]["y"]
        touching = []
        for col, row in fix["fixedShots"]:
            sx, sy = layout.shot_origin(col, row)
            if sx < ox + block["width"] and sx + SHOT > ox and sy < oy + block["height"] and sy + SHOT > oy:
                touching.append((col, row, sx - ox, sy - oy))
        if not touching:
            continue
        print(f"{name}: colour canvas gets {len(touching)} shot(s)", flush=True)
        if dry:
            continue
        canvas = Image.open(canvas_path).convert("RGB")
        for col, row, x, y in touching:
            canvas.paste(Image.open(os.path.join(fixed_dir, f"shot_{col}_{row}-color.png")).convert("RGB"), (x, y))
        canvas.save(canvas_path + ".tmp", format="PNG", compress_level=4)
        os.replace(canvas_path + ".tmp", canvas_path)
        applied["canvases"].append(name)

    if not dry:
        with open(applied_path, "w", encoding="utf-8") as handle:
            json.dump(applied, handle, indent=1)
    print("dry run, nothing written" if dry else f"wrote {applied_path}")


if __name__ == "__main__":
    main()
