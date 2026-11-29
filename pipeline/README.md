# The pipeline that drew the first maps

This folder is the pipeline that drew the first pixel maps of Stockholm, Solna, Sundbyberg and Nacka. It covers every step, from a municipal border to tiles on the web. Now it is open, with the research that made it faster and fixed the water.

It is published as it was used, from the test PC that ran it. It is not a supported tool. To draw a cell for the live map, use `rutor` in [`cli/`](../cli/). The rest of this repository is built on what was learned here.

## What it did

- **16 023 windows drawn**, for two maps of the same four municipalities: one in the first camera direction, one with north up.
- **About 0.0015 dollars a window**, rented cards and the local card together. The whole of Stockholm municipality cost 10.46 dollars on six rented cards.
- **One fix round takes under an hour.** It re-renders the broken source pictures, redraws the windows that sit on them and blends the map again.
- **The blend is repeatable.** With nothing changed, it gives the same tiles byte for byte.

## The chain

1. **Plan.** `scripts/plan_regions.py`, `plan_block.py` and `plan_bands.py` cut a municipality, from its OpenStreetMap border in `renderer/boundary/`, into regions and windows. `scripts/mapgrid.py` holds the grid.
2. **Render.** `renderer/render-shots.ts` and `render-tile.ts` render Google Photorealistic 3D Tiles through Cesium, headless, with a colour pass and a height pass. The camera is in `camera-config.ts` and `grid-config.ts`, and it is the same frame the live map uses today.
3. **Check the renders before drawing.** `scripts/check_shots.py` finds pictures where tiles never loaded in full. `scripts/fill_shot_edges.py` fills the empty edge columns the renderer leaves in north-up pictures.
4. **Redraw.** `diffusion/run_block.py` and `run_fix.py` redraw each 1024 px window as pixel art with Qwen-Image and a style LoRA. `scripts/dispatch.py` and `scripts/vast_fleet.py` spread the windows over rented cards, with a spend cap on each rental.
5. **Blend.** `diffusion/blend_map.py` joins the windows into one map and lays the water.
6. **Cut and publish.** `scripts/make_dzi.py` and `make_webp_tiles.py` cut the deep-zoom pyramid. `scripts/upload_r2.py` uploads it to R2, and `make_site_files.py` writes the files the map reads.

`traffic/` builds the moving layer of roads, rails and ferries from OpenStreetMap. `docs/goteborg/`, `docs/malmo/` and `docs/lidingo-taby/` hold the scripts from those cities' runs.

## The research

The report is [`docs/forskning-5x/rapport.md`](docs/forskning-5x/rapport.md), in Swedish: *What does a 5x better pixel map take?* It measured all 5 278 drawn windows against their renders and compared the method with six other projects. Then it tested the fixes one by one. These are the results that went into the chain.

**Faster, at no cost to the picture.**

- The KV cache was off. Turning it on took one window from 34.3 to 23.6 seconds on an RTX 5070, and from 15.3 to 11.6 seconds on a rented RTX 4090. The picture differs by 1.2 of 255, less than between two runs.
- The map had been decoded in tiles. A whole decode fits on a 12 GB card and gives sharper outlines; the tiled one differed by 9.4 of 255.

Both are now the default in `run_block.py` and `dispatch.py`.

**Water that stays water, and land that stays land.**

The model invents things on water: trees, piers, a second row of houses. Painting the water smooth before the model did not cure windows that are mostly water; the model moved land and invented as much as before. The fix is in the blend instead:

- The fill runs right up to the shore, at full resolution.
- Windows that are mostly water weigh less where a neighbour covers the same ground.

The first version also filled shaded ground at water level, such as low quays, gardens and beaches under trees. Colour and height cannot tell that shade from water in Google's pictures. A shadow needs something to cast it, though. So the rule built into `blend_map.py` is:

1. Ground that passes the water test and has nothing tall, at least 4 m, within 8 m is water.
2. Near tall things, smooth pixels are water only if they connect to open water through smooth pixels.
3. What the pictures cannot decide, the model's own drawing decides. Its water has no red in it.

Checked on 18 random shore pieces from both maps: land the first fill had drowned came back in 13, 4 showed no change, and 1 got a band of lighter shallow water. Nothing invented came back on the water in any of them. The cost is time: a map piece with water blends in 23 seconds instead of 7, and a whole map in 27 to 30 minutes.

**Sharper seams, as an option.** More than half the map is a fade between two to four windows that were drawn apart. Today every window starts from the same noise, so neighbours draw shared ground differently. Fixing the noise to the ground gives neighbours the same noise on the ground they share. On test regions the seam sharpness rose from 0.83 to 0.96 of the window centre, at no extra time. `run_block.py` and `run_fix.py` have it as `--ground-noise`. It is off by default, and the live maps were not redrawn with it. A shared latent for the whole canvas reached 1.01, but took 1.6 times as long. The details are in `docs/forskning-5x/e1/`.

## What is not here

- **No pictures.** The renders, tiles and the comparison pictures in the reports are made from Google's 3D tiles, and some of the comparisons come from a non-commercial LoRA. The reports still name the files they showed.
- **No model weights.** The style LoRA was trained on renders of Google's tiles, so it stays out.
- **No keys.** The scripts read keys from the environment or from a key file you name. Paths with the user name were replaced with `<user>`, and the one rented machine's address with `<ip>`.
- **No copies of other people's code.** The viewer and the old site carried copies of OpenSeadragon, MapLibre and the karta.opensverige.se interface. The site is in [ai-kartan](https://github.com/opensverige/ai-kartan), and the tile Worker is its own repository.
- **No run state.** That means the lists of rented machines, the per-region work files and the logs.
- **Not the old contribution kit.** `rutor` replaced it.

## Licences

The code and the text here are MIT, like the rest of the repository; see [LICENSE](../LICENSE). Parts of an early version were public under MIT before, until 14 November 2026. Now the whole pipeline is.

What belongs to others keeps its own terms:

- The municipal borders in `renderer/boundary/` and everything read from OpenStreetMap are © OpenStreetMap contributors, under the Open Database License.
- Google's terms apply to what the renderer fetches and to anything made from it. Google's Map Tiles policy does not allow deriving new content from its tiles. Read it and decide for yourself, as [TERMS.md](../TERMS.md) says for the live grid.
- Qwen-Image is under the Qwen Research License, which does not allow commercial use.

## Running it

It ran on Windows with Python 3.11, Node 22 or newer and an NVIDIA card. `requirements.txt` and `package.json` here are the ones it ran with. They are not part of the `rutor` install, and CI does not run this folder. Most scripts say at the top how they are called and what they write. Paths are as they were on the test PC; change them to yours.
