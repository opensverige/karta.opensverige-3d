"""The blend's half of the water edits of 13 Nov about 08:20 (docs/goteborg/edit_water_0820.py applied the
plan's half, scripts/plan_block.py, and stopped at diffusion/blend_map.py over an indentation).

usage: python docs/goteborg/edit_water_0820_blend.py      (run once; kept as the record of what changed)
The file as it was: docs/goteborg/before-13nov/blend_map-0808.py. Every replacement must match exactly once.
"""
import os

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
path = os.path.join(ROOT, "diffusion", "blend_map.py")
s = open(path, encoding="utf-8").read()


def sub(old, new):
    global s
    if s.count(old) != 1:
        raise SystemExit(f"matches {s.count(old)} times: {old[:70]!r}")
    s = s.replace(old, new)


# --- the glint cells come back from the blocks
sub(
    "    water, level = sea_cells(rgb, low, dark_blue, top, lakes=False)\n",
    "    parts = {}\n    water, level = sea_cells(rgb, low, dark_blue, top, lakes=False, parts=parts)\n",
)
sub(
    "    return y0, x0, y1, x1, water[cut].copy(), maybe_lake[cut].copy(), level\n",
    "    glint = parts.get(\"glint\")\n"
    "    glint = glint[cut].copy() if glint is not None else np.zeros((y1 - y0, x1 - x0), dtype=bool)\n"
    "    return y0, x0, y1, x1, water[cut].copy(), maybe_lake[cut].copy(), glint, level\n",
)
sub(
    "    maybe_lake = np.zeros((rows, cols), dtype=bool)\n    levels = []\n"
    "    for y0, x0, y1, x1, water, lake, level in pool.imap_unordered(sea_block, jobs()):\n"
    "        sea[y0:y1, x0:x1] = water\n        maybe_lake[y0:y1, x0:x1] = lake\n",
    "    maybe_lake = np.zeros((rows, cols), dtype=bool)\n    glint = np.zeros((rows, cols), dtype=bool)\n    levels = []\n"
    "    for y0, x0, y1, x1, water, lake, shine, level in pool.imap_unordered(sea_block, jobs()):\n"
    "        sea[y0:y1, x0:x1] = water\n        maybe_lake[y0:y1, x0:x1] = lake\n        glint[y0:y1, x0:x1] = shine\n",
)
sub(
    "    return sea & covered, sea_level, maybe_lake & covered\n",
    "    return sea & covered, sea_level, maybe_lake & covered, glint & covered\n",
)
sub(
    "                sea, sea_level, maybe_lake = sea_canvas(colour_small, height_small, covered_small, float(layout.sea_grow), pool)\n",
    "                sea, sea_level, maybe_lake, glint = sea_canvas(colour_small, height_small, covered_small, float(layout.sea_grow), pool)\n",
)
sub(
    "                water, water_level, lake_records = canvas_water(colour_small, height_small, covered_small, (sea, sea_level, maybe_lake))\n"
    "                del sea, maybe_lake\n",
    "                water, water_level, lake_records = canvas_water(colour_small, height_small, covered_small, (sea, sea_level, maybe_lake))\n"
    "                # Where the sea is sun glint, Google's surface is bumpy (35 to 45 m where the water stands at 36),\n"
    "                # so no test of a pixel's height holds there. The mask's water within 16 m of a glint cell is\n"
    "                # filled as the mask has it (glint-small.png, read by blend_chunk()).\n"
    "                Image.fromarray(((water & spread(glint, 17, True)) * 255).astype(np.uint8), \"L\").save(os.path.join(map_dir, \"glint-small.png\"), compress_level=3)\n"
    "                del sea, maybe_lake, glint\n",
)
# --- the chunk reads the glint map
sub(
    "        _state[\"weight\"] = window_weight()\n",
    "        glint_path = os.path.join(_state[\"map_dir\"], \"glint-small.png\")\n"
    "        if _state.get(\"sea_grow\") and os.path.exists(glint_path):\n"
    "            image = Image.open(glint_path)\n"
    "            image.load()\n"
    "            _state[\"glint\"] = image\n"
    "        _state[\"weight\"] = window_weight()\n",
)
sub(
    "        if state.get(\"sea_grow\"):\n            alpha = grow_fill(alpha[..., 0], image)[..., None]\n",
    "        if state.get(\"sea_grow\"):\n"
    "            if \"glint\" in state:\n"
    "                zone = upsample(state[\"glint\"], bx0, by0, bx1, by1, Image.Resampling.BILINEAR).astype(np.float32) / 255.0\n"
    "                alpha = np.maximum(alpha, np.clip((zone - 0.35) / 0.3, 0.0, 1.0)[..., None])\n"
    "                del zone\n"
    "            alpha = grow_fill(alpha[..., 0], image)[..., None]\n",
)
# --- the fill follows the model's own water further
sub(
    "GROW_FILL_ROUNDS = 30  # steps of 8 px (2 m) the fill is carried into the model's own water: 60 m\n"
    "GROW_MARGIN = 256  # px read around a chunk for that: the reach (240 px) and the boxes at the rim\n",
    "GROW_FILL_ROUNDS = 60  # steps of 8 px (2 m) the fill is carried into the model's own water: 120 m (60 m until 08:20)\n"
    "GROW_MARGIN = 512  # px read around a chunk for that: the reach (480 px) and the boxes at the rim\n",
)
# --- the test of a pixel by its height
sub(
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
)
open(path, "w", encoding="utf-8", newline="\n").write(s)
print("edited diffusion/blend_map.py")
