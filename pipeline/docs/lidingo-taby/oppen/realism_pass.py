"""Two passes on a 2 x 2 window group of an open render: first the base model without the style LoRA
turns the flat render into something like an aerial photograph (what it knows of photographs, no
Google data), then the map's own recipe redraws that in the pixel style. Laid beside the Google
colour and the drawn map at the same place.

usage: python realism_pass.py <map dir name> <x0> <y0> <open colour png> <name> [strength]
       strength: how much of the first pass's start is noise (0.5 to 0.8), default 0.65
"""
from __future__ import annotations

import os
import sys
import time

import torch
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "diffusion"))
sys.path.insert(0, HERE)
import rita_och_jamfor as base  # noqa: E402
import rita_och_jamfor_karta as karta  # noqa: E402

WIN, SIZE, OFFS = base.WIN, base.SIZE, base.OFFS
# Gustaf's rule for every prompt in this project: no words about roofs, tile, orange or clay
PHOTO_PROMPT = (
    "Photorealistic oblique aerial photograph of a Swedish town in summer, taken from a plane at 45 degrees, "
    "sharp detailed buildings with windows, chimneys and balconies, leafy deciduous trees with full canopies, "
    "lawns, hedges, parked cars, bright sunny summer day, vivid fresh colours, soft shadows, keeping every road, building and tree in place"
)
PHOTO_NEGATIVE = "cartoon, flat colours, toy, 3d model, low poly, blurry, text, watermark"


def photo_pass(pipe, run_block, tile, strength, latents=None):
    """The base model with the style LoRA switched off, started from the render with some noise."""
    pipe.set_adapters(["mndf"], adapter_weights=[0.0])
    # the model takes the render as the picture to edit (as the pixel pass does), not as a start to
    # add noise to, so there is no strength to set here; "strength" is kept for a later img2img try
    steps = run_block.FULL_SIGMAS[:run_block.NUM_INFERENCE_STEPS]
    result = pipe(prompt=PHOTO_PROMPT, negative_prompt=PHOTO_NEGATIVE, image=tile, width=WIN, height=WIN, output_resolution=WIN,
                  sigmas=steps, true_cfg_scale=1.0, use_kv_cache=True,
                  **({"latents": latents} if latents is not None else {"generator": torch.Generator(device="cpu").manual_seed(11)}))
    pipe.set_adapters(["mndf"], adapter_weights=[run_block.SCALE])
    return result.images[0].convert("RGB").resize((WIN, WIN), Image.Resampling.LANCZOS)


def main():
    map_name, x0, y0, source_path, name = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5]
    strength = float(sys.argv[6]) if len(sys.argv) > 6 and not sys.argv[6].startswith("--") else 0.65
    folder, block = karta.region_at(map_name, x0, y0)
    ox, oy = block["offset"]["x"], block["offset"]["y"]
    colour = Image.open(os.path.join(folder, "color.png")).convert("RGB").crop((x0 - ox, y0 - oy, x0 - ox + SIZE, y0 - oy + SIZE))
    old = base.blend([Image.open(os.path.join(folder, "windows", f"w_{x0 - ox + dx}_{y0 - oy + dy}.png")).convert("RGB") for dx, dy in OFFS])
    source = Image.open(source_path).convert("RGB")
    import run_block

    pipe = run_block.load_pipe(local_only=True, model=os.environ.get("SIMCITY_MODEL"))
    # --markbrus: both passes start from the noise of the window's place, so neighbours agree where they overlap
    ground = bool(block.get("groundNoise")) or "--markbrus" in sys.argv or "--bara-foto" in sys.argv
    noise = run_block.recipe_noise(pipe, WIN) if ground else None
    started = time.time()
    photos, drawn = [], []
    for dx, dy in OFFS:
        tile = source.crop((dx, dy, dx + WIN, dy + WIN))
        latents = run_block.ground_latents(noise, ox + (x0 - ox + dx), oy + (y0 - oy + dy), pipe.vae_scale_factor) if ground else None
        photo = photo_pass(pipe, run_block, tile, strength, latents)
        photos.append(photo)
        # --bara-foto: the ground noise in the photo pass only; the pixel pass from the seed, as the Stockholm maps
        drawn.append(run_block.draw_window(pipe, photo, WIN, True, None if "--bara-foto" in sys.argv else latents))
        print(f"window {len(drawn)}/4 {time.time() - started:.0f}s", flush=True)
    photo_all, new = base.blend(photos), base.blend(drawn)
    out_dir = os.path.join(HERE, "resultat")
    photo_all.save(os.path.join(out_dir, f"{name}-foto.png"))
    new.save(os.path.join(out_dir, f"{name}-ritad.png"))
    panels = [base.label(colour, "Google: färg"), base.label(old, "Google: ritad (kartan i dag)"),
              base.label(photo_all, "Öppen data, gjord fotorealistisk"), base.label(new, "Öppen data: ritad")]
    half = [p.resize((SIZE // 2, SIZE // 2), Image.Resampling.LANCZOS) for p in panels]
    sheet = Image.new("RGB", (SIZE + 8, SIZE + 8), (255, 255, 255))
    for i, p in enumerate(half):
        sheet.paste(p, ((i % 2) * (SIZE // 2 + 8), (i // 2) * (SIZE // 2 + 8)))
    sheet.save(os.path.join(out_dir, f"{name}-jamforelse.jpg"), quality=90)
    print("saved", name, f"{(time.time() - started) / 4:.0f}s per window (both passes)", flush=True)


if __name__ == "__main__":
    main()
