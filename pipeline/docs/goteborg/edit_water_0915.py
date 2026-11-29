"""The edits to the blend's water made on 13 Nov about 09:15, after the trial blends of 08:50 to 09:09.

usage: python docs/goteborg/edit_water_0915.py      (run once; kept as the record of what changed)
Every replacement must match exactly once.

What and why:
- Torslandaviken, the lagoon of brown water. The plan left its middle out as water windows, so it must be
  filled, and the fill lay in it as blue patches in the model's olive-brown. Now the mask's water at the
  smooth-water class ("calm" cells of scripts/plan_block.py) is filled as the mask has it, like the glint, and
  from there the fill follows the model's own murky water (very smooth, dark, olive or grey-green) to the shore.
- Pinholes in the mask ate large notches out of the fill 24 m from the shore: closed before the pull-back.
- --water-only: blend only the chunks with water near them, into a folder that already holds the other tiles.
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
        "    water = grow_by_height(water, rgb, low, top, parts)\n"
        "    water = tidy_cells(torch.from_numpy(water)).numpy()\n"
        "    if parts is not None and \"glint\" in parts:\n"
        "        parts[\"glint\"] = parts[\"glint\"] & water\n",
        "    water = grow_by_height(water, rgb, low, top, parts)\n"
        "    water = tidy_cells(torch.from_numpy(water)).numpy()\n"
        "    if parts is not None and \"glint\" in parts:\n"
        "        parts[\"glint\"] = parts[\"glint\"] & water\n"
        "    if parts is not None:\n"
        "        parts[\"calm\"] = calm_body & water  # smooth water of any colour: a lagoon (blend_map.py)\n",
    ),
])

edit("diffusion/blend_map.py", [
    # --- the calm cells come back from the blocks beside the glint
    (
        "    glint = parts.get(\"glint\")\n"
        "    glint = glint[cut].copy() if glint is not None else np.zeros((y1 - y0, x1 - x0), dtype=bool)\n"
        "    return y0, x0, y1, x1, water[cut].copy(), maybe_lake[cut].copy(), glint, level\n",
        "    glint = parts.get(\"glint\")\n"
        "    glint = glint[cut].copy() if glint is not None else np.zeros((y1 - y0, x1 - x0), dtype=bool)\n"
        "    calm = parts.get(\"calm\")\n"
        "    calm = calm[cut].copy() if calm is not None else np.zeros((y1 - y0, x1 - x0), dtype=bool)\n"
        "    return y0, x0, y1, x1, water[cut].copy(), maybe_lake[cut].copy(), glint, calm, level\n",
    ),
    (
        "    glint = np.zeros((rows, cols), dtype=bool)\n    levels = []\n"
        "    for y0, x0, y1, x1, water, lake, shine, level in pool.imap_unordered(sea_block, jobs()):\n"
        "        sea[y0:y1, x0:x1] = water\n        maybe_lake[y0:y1, x0:x1] = lake\n        glint[y0:y1, x0:x1] = shine\n",
        "    glint = np.zeros((rows, cols), dtype=bool)\n    calm = np.zeros((rows, cols), dtype=bool)\n    levels = []\n"
        "    for y0, x0, y1, x1, water, lake, shine, still, level in pool.imap_unordered(sea_block, jobs()):\n"
        "        sea[y0:y1, x0:x1] = water\n        maybe_lake[y0:y1, x0:x1] = lake\n        glint[y0:y1, x0:x1] = shine\n        calm[y0:y1, x0:x1] = still\n",
    ),
    (
        "    return sea & covered, sea_level, maybe_lake & covered, glint & covered\n",
        "    return sea & covered, sea_level, maybe_lake & covered, glint & covered, calm & covered\n",
    ),
    (
        "                sea, sea_level, maybe_lake, glint = sea_canvas(colour_small, height_small, covered_small, float(layout.sea_grow), pool)\n",
        "                sea, sea_level, maybe_lake, glint, calm = sea_canvas(colour_small, height_small, covered_small, float(layout.sea_grow), pool)\n",
    ),
    (
        "                Image.fromarray(((water & spread(glint, 17, True)) * 255).astype(np.uint8), \"L\").save(os.path.join(map_dir, \"glint-small.png\"), compress_level=3)\n"
        "                # ... and everything within 150 m of the glint, for grow_fill()\n"
        "                Image.fromarray((spread(glint, 151, True) * 255).astype(np.uint8), \"L\").save(os.path.join(map_dir, \"glint-wide-small.png\"), compress_level=3)\n"
        "                del sea, maybe_lake, glint\n",
        "                # The same for a lagoon of smooth brown water (the \"calm\" cells): its colour is no water colour,\n"
        "                # so the mask is taken as it stands there too.\n"
        "                Image.fromarray(((water & (spread(glint, 17, True) | spread(calm, 17, True))) * 255).astype(np.uint8), \"L\").save(os.path.join(map_dir, \"glint-small.png\"), compress_level=3)\n"
        "                # ... and everything within 150 m of the glint, and within 80 m of the calm cells, for grow_fill()\n"
        "                Image.fromarray((spread(glint, 151, True) * 255).astype(np.uint8), \"L\").save(os.path.join(map_dir, \"glint-wide-small.png\"), compress_level=3)\n"
        "                Image.fromarray((spread(calm, 81, True) * 255).astype(np.uint8), \"L\").save(os.path.join(map_dir, \"murky-wide-small.png\"), compress_level=3)\n"
        "                del sea, maybe_lake, glint, calm\n",
    ),
    # --- pinholes closed before the pull-back
    (
        "            pull = SHORE_PULL_BACK // MASK_SCALE\n"
        "            deep_small = mask_small.filter(ImageFilter.MinFilter(2 * pull + 1)).filter(ImageFilter.GaussianBlur(FEATHER / MASK_SCALE))\n",
        "            pull = SHORE_PULL_BACK // MASK_SCALE\n"
        "            solid = mask_small\n"
        "            if layout.sea_grow:\n"
        "                # holes up to 16 m in the mask (a buoy, a wave, a cell that is not smooth) are closed first, or\n"
        "                # each of them eats a notch 48 m across out of the fill\n"
        "                solid = mask_small.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))\n"
        "            deep_small = solid.filter(ImageFilter.MinFilter(2 * pull + 1)).filter(ImageFilter.GaussianBlur(FEATHER / MASK_SCALE))\n"
        "            del solid\n",
    ),
    # --- the chunk reads the murky zone
    (
        "            _state[\"glint_wide\"] = image\n",
        "            _state[\"glint_wide\"] = image\n"
        "        murky_path = os.path.join(_state[\"map_dir\"], \"murky-wide-small.png\")\n"
        "        if _state.get(\"sea_grow\") and os.path.exists(murky_path):\n"
        "            image = Image.open(murky_path)\n"
        "            image.load()\n"
        "            _state[\"murky_wide\"] = image\n",
    ),
    (
        "            alpha = grow_fill(alpha[..., 0], image, bright)[..., None]\n            del bright\n",
        "            murky = None\n"
        "            if \"murky_wide\" in state:\n"
        "                murky = upsample(state[\"murky_wide\"], bx0, by0, bx1, by1, Image.Resampling.NEAREST) > 0\n"
        "            alpha = grow_fill(alpha[..., 0], image, bright, murky)[..., None]\n"
        "            del bright, murky\n",
    ),
    ("def grow_fill(alpha, image, bright=None):", "def grow_fill(alpha, image, bright=None, murky=None):"),
    (
        "        way |= bright & (cyan | white)\n        del cyan, white\n",
        "        way |= bright & (cyan | white)\n        del cyan, white\n"
        "    if murky is not None and murky.any():\n"
        "        # Near a lagoon of smooth brown water (`murky`, within 80 m of the mask's calm cells): the model\n"
        "        # draws that water olive (93, 101, 64) or dark grey-green (41, 69, 50), perfectly smooth. Meadows\n"
        "        # around it are far greener (green 90 over red) and have grain.\n"
        "        grey = image.mean(axis=2)\n"
        "        still = (local_std(grey, 9) < 2.5) & (grey < 100.0) & (green - red < 40.0) & (green - blue < 50.0) & (red - blue < 45.0)\n"
        "        way |= murky & still\n"
        "        del grey, still\n",
    ),
    # --- --water-only
    (
        "        jobs = [(cx, cy, by_cell.get((cx, cy), [])) for cy in range(math.ceil(height / CHUNK)) for cx in range(math.ceil(width / CHUNK))]\n",
        "        jobs = [(cx, cy, by_cell.get((cx, cy), [])) for cy in range(math.ceil(height / CHUNK)) for cx in range(math.ceil(width / CHUNK))]\n"
        "        if \"--water-only\" in sys.argv:\n"
        "            # Only the chunks with water in or near them (within 800 px: the margins of blend_chunk and of\n"
        "            # the shore test). The out folder must already hold the tiles of the others, from a blend of\n"
        "            # the same windows; a chunk without water comes out the same whatever the water rules are.\n"
        "            near = np.asarray(Image.open(os.path.join(map_dir, \"level-small.png\"))) > 0\n"
        "            near |= np.asarray(Image.open(os.path.join(map_dir, \"deep-small.png\"))) > 0\n"
        "            near |= np.asarray(Image.open(os.path.join(map_dir, \"skipped-small.png\"))) > 0\n"
        "            reach, cell = 800 // MASK_SCALE, CHUNK // MASK_SCALE\n"
        "            wet = [job for job in jobs if near[max(job[1] * cell - reach, 0) : (job[1] + 1) * cell + reach, max(job[0] * cell - reach, 0) : (job[0] + 1) * cell + reach].any()]\n"
        "            print(f\"water only: {len(wet)} of {len(jobs)} chunks\", flush=True)\n"
        "            jobs = wet\n"
        "            del near\n",
    ),
    (
        "[--only x0,y0,x1,y1] [--reuse-mask]\")",
        "[--only x0,y0,x1,y1] [--reuse-mask] [--water-only]\")",
    ),
])
