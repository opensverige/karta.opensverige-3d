"""Make Malmö copies of the helper scripts written for Gothenburg (docs/goteborg/) by replacing the names.

usage: python docs/malmo/make_copies.py <script> [<script> ...]
"goteborg" becomes "malmo" everywhere (grid id, shot folder, border folder, map folder, docs folder); the
sea's top height, which the Gothenburg scripts have as the number 38, is read from scripts/mapgrid.py; and a
script that uses the water rule of scripts/plan_block.py is told that Malmö's sea is teal ("tealSea").
"""
import os
import sys

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
SEA_TOP_LINES = (
    "from mapgrid import GRIDS  # noqa: E402\n"
    "\n"
    "SEA_TOP = GRIDS[\"malmo-grid-north\"].get(\"seaGrow\", 0)  # the highest the sea stands in this grid's shots\n"
)
TEAL_LINES = (
    "import plan_block  # noqa: E402\n"
    "\n"
    "plan_block.TEAL_IS_SEA = True  # \"tealSea\" of malmo-grid-north in scripts/mapgrid.py\n"
)
PLAN_BLOCK_IMPORTS = (
    "from plan_block import water_cells  # noqa: E402\n",
    "from plan_block import WATER_WINDOW_SHARE, water_mask  # noqa: E402\n",
)

for name in sys.argv[1:]:
    s = open(os.path.join(ROOT, "docs", "goteborg", name), encoding="utf-8").read()
    s = s.replace("goteborg", "malmo").replace("Gothenburg", "Malmö")
    for marker in PLAN_BLOCK_IMPORTS:
        if marker in s:
            extra = TEAL_LINES
            if ", 38)" in s:
                s = s.replace(", 38)", ", SEA_TOP)")
                extra = SEA_TOP_LINES + extra
            s = s.replace(marker, marker + extra, 1)
            break
    else:
        if ", 38)" in s:
            raise SystemExit(f"{name}: has the sea's height as a number and no import to hang its replacement on")
    with open(os.path.join(ROOT, "docs", "malmo", name), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(s)
    print("copied", name)
