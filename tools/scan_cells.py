#!/usr/bin/env python3
"""Run today's quality check again over every cell this machine has drawn, and list the ones
that would not pass now. Nothing is sent or changed.

    .venv/bin/python tools/scan_cells.py stockholm-norr
    .venv/bin/python tools/scan_cells.py stockholm-norr --all       # every cell, not only the failing

A cell is looked at when work/<sheet>/<col>_<row>.src.png and <col>_<row>.png are both there.
Its state on the map (live, waiting, ...) is read from the public grid, so the list says which
failing cells are already on the map. `dark` is the share of the picture that is near black in
the redraw but not in the source: thin black lines and smears. It is shown, not judged.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "cli"))

from rutor import check  # noqa: E402

DARK = 30
LIGHT = 60


def dark_share(source, redrawn) -> float:
    import numpy as np

    src = np.asarray(source.convert("L"), dtype=np.int16)
    out = np.asarray(redrawn.convert("L"), dtype=np.int16)
    return float(((out < DARK) & (src > LIGHT)).mean())


def states(sheet: str) -> dict[str, str]:
    done = subprocess.run(
        [sys.executable, "-m", "rutor", "grid", sheet, "--json"],
        cwd=ROOT / "cli", capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    try:
        body = json.loads(done.stdout.strip().splitlines()[-1])
        return {f"{c[0]}_{c[1]}": str(c[2]) for c in body["cells"]}
    except (ValueError, KeyError, IndexError, TypeError):
        return {}


def main(argv: list[str] | None = None) -> int:
    from PIL import Image

    parser = argparse.ArgumentParser(description="List drawn cells that today's quality check would not pass.")
    parser.add_argument("sheet")
    parser.add_argument("--all", action="store_true", help="list every cell, not only the failing ones")
    args = parser.parse_args(argv)

    folder = ROOT / "work" / args.sheet
    names = sorted(
        (p.name[: -len(".src.png")] for p in folder.glob("*.src.png") if (folder / p.name.replace(".src.png", ".png")).is_file()),
        key=lambda n: tuple(int(x) for x in n.split("_")) if re.fullmatch(r"\d+_\d+", n) else (1 << 30, 0),
    )
    on_map = states(args.sheet)
    failing = 0
    print(f"{'cell':7} {'state':8} {'water':>6} {'to land':>8} {'dark':>6}  problems")
    for name in names:
        source = Image.open(folder / f"{name}.src.png")
        redrawn = Image.open(folder / f"{name}.png")
        found = check.problems(source, redrawn)
        if not found and not args.all:
            continue
        failing += bool(found)
        values = check.measure(source, redrawn) if source.size == redrawn.size else {"water": 0.0, "water_to_land": 0.0}
        print(
            f"{name:7} {on_map.get(name, '?'):8} {values['water']:6.0%} {values['water_to_land']:8.2%} "
            f"{dark_share(source, redrawn):6.2%}  {'; '.join(found) or 'ok'}"
        )
    print(f"{failing} of {len(names)} drawn cells would not pass the check today.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
