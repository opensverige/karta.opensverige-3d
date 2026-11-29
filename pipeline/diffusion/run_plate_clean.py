"""Redraw one colour plate with the clean-render recipe. No noise is mixed into the colour image.

usage: python diffusion/run_plate_clean.py <district> [o|r]

  o  the one-line prompt from the Pixel Singapore write-up
  r  the prompt the LoRA's author publishes for it (default)

Windows of 1024 px on a 768 px step. Each window is drawn on its own from its crop of the
colour image, and the finished windows are blended over the overlaps: full weight across the
middle 512 px, falling to zero at the window edge. This is not per-step MultiDiffusion.

SIMCITY_ROOT overrides the project root. SIMCITY_MODEL overrides the Qwen model path or repo.
SIMCITY_DOWNLOAD=1 allows the model and LoRA to download.
PLATE_SOURCE and PLATE_OUT override the input and output paths.
PLATE_LIMIT=n stops after n windows and saves what is covered (a probe).
A plate with windows of open water needs a water mask first. This script has none.
"""
from __future__ import annotations

import os
import sys
import time

os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:False"
os.environ.pop("HF_HUB_OFFLINE", None)

import numpy as np
import torch
from PIL import Image
from diffusers import QwenImage21Pipeline

Image.MAX_IMAGE_PIXELS = None

ROOT = os.environ.get("SIMCITY_ROOT", r"C:\Users\<user>\Documents\SimCIty-AIkarta")
MODEL = os.environ.get("SIMCITY_MODEL", "addlabsviral/Qwen-Image-2.1-Turbo-4bit")
LOCAL_ONLY = os.environ.get("SIMCITY_DOWNLOAD") != "1"
LORA_REPO = "handful/mndf-pixel-qwen-image-2.1"
LORA_WEIGHT = "pytorch_lora_weights.safetensors"  # offline loading needs the file name
SCALE = 1.0
TRUE_CFG_SCALE = 1.0  # no guidance, as the LoRA's author states for this LoRA
NUM_INFERENCE_STEPS = 8
FULL_SIGMAS = [1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568]
SEED = 5074
WIN = 1024
STEP = 768
EDGE = (WIN - 512) // 2  # 256 px ramp on each side of the flat middle
PROMPTS = {
    "o": "Redraw this aerial view as detailed isometric pixel art.",
    "r": (
        "Repaint this 3D map render as mndfstyle isometric pixel-art map, "
        "keeping every road, building and tree in place"
    ),
}
NEGATIVE = (
    "blurry, low quality, text, watermark, deformed buildings, invented buildings, "
    "missing water, missing park"
)
BANNED = ("roof", "tile", "orange", "clay", "brick")

if len(sys.argv) < 2:
    raise SystemExit("usage: run_plate_clean.py <district> [o|r]")
DISTRICT = sys.argv[1]
VARIANT = sys.argv[2] if len(sys.argv) > 2 else "r"
if VARIANT not in PROMPTS:
    raise SystemExit("variant is o or r")
PROMPT = PROMPTS[VARIANT]
SOURCE = os.environ.get(
    "PLATE_SOURCE", os.path.join(ROOT, "renderer", "output", f"{DISTRICT}-color.png")
)
OUT = os.environ.get(
    "PLATE_OUT", os.path.join(ROOT, "diffusion", "out", f"{DISTRICT}-plate-clean-{VARIANT}.png")
)
CKPT = OUT + ".ckpt"
LIMIT = int(os.environ.get("PLATE_LIMIT", "0"))


def origins(length):
    points = list(range(0, max(length - WIN, 0) + 1, STEP))
    last = max(length - WIN, 0)
    if points[-1] != last:
        points.append(last)
    return points


def window_weight():
    ramp = torch.linspace(0.0, 1.0, EDGE + 1)[1:]
    line = torch.ones(WIN)
    line[:EDGE] = ramp
    line[-EDGE:] = ramp.flip(0)
    return (line[:, None] * line[None, :]).clamp_min(1e-3)[:, :, None]


def load_pipe():
    pipe = QwenImage21Pipeline.from_pretrained(
        MODEL, torch_dtype=torch.bfloat16, local_files_only=LOCAL_ONLY
    )
    pipe.load_lora_weights(
        LORA_REPO, weight_name=LORA_WEIGHT, adapter_name="mndf", local_files_only=LOCAL_ONLY
    )
    pipe.set_adapters(["mndf"], adapter_weights=[SCALE])
    pipe.set_progress_bar_config(disable=True)
    pipe.enable_model_cpu_offload()
    if hasattr(pipe.vae, "enable_slicing"):
        pipe.vae.enable_slicing()
    if hasattr(pipe.vae, "enable_tiling"):
        pipe.vae.enable_tiling()
    return pipe


def redraw(pipe, tile):
    result = pipe(
        prompt=PROMPT,
        negative_prompt=NEGATIVE,
        image=tile,
        width=WIN,
        height=WIN,
        output_resolution=WIN,
        sigmas=FULL_SIGMAS[:NUM_INFERENCE_STEPS],
        true_cfg_scale=TRUE_CFG_SCALE,
        use_kv_cache=False,
        generator=torch.Generator(device="cpu").manual_seed(SEED),
    )
    out = result.images[0].convert("RGB")
    if out.size != (WIN, WIN):
        out = out.resize((WIN, WIN), Image.Resampling.LANCZOS)
    return out


def save_plate(acc, wsum, path):
    covered = wsum.squeeze(-1) > 0
    blended = (acc / wsum.clamp_min(1e-6)).round().clamp(0, 255).to(torch.uint8)
    image = Image.fromarray(blended.numpy(), "RGB")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    image.save(path)
    preview = image.copy()
    preview.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
    preview.save(path[:-4] + "-preview.jpg", quality=88)
    return int((~covered).sum())


def main():
    lowered = PROMPT.lower()
    for word in BANNED:
        if word in lowered:
            print(f"banned word in prompt: {word}", flush=True)
            return 2
    if not os.path.exists(SOURCE):
        print(f"missing {SOURCE}", flush=True)
        return 2
    if os.path.exists(OUT) and not LIMIT:
        print(f"exists {OUT} {os.path.getsize(OUT)}", flush=True)
        return 0
    source = Image.open(SOURCE).convert("RGB")
    width, height = source.size
    if width < WIN or height < WIN:
        print(f"plate {width}x{height} is smaller than one window", flush=True)
        return 2
    xs, ys = origins(width), origins(height)
    total = len(xs) * len(ys)
    print(f"plate {DISTRICT} variant {VARIANT} source {width}x{height} windows {total}", flush=True)
    print(
        f"window {WIN} step {STEP} lora {SCALE} cfg {TRUE_CFG_SCALE} steps {NUM_INFERENCE_STEPS} "
        f"seed {SEED} noise 0",
        flush=True,
    )
    print(f"prompt {PROMPT}", flush=True)
    weight = window_weight()
    if os.path.exists(CKPT) and not LIMIT:
        state = torch.load(CKPT, weights_only=True)
        acc, wsum, done = state["acc"], state["wsum"], int(state["n"])
        print(f"resume {done}/{total}", flush=True)
    else:
        acc = torch.zeros(height, width, 3, dtype=torch.float32)
        wsum = torch.zeros(height, width, 1, dtype=torch.float32)
        done = 0
    pipe = load_pipe()
    started = time.time()
    n = 0
    for y in ys:
        for x in xs:
            n += 1
            if n <= done:
                continue
            if LIMIT and n > LIMIT:
                break
            tile = source.crop((x, y, x + WIN, y + WIN))
            torch.cuda.empty_cache()
            image = redraw(pipe, tile)
            pixels = torch.from_numpy(np.asarray(image, dtype=np.float32))
            acc[y : y + WIN, x : x + WIN] += pixels * weight
            wsum[y : y + WIN, x : x + WIN] += weight
            elapsed = time.time() - started
            print(f"window {n}/{total} x={x} y={y} {elapsed:.0f}s", flush=True)
            if n % 4 == 0 and not LIMIT:
                torch.save({"acc": acc, "wsum": wsum, "n": n}, CKPT)
    uncovered = save_plate(acc, wsum, OUT)
    if os.path.exists(CKPT):
        os.remove(CKPT)
    print(f"uncovered {uncovered}", flush=True)
    print(f"wrote {OUT} {width}x{height} {os.path.getsize(OUT)}", flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except torch.OutOfMemoryError as error:
        print(f"GPU out of memory: {error}", flush=True)
        sys.exit(1)
