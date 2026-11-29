"""The edits to the water rules made on 13 Nov about 08:20, after the first blended map was looked at.

usage: python docs/goteborg/edit_water_0820.py      (run once; kept as the record of what changed)
Only the scripts/plan_block.py part was applied from here: the diffusion/blend_map.py part stopped over an
indentation and was applied from docs/goteborg/edit_water_0820_blend.py instead.
The files as they were: docs/goteborg/before-13nov/plan_block-0808.py and blend_map-0808.py.
Every replacement must match exactly once.
"""
import os

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"


def edit(rel, pairs):
    path = os.path.join(ROOT, rel)
    s = open(path, encoding="utf-8").read()
    for old, new in pairs:
        if s.count(old) != 1:
            raise SystemExit(f"{rel}: matches {s.count(old)} times: {old[:70]!r}")
        s = s.replace(old, new)
    open(path, "w", encoding="utf-8", newline="\n").write(s)
    print("edited", rel)


edit("scripts/plan_block.py", [
    ("def grow_by_height(water, rgb, low, top=None):", "def grow_by_height(water, rgb, low, top=None, parts=None):"),
    (
        "    below = known & (high > 0) & (high <= level) & (high >= level - 3) & ~is_green & ~is_brown & ~is_teal\n",
        "    # Since 08:20 on 13 Nov, after the first blended map: a pale grey meadow at the river's height by Nordre\n"
        "    # älv (102, 104, 98) had come in, and the river's own green water there (65, 86, 78) had been left out\n"
        "    # as teal. Water that is not blue is dark (grey under 90) or the white of glint (over 140); what lies\n"
        "    # between and is not bluish is ground. And teal counts as crops only where it is not smooth.\n"
        "    grey = (red + green + blue) / 3\n"
        "    tone = (grey < 90) | (blue > red + 8) | (grey > 140)\n"
        "    not_crops = ~is_teal | smooth_cells(np.stack([red, green, blue], axis=2))\n"
        "    below = known & (high > 0) & (high <= level) & (high >= level - 3) & ~is_green & ~is_brown & not_crops & tone\n",
    ),
    ("    colour = ~is_green & ~is_brown & ~is_teal\n", "    colour = ~is_green & ~is_brown & not_crops\n"),
    (
        "        glint = glint & body.numpy()\n    return grown | far | glint\n",
        "        glint = glint & body.numpy()\n"
        "    if parts is not None:\n"
        "        parts[\"glint\"] = glint  # for the blend: where the mask is to be taken as it stands (blend_map.py)\n"
        "    return grown | far | glint\n",
    ),
    ("def sea_cells(rgb, low, dark_blue, top, lakes=True):", "def sea_cells(rgb, low, dark_blue, top, lakes=True, parts=None):"),
    (
        "    water = grow_by_height(water, rgb, low, top)\n    return tidy_cells(torch.from_numpy(water)).numpy(), level\n",
        "    water = grow_by_height(water, rgb, low, top, parts)\n"
        "    water = tidy_cells(torch.from_numpy(water)).numpy()\n"
        "    if parts is not None and \"glint\" in parts:\n"
        "        parts[\"glint\"] = parts[\"glint\"] & water\n"
        "    return water, level\n",
    ),
])

edit("diffusion/blend_map.py", [
    # --- the glint cells come back from the blocks
    (
        "    water, level = sea_cells(rgb, low, dark_blue, top, lakes=False)\n",
        "    parts = {}\n    water, level = sea_cells(rgb, low, dark_blue, top, lakes=False, parts=parts)\n",
    ),
    (
        "    return y0, x0, y1, x1, water[cut].copy(), maybe_lake[cut].copy(), level\n",
        "    glint = parts.get(\"glint\")\n"
        "    glint = glint[cut].copy() if glint is not None else np.zeros((y1 - y0, x1 - x0), dtype=bool)\n"
        "    return y0, x0, y1, x1, water[cut].copy(), maybe_lake[cut].copy(), glint, level\n",
    ),
    (
        "    maybe_lake = np.zeros((rows, cols), dtype=bool)\n    levels = []\n"
        "    for y0, x0, y1, x1, water, lake, level in pool.imap_unordered(sea_block, jobs()):\n"
        "        sea[y0:y1, x0:x1] = water\n        maybe_lake[y0:y1, x0:x1] = lake\n",
        "    maybe_lake = np.zeros((rows, cols), dtype=bool)\n    glint = np.zeros((rows, cols), dtype=bool)\n    levels = []\n"
        "    for y0, x0, y1, x1, water, lake, shine, level in pool.imap_unordered(sea_block, jobs()):\n"
        "        sea[y0:y1, x0:x1] = water\n        maybe_lake[y0:y1, x0:x1] = lake\n        glint[y0:y1, x0:x1] = shine\n",
    ),
    (
        "    return sea & covered, sea_level, maybe_lake & covered\n",
        "    return sea & covered, sea_level, maybe_lake & covered, glint & covered\n",
    ),
    (
        "    blocks shared out over the pool: the sea, the river and the lagoons by colour, smoothness and height,\n"
        "    and water of other colours at their level. Returns the sea mask, the most common level of the low\n"
        "    water, and the cells that may be a lake (canvas_water() tests each lake on its own).\n",
        "    blocks shared out over the pool: the sea, the river and the lagoons by colour, smoothness and height,\n"
        "    and water of other colours at their level. Returns the sea mask, the most common level of the low\n"
        "    water, the cells that may be a lake (canvas_water() tests each lake on its own), and the cells\n"
        "    that are sun glint.\n",
    ),
    (
        "            sea, sea_level, maybe_lake = sea_canvas(colour_small, height_small, covered_small, float(layout.sea_grow), pool)\n",
        "            sea, sea_level, maybe_lake, glint = sea_canvas(colour_small, height_small, covered_small, float(layout.sea_grow), pool)\n",
    ),
    (
        "            water, water_level, lake_records = canvas_water(colour_small, height_small, covered_small, (sea, sea_level, maybe_lake))\n"
        "            del sea, maybe_lake\n",
        "            water, water_level, lake_records = canvas_water(colour_small, height_small, covered_small, (sea, sea_level, maybe_lake))\n"
        "            # Where the sea is sun glint, Google's surface is bumpy (35 to 45 m where the water stands at 36),\n"
        "            # so no test of a pixel's height holds there. The mask's water within 16 m of a glint cell is\n"
        "            # filled as the mask has it (glint-small.png, read by blend_chunk()).\n"
        "            Image.fromarray(((water & spread(glint, 17, True)) * 255).astype(np.uint8), \"L\").save(os.path.join(map_dir, \"glint-small.png\"), compress_level=3)\n"
        "            del sea, maybe_lake, glint\n",
    ),
    # --- the chunk reads the glint map
    (
        "        _state[\"weight\"] = window_weight()\n",
        "        glint_path = os.path.join(_state[\"map_dir\"], \"glint-small.png\")\n"
        "        if _state.get(\"sea_grow\") and os.path.exists(glint_path):\n"
        "            image = Image.open(glint_path)\n"
        "            image.load()\n"
        "            _state[\"glint\"] = image\n"
        "        _state[\"weight\"] = window_weight()\n",
    ),
    (
        "        if state.get(\"sea_grow\"):\n            alpha = grow_fill(alpha[..., 0], image)[..., None]\n",
        "        if state.get(\"sea_grow\"):\n"
        "            if \"glint\" in state:\n"
        "                zone = upsample(state[\"glint\"], bx0, by0, bx1, by1, Image.Resampling.BILINEAR).astype(np.float32) / 255.0\n"
        "                alpha = np.maximum(alpha, np.clip((zone - 0.35) / 0.3, 0.0, 1.0)[..., None])\n"
        "                del zone\n"
        "            alpha = grow_fill(alpha[..., 0], image)[..., None]\n",
    ),
    # --- the fill follows the model's own water further
    (
        "GROW_FILL_ROUNDS = 30  # steps of 8 px (2 m) the fill is carried into the model's own water: 60 m\n"
        "GROW_MARGIN = 256  # px read around a chunk for that: the reach (240 px) and the boxes at the rim\n",
        "GROW_FILL_ROUNDS = 60  # steps of 8 px (2 m) the fill is carried into the model's own water: 120 m (60 m until 08:20)\n"
        "GROW_MARGIN = 512  # px read around a chunk for that: the reach (480 px) and the boxes at the rim\n",
    ),
    # --- the test of a pixel by its height
    (
        "    grey = (red + green + blue) / 3\n"
        "    is_green = (green - blue > 18) & (green > red + 6)\n"
        "    is_brown = (red - blue > 10) & (grey < 135)\n"
        "    is_teal = (green - red > 19) & (blue - green < 12)\n"
        "    colour = ~is_green & ~is_brown & ~is_teal\n"
        "    if smooth is not None:\n"
        "        colour |= smooth & (grey < 115) & ~is_green & ~is_teal\n"
        "    return (level > 0) & (high > 0) & (high <= level + SEA_GROW_UP) & (high >= level - 3.0) & colour\n",
        "    import torch\n\n"
        "    grey = (red + green + blue) / 3\n"
        "    is_green = (green - blue > 18) & (green > red + 6)\n"
        "    is_brown = (red - blue > 10) & (grey < 135)\n"
        "    is_teal = (green - red > 19) & (blue - green < 12)\n"
        "    # as the plan's rule since 08:20: not blue means dark or glint-white; teal is crops only where not smooth\n"
        "    tone = (grey < 90) | (blue > red + 8) | (grey > 140)\n"
        "    colour = ~is_green & ~is_brown & tone\n"
        "    if smooth is not None:\n"
        "        colour &= ~is_teal | smooth\n"
        "        colour |= smooth & (grey < 115) & ~is_green\n"
        "    else:\n"
        "        colour &= ~is_teal\n"
        "    # The height is read as the mean over 9 px: the model's heights are whole metres, so water standing at\n"
        "    # 36.4 m reads 36 and 37 pixel by pixel, and a test of the single pixel left the fill in dashes. A quay\n"
        "    # a metre over the water reads a whole metre more over the 9 px and stays out.\n"
        "    around = box_mean(torch.from_numpy(np.ascontiguousarray(high, dtype=np.float32))[None, None], 9)[0, 0].numpy()\n"
        "    return (level > 0) & (high > 0) & (around <= level + 0.9 + SEA_GROW_UP) & (around >= level - 3.5) & colour\n",
    ),
    (
        "    `smooth` is given, smooth dark pixels pass whatever their colour unless green (a lagoon of brown water).\"\"\"\n",
        "    `smooth` is given, smooth dark pixels pass whatever their colour unless green (a lagoon of brown water).\"\"\"\n",
    ),
])
