"""The edit of 13 Nov about 10:50: a grid can say that teal is sea ("tealSea" in scripts/mapgrid.py GRIDS).

usage: python docs/malmo/edit_teal_sea.py      (run once; kept as the record of what changed)

Why: in Gothenburg dark blue-green crops lie on low fields beside Nordre älv, so teal that is not smooth is
taken as crops by the water rules. Off Malmö the sea itself is teal and rippled (dark teal further out, pale
teal over the sandy shallows south of the bridge), at 33 to 36 m, and Malmö's fields lie at 43 m and more.
A trial of 14 windows there (docs/malmo/prov-grund.jpg) showed the model drawing that sea as green ground,
with the fill only on the darker water. With "tealSea" the teal test is not applied; nothing changes for a
grid without it.
"""
import os

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"


def edit(rel, pairs):
    path = os.path.join(ROOT, rel)
    s = open(path, encoding="utf-8").read()
    for old, new in pairs:
        if s.count(old) != 1:
            raise SystemExit(f"{rel}: matches {s.count(old)} times: {old[:80]!r}")
        s = s.replace(old, new)
    open(path, "w", encoding="utf-8", newline="\n").write(s)
    print("edited", rel)


edit("scripts/plan_block.py", [
    (
        "GROW_REACH = 150  # cells (300 m): how far from water found by colour the height rule below looks for its level\n",
        "GROW_REACH = 150  # cells (300 m): how far from water found by colour the height rule below looks for its level\n"
        "# Set by the caller for a grid with \"tealSea\" (scripts/mapgrid.py; Malmö): teal that is not smooth is then\n"
        "# sea like any other, not crops. Off Malmö the sea is teal and rippled; its fields lie 8 m higher.\n"
        "TEAL_IS_SEA = False\n",
    ),
    (
        "    not_crops = ~is_teal | smooth_cells(np.stack([red, green, blue], axis=2))\n",
        "    not_crops = ~is_teal | smooth_cells(np.stack([red, green, blue], axis=2))\n"
        "    if TEAL_IS_SEA:\n"
        "        not_crops = np.ones(high.shape, dtype=bool)\n",
    ),
    (
        "    sea = (dark_blue & lowland & (~is_teal | smooth)) | calm_body | plain_blue\n",
        "    if TEAL_IS_SEA:\n"
        "        is_teal = np.zeros(low.shape, dtype=bool)\n"
        "    sea = (dark_blue & lowland & (~is_teal | smooth)) | calm_body | plain_blue\n",
    ),
])

edit("scripts/mapgrid.py", [
    (
        "\"anchor\": (-16, 12), \"region0\": (0, 0), \"reuse\": None, \"groundNoise\": True, \"seaGrow\": 38},\n",
        "\"anchor\": (-16, 12), \"region0\": (0, 0), \"reuse\": None, \"groundNoise\": True, \"seaGrow\": 38, \"tealSea\": True},\n",
    ),
    (
        "        self.sea_grow = spec.get(\"seaGrow\", 0)\n",
        "        self.sea_grow = spec.get(\"seaGrow\", 0)\n"
        "        # \"tealSea\": the water rules take teal that is not smooth as sea, not as crops (plan_block.TEAL_IS_SEA)\n"
        "        self.teal_sea = bool(spec.get(\"tealSea\", False))\n",
    ),
])

edit("scripts/plan_regions.py", [
    (
        "    mask, level = water_mask(color, height, layout.sea_grow)\n",
        "    import plan_block\n\n"
        "    plan_block.TEAL_IS_SEA = layout.teal_sea\n"
        "    mask, level = water_mask(color, height, layout.sea_grow)\n",
    ),
])

edit("scripts/plan_fix.py", [
    (
        "        mask, level = water_mask(colour, height, layout.sea_grow)\n",
        "        import plan_block\n\n"
        "        plan_block.TEAL_IS_SEA = layout.teal_sea\n"
        "        mask, level = water_mask(colour, height, layout.sea_grow)\n",
    ),
])

edit("diffusion/blend_map.py", [
    (
        "def init_worker(map_dir, top_dir, width, height, grid_dir, cmin=0, rmax=0, old_water=True, vote=True, sea_grow=False):\n",
        "def init_worker(map_dir, top_dir, width, height, grid_dir, cmin=0, rmax=0, old_water=True, vote=True, sea_grow=False, teal_sea=False):\n"
        "    if teal_sea:\n"
        "        # a grid whose sea is teal (Malmö): the plan's rule and by_height() below do not take teal as crops\n"
        "        import plan_block\n\n"
        "        plan_block.TEAL_IS_SEA = True\n",
    ),
    (
        "cmin=cmin, rmax=rmax, old_water=old_water, vote=vote, sea_grow=sea_grow)",
        "cmin=cmin, rmax=rmax, old_water=old_water, vote=vote, sea_grow=sea_grow, teal_sea=teal_sea)",
    ),
    (
        "layout.rmax, old_water, vote, layout.sea_grow)) as pool:",
        "layout.rmax, old_water, vote, layout.sea_grow, layout.teal_sea)) as pool:",
    ),
    (
        "    is_teal = (green - red > 19) & (blue - green < 12)\n"
        "    # as the plan's rule since 08:20: not blue means dark or glint-white; teal is crops only where not smooth\n",
        "    is_teal = (green - red > 19) & (blue - green < 12)\n"
        "    if _state.get(\"teal_sea\"):\n"
        "        is_teal = np.zeros(is_teal.shape, dtype=bool)\n"
        "    # as the plan's rule since 08:20: not blue means dark or glint-white; teal is crops only where not smooth\n",
    ),
])
