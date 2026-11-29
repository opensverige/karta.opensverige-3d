"""E1: how much of the look comes from the starting noise, and a comparison that holds it fixed.

usage: python docs/forskning-5x/e1/e1_noise.py [seeds] [canvas] [tiled]

Found on the way: the recipe starts every window from the same noise (seed 5074, 64 x 64 cells).
A shared latent cannot do that: neighbouring windows overlap, so the canvas has one noise field
and every window gets a different piece of it. The pictures then come out with less edge energy
everywhere, also when a window is drawn alone from its piece of the field (e1_control.py).

seeds   draws windows alone with the shipped recipe (KV cache on) from other seeds, and prints
        edge energy and flat share for each. Writes data/seeds/w_<x>_<y>-seed<n>.png, data/seeds/seeds.json
canvas  draws the nine windows alone with the shipped recipe, each from its piece of the canvas
        noise field (the field e1_joint.py starts from), and blends them: the map's way of
        drawing with the shared latent's noise. Writes data/baseline-canvas-noise/ like e1_baseline.py.
tiled   the same from the recipe's own noise repeated over the canvas (e1_joint.canvas_noise):
        every window has the noise values it has in the map today, and neighbours have the same
        noise on shared ground. Writes data/baseline-tiled-noise/.
"""
from __future__ import annotations

import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "diffusion")]
import e1_joint as joint  # noqa: E402
import e1_lib as lib  # noqa: E402
import measure_baseline as mb  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from PIL import Image  # noqa: E402

recipe = joint.recipe
SEEDS = {(768, 768): [recipe.SEED, 1, 2, 3, 4, 5, 6, 7], (0, 0): [recipe.SEED, 1, 2, 3]}


def draw(pipe, tile, seed=None, latents=None):
    torch.cuda.empty_cache()
    return pipe(
        prompt=recipe.PROMPT,
        negative_prompt=recipe.NEGATIVE,
        image=tile,
        width=lib.WIN,
        height=lib.WIN,
        output_resolution=lib.WIN,
        sigmas=recipe.FULL_SIGMAS[: recipe.NUM_INFERENCE_STEPS],
        true_cfg_scale=recipe.TRUE_CFG_SCALE,
        use_kv_cache=True,
        generator=None if seed is None else torch.Generator(device="cpu").manual_seed(seed),
        latents=latents,
    ).images[0].convert("RGB")


def numbers(image):
    picture = np.asarray(image)
    return round(float(mb.grad(mb.luma(picture)).mean()), 2), round(mb.flat_share(picture[256:768, 256:768], 8), 4)


def main():
    todo = sys.argv[1:] or ["seeds", "canvas"]
    lib.gpu_must_be_free()
    colour = lib.colour_canvas()
    pipe = joint.load_pipe()
    if "seeds" in todo:
        out = os.path.join(lib.DATA, "seeds")
        os.makedirs(out, exist_ok=True)
        rows = []
        for (x, y), seeds in SEEDS.items():
            tile = colour.crop((x, y, x + lib.WIN, y + lib.WIN))
            for seed in seeds:
                image = draw(pipe, tile, seed=seed)
                image.save(os.path.join(out, f"w_{x}_{y}-seed{seed}.png"))
                energy, flat = numbers(image)
                rows.append({"x": x, "y": y, "seed": seed, "edgeEnergy": energy, "flat8Middle": flat})
                print(f"window {x},{y} seed {seed}: edge energy {energy}, flat share of the middle {flat}", flush=True)
        with open(os.path.join(out, "seeds.json"), "w", encoding="utf-8") as handle:
            json.dump(rows, handle, indent=1)
    for kind, folder in (("field", "baseline-canvas-noise"), ("tiled", "baseline-tiled-noise")):
        if ("canvas" if kind == "field" else "tiled") not in todo:
            continue
        out = os.path.join(lib.DATA, folder)
        os.makedirs(out, exist_ok=True)
        scale = pipe.vae_scale_factor
        channels = pipe.transformer.config.in_channels
        cells, canvas_cells = lib.WIN // scale, lib.SIZE // scale
        field = joint.canvas_noise(kind, channels, canvas_cells, cells, torch.device("cpu"), torch.bfloat16)
        seconds = []
        start = time.perf_counter()
        for number, (x, y) in enumerate(lib.ORIGINS, 1):
            tile = colour.crop((x, y, x + lib.WIN, y + lib.WIN))
            piece = field[:, y // scale : y // scale + cells, x // scale : x // scale + cells]
            packed = piece.reshape(1, channels, cells * cells).transpose(1, 2).contiguous()
            began = time.perf_counter()
            draw(pipe, tile, latents=packed).save(os.path.join(out, f"w_{x}_{y}.png"))
            seconds.append(time.perf_counter() - began)
            print(f"window {number}/{len(lib.ORIGINS)} x={x} y={y} {seconds[-1]:.1f}s", flush=True)
        Image.fromarray(lib.blend(lib.load_windows(out)), "RGB").save(os.path.join(out, "canvas.png"))
        info = {
            "what": f"the shipped recipe, each window alone, started from its piece of the canvas noise of e1_joint.py (--noise {kind})",
            "windows": len(lib.ORIGINS),
            "secondsTotal": round(time.perf_counter() - start, 1),
            "secondsPerWindow": round((time.perf_counter() - start) / len(lib.ORIGINS), 1),
            "secondsEach": [round(s, 1) for s in seconds],
        }
        with open(os.path.join(out, "run.json"), "w", encoding="utf-8") as handle:
            json.dump(info, handle, indent=1)
        print(json.dumps(info), flush=True)


if __name__ == "__main__":
    main()
