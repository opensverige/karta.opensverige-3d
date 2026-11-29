"""Local probe on the RTX 5070. Reads the project, writes only into the folder given as argv[1].

argv[2:] are window files (…/windows/w_<x>_<y>.png) that are already drawn with the shipped recipe.

For the first window: the shipped recipe again (A, no KV cache), the same with the KV cache (B),
and with the cache and the decode in one piece (C). For every window: B, and the tiny-london
LoRA with its own recipe (T). Times per stage are printed for each run.
"""
from __future__ import annotations

import json
import os
import sys
import time

os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:False"
os.environ["HF_HUB_OFFLINE"] = "1"

import numpy as np
import torch
from PIL import Image, ImageDraw
from diffusers import QwenImage21Pipeline

Image.MAX_IMAGE_PIXELS = None
HUB = os.path.join(os.environ["USERPROFILE"], ".cache", "huggingface", "hub")
MODEL = "addlabsviral/Qwen-Image-2.1-Turbo-4bit"
MNDF = "handful/mndf-pixel-qwen-image-2.1"
TINY = os.path.join(HUB, "models--ktoyame--tiny-london-lora", "snapshots", "0491a7c7e518bcd91af5f75a16bb2a6cf3740631", "tiny-london-v3-split.safetensors")
SIGMAS = [1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568]
SEED = 5074
WIN = 1024
PROMPT_MNDF = "Repaint this 3D map render as mndfstyle isometric pixel-art map, keeping every road, building and tree in place"
NEGATIVE = "blurry, low quality, text, watermark, deformed buildings, invented buildings, missing water, missing park"
PROMPT_TINY = (
    "Fill in the outlined section with the missing pixels corresponding to the <isometric london pixel art> style, "
    "removing the border and exactly following the shape/style/structure of the surrounding image (if present)."
)

timers: dict[str, list[float]] = {}


def timed(obj, name, label):
    inner = getattr(obj, name)

    def outer(*args, **kwargs):
        torch.cuda.synchronize()
        start = time.perf_counter()
        value = inner(*args, **kwargs)
        torch.cuda.synchronize()
        timers.setdefault(label, []).append(time.perf_counter() - start)
        return value

    setattr(obj, name, outer)


def red_border(image):
    framed = image.copy()
    ImageDraw.Draw(framed).rectangle((0, 0, image.width - 1, image.height - 1), outline=(255, 0, 0), width=2)
    return framed


def main():
    out_dir = sys.argv[1]
    files = sys.argv[2:]
    os.makedirs(out_dir, exist_ok=True)
    pipe = QwenImage21Pipeline.from_pretrained(MODEL, torch_dtype=torch.bfloat16, local_files_only=True)
    pipe.load_lora_weights(MNDF, weight_name="pytorch_lora_weights.safetensors", adapter_name="mndf", local_files_only=True)
    tiny_ok = True
    try:
        pipe.load_lora_weights(TINY, adapter_name="tiny")
    except Exception as error:  # noqa: BLE001
        tiny_ok = False
        print(f"tiny-london LoRA did not load: {type(error).__name__} {str(error)[:300]}", flush=True)
    pipe.set_progress_bar_config(disable=True)
    pipe.enable_model_cpu_offload()
    pipe.vae.enable_slicing()
    timed(pipe, "encode_prompt", "text")
    timed(pipe.transformer, "forward", "step")
    timed(pipe.vae, "decode", "decode")
    timed(pipe.vae, "encode", "encode")
    report = []

    def run(tag, tile, prompt, adapter, cache, tiling, name):
        pipe.set_adapters([adapter], adapter_weights=[1.0])
        if tiling:
            pipe.vae.enable_tiling()
        else:
            pipe.vae.disable_tiling()
        timers.clear()
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()
        start = time.perf_counter()
        image = pipe(
            prompt=prompt,
            negative_prompt=NEGATIVE if adapter == "mndf" else None,
            image=tile,
            width=WIN,
            height=WIN,
            output_resolution=WIN,
            sigmas=SIGMAS,
            true_cfg_scale=1.0,
            use_kv_cache=cache,
            generator=torch.Generator(device="cpu").manual_seed(SEED),
        ).images[0].convert("RGB")
        torch.cuda.synchronize()
        total = time.perf_counter() - start
        path = os.path.join(out_dir, f"{name}-{tag}.png")
        image.save(path)
        steps = timers.get("step", [])
        row = {
            "window": name,
            "run": tag,
            "total": round(total, 1),
            "text": round(sum(timers.get("text", [])), 1),
            "encode": round(sum(timers.get("encode", [])), 1),
            "steps": [round(s, 2) for s in steps],
            "stepsSum": round(sum(steps), 1),
            "decode": round(sum(timers.get("decode", [])), 1),
            "peakGB": round(torch.cuda.max_memory_allocated() / 2**30, 2),
        }
        row["other"] = round(total - row["text"] - row["encode"] - row["stepsSum"] - row["decode"], 1)
        print(json.dumps(row), flush=True)
        report.append(row)
        return np.asarray(image, dtype=np.float32)

    for index, file in enumerate(files):
        folder = os.path.dirname(os.path.dirname(file))
        stem = os.path.basename(file)[:-4]
        _, x, y = stem.split("_")
        x, y = int(x), int(y)
        name = f"{os.path.basename(folder)}-{x}-{y}"
        colour = Image.open(os.path.join(folder, "color.png")).convert("RGB").crop((x, y, x + WIN, y + WIN))
        colour.save(os.path.join(out_dir, f"{name}-colour.png"))
        shipped = np.asarray(Image.open(file).convert("RGB"), dtype=np.float32)
        Image.open(file).convert("RGB").save(os.path.join(out_dir, f"{name}-shipped.png"))
        if index == 0:
            run("warm", colour, PROMPT_MNDF, "mndf", False, True, name)  # first run pays for loading
            a = run("A", colour, PROMPT_MNDF, "mndf", False, True, name)
            print(f"A against the shipped window: mean difference {np.abs(a - shipped).mean():.2f} of 255", flush=True)
        try:
            b = run("B", colour, PROMPT_MNDF, "mndf", True, True, name)
            print(f"B (KV cache) against the shipped window: mean difference {np.abs(b - shipped).mean():.2f} of 255", flush=True)
        except Exception as error:  # noqa: BLE001
            print(f"KV cache run failed: {type(error).__name__} {str(error)[:400]}", flush=True)
        if index == 0:
            try:
                c = run("C", colour, PROMPT_MNDF, "mndf", True, False, name)
                print(f"C (cache, decode in one piece) against the shipped window: {np.abs(c - shipped).mean():.2f}", flush=True)
            except Exception as error:  # noqa: BLE001
                print(f"run C failed: {type(error).__name__} {str(error)[:400]}", flush=True)
        if tiny_ok:
            try:
                run("T", red_border(colour), PROMPT_TINY, "tiny", True, False, name)
            except Exception as error:  # noqa: BLE001
                print(f"tiny-london run failed: {type(error).__name__} {str(error)[:400]}", flush=True)
    with open(os.path.join(out_dir, "probe.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=1)
    print("done", flush=True)


if __name__ == "__main__":
    main()
