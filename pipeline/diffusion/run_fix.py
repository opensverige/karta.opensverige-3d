"""Draw the windows of a fix planned by scripts/plan_fix.py.

usage: python diffusion/run_fix.py <fix dir> [--ground-noise]

Reads   <fix dir>/block.json and <fix dir>/colour/c_<x>_<y>.png
Writes  <fix dir>/windows/w_<x>_<y>.png, one per window, so a stopped run continues

The recipe is the one of diffusion/run_block.py (same model, LoRA, prompt, steps and seed), with
two changes measured on 11 Nov: the KV cache is on (the same picture in two thirds of the time)
and the picture is decoded in one piece (no 192 px grid, crisper outlines).

--ground-noise (or SIMCITY_GROUND_NOISE=1), added 12 Nov and off by default: each window starts from
the noise of its place in the map, as run_block.py --ground-noise does it. A fix of a map drawn that
way must use it, or the fixed windows disagree with their neighbours again. The windows of a fix
are listed in canvas pixels, which are counted from the corner of a grid shot.
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_block as recipe  # noqa: E402  sets the CUDA allocator before torch is loaded

import torch  # noqa: E402
from PIL import Image  # noqa: E402
from diffusers import QwenImage21Pipeline  # noqa: E402


def main():
    args = [value for value in sys.argv[1:] if value != "--ground-noise"]
    if len(args) != 1:
        raise SystemExit("usage: run_fix.py <fix dir> [--ground-noise]")
    fix_dir = args[0]
    ground = recipe.ground_noise_asked()
    block = json.load(open(os.path.join(fix_dir, "block.json"), encoding="utf-8"))
    ground = ground or bool(block.get("groundNoise"))  # the fix of a map drawn that way (scripts/plan_fix.py)
    win = int(block["window"])
    out_dir = os.path.join(fix_dir, "windows")
    os.makedirs(out_dir, exist_ok=True)
    todo = [
        entry
        for entry in block["windows"]
        if entry["now"] == "draw" and not os.path.exists(os.path.join(out_dir, f"w_{entry['x']}_{entry['y']}.png"))
    ]
    print(f"fix {block['name']}: {len(block['windows'])} windows, {len(todo)} left to draw", flush=True)
    print(f"lora {recipe.SCALE} cfg {recipe.TRUE_CFG_SCALE} steps {recipe.NUM_INFERENCE_STEPS} seed {recipe.SEED} kv cache on, decode in one piece", flush=True)
    if ground:
        print(f"start noise fixed to the ground: the seed's noise as a pattern of {win} px over the map, windows in canvas pixels", flush=True)
    if not todo:
        return 0
    pipe = QwenImage21Pipeline.from_pretrained(recipe.MODEL, torch_dtype=torch.bfloat16, local_files_only=recipe.LOCAL_ONLY)
    pipe.load_lora_weights(recipe.LORA_REPO, weight_name=recipe.LORA_WEIGHT, adapter_name="mndf", local_files_only=recipe.LOCAL_ONLY)
    pipe.set_adapters(["mndf"], adapter_weights=[recipe.SCALE])
    pipe.set_progress_bar_config(disable=True)
    pipe.enable_model_cpu_offload()
    pipe.vae.enable_slicing()
    noise = recipe.recipe_noise(pipe, win) if ground else None
    started = time.time()
    for number, entry in enumerate(todo, 1):
        x, y = entry["x"], entry["y"]
        tile = Image.open(os.path.join(fix_dir, "colour", f"c_{x}_{y}.png")).convert("RGB")
        torch.cuda.empty_cache()
        if ground:
            # the noise of the window's place; the pipeline then draws no noise of its own
            start = {"latents": recipe.ground_latents(noise, x, y, pipe.vae_scale_factor)}
        else:
            start = {"generator": torch.Generator(device="cpu").manual_seed(recipe.SEED)}
        image = pipe(
            prompt=recipe.PROMPT,
            negative_prompt=recipe.NEGATIVE,
            image=tile,
            width=win,
            height=win,
            output_resolution=win,
            sigmas=recipe.FULL_SIGMAS[: recipe.NUM_INFERENCE_STEPS],
            true_cfg_scale=recipe.TRUE_CFG_SCALE,
            use_kv_cache=True,
            **start,
        ).images[0].convert("RGB")
        if image.size != (win, win):
            image = image.resize((win, win), Image.Resampling.LANCZOS)
        path = os.path.join(out_dir, f"w_{x}_{y}.png")
        image.save(path + ".tmp", format="PNG")
        os.replace(path + ".tmp", path)
        print(f"window {number}/{len(todo)} x={x} y={y} {time.time() - started:.0f}s", flush=True)
    print(f"done {len(todo)} windows in {time.time() - started:.0f}s", flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except torch.OutOfMemoryError as error:
        print(f"GPU out of memory: {error}", flush=True)
        sys.exit(1)
