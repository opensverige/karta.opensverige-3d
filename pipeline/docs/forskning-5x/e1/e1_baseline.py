"""E1 comparison: the same test canvas drawn the way the map is drawn now.

usage: python docs/forskning-5x/e1/e1_baseline.py [--out baseline]

Nine windows, each denoised alone with the recipe of diffusion/run_block.py as it stands (KV cache
on, decoded in one piece), then blended with the weights of diffusion/blend_map.py.

Writes  data/<out>/w_<x>_<y>.png, data/<out>/canvas.png, data/<out>/run.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "diffusion")]
import run_block as recipe  # noqa: E402  sets the CUDA allocator before torch is loaded

import numpy as np  # noqa: E402
import torch  # noqa: E402
from PIL import Image  # noqa: E402

import e1_joint as joint  # noqa: E402
import e1_lib as lib  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="baseline")
    args = parser.parse_args()
    lib.gpu_must_be_free()
    colour = lib.colour_canvas()
    out = os.path.join(lib.DATA, args.out)
    os.makedirs(out, exist_ok=True)
    wall = time.perf_counter()
    pipe = joint.load_pipe()
    loaded = time.perf_counter() - wall
    print(f"model loaded {loaded:.0f}s", flush=True)
    torch.cuda.reset_peak_memory_stats()
    seconds = []
    start = time.perf_counter()
    for number, (x, y) in enumerate(lib.ORIGINS, 1):
        tile = colour.crop((x, y, x + lib.WIN, y + lib.WIN))
        torch.cuda.empty_cache()
        torch.cuda.synchronize()
        began = time.perf_counter()
        image = pipe(
            prompt=recipe.PROMPT,
            negative_prompt=recipe.NEGATIVE,
            image=tile,
            width=lib.WIN,
            height=lib.WIN,
            output_resolution=lib.WIN,
            sigmas=recipe.FULL_SIGMAS[: recipe.NUM_INFERENCE_STEPS],
            true_cfg_scale=recipe.TRUE_CFG_SCALE,
            use_kv_cache=True,
            generator=torch.Generator(device="cpu").manual_seed(recipe.SEED),
        ).images[0].convert("RGB")
        torch.cuda.synchronize()
        seconds.append(time.perf_counter() - began)
        image.save(os.path.join(out, f"w_{x}_{y}.png"))
        print(f"window {number}/{len(lib.ORIGINS)} x={x} y={y} {seconds[-1]:.1f}s", flush=True)
    total = time.perf_counter() - start
    Image.fromarray(lib.blend(lib.load_windows(out)), "RGB").save(os.path.join(out, "canvas.png"))
    info = {
        "recipe": {"model": recipe.MODEL, "lora": recipe.LORA_REPO, "loraScale": recipe.SCALE, "prompt": recipe.PROMPT, "steps": recipe.NUM_INFERENCE_STEPS, "seed": recipe.SEED, "kvCache": True},
        "windows": len(lib.ORIGINS),
        "secondsTotal": round(total, 1),
        "secondsPerWindow": round(total / len(lib.ORIGINS), 1),
        "secondsPerWindowAfterFirst": round(float(np.mean(seconds[1:])), 1),
        "secondsEach": [round(s, 1) for s in seconds],
        "secondsLoad": round(loaded, 1),
        "peakGB": round(torch.cuda.max_memory_allocated() / 2**30, 2),
    }
    with open(os.path.join(out, "run.json"), "w", encoding="utf-8") as handle:
        json.dump(info, handle, indent=1)
    print(json.dumps({k: v for k, v in info.items() if k != "recipe"}), flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except torch.OutOfMemoryError as error:
        print(f"GPU out of memory: {error}", flush=True)
        sys.exit(1)
