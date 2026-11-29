"""Shared-noise redraw for one Stockholm district. Does not touch the Gamla Stan checkpoint.

District comes from the first argument, default sodermalm.
SIMCITY_ROOT overrides the project root.
SIMCITY_MODEL overrides the Qwen snapshot path.
SIMCITY_DOWNLOAD=1 allows the model and LoRA to download. Otherwise files must already be local.
SIMCITY_MEDIA, if set, is an extra copy of the finished png.
"""
from __future__ import annotations

import os
import sys

os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:False"
os.environ.pop("HF_HUB_OFFLINE", None)

import torch
from PIL import Image
from diffusers import QwenImage21Pipeline

ROOT = os.environ.get("SIMCITY_ROOT", r"C:\Users\<user>\Documents\SimCIty-AIkarta")
MODEL = os.environ.get(
    "SIMCITY_MODEL",
    r"C:\Users\<user>\.cache\huggingface\hub\models--addlabsviral--Qwen-Image-2.1-Turbo-4bit\snapshots\a5ba55677958edac3444ee8633dbfe9b9ffc4b50",
)
DISTRICT = sys.argv[1] if len(sys.argv) > 1 else "sodermalm"
if DISTRICT == "gamla-stan":
    raise SystemExit("gamla-stan stays on the local checkpoint. Use sodermalm or norrmalm.")
SOURCE = os.path.join(ROOT, "renderer", "output", f"{DISTRICT}-color.png")
OUT = os.path.join(ROOT, "diffusion", "out", f"{DISTRICT}-tiles-full.png")
CKPT = OUT + ".ckpt"
MEDIA = os.environ.get("SIMCITY_MEDIA", "")
LORA_REPO = "handful/mndf-pixel-qwen-image-2.1"
LOCAL_ONLY = os.environ.get("SIMCITY_DOWNLOAD") != "1"
SCALE = 0.4
PROMPT = (
    "Redraw this aerial view as mndfstyle detailed isometric pixel art of Stockholm. "
    "Brick buildings, plaster facades, regular window grids, orange clay tile roofs, "
    "clean solid colors, sharp edges, orthographic view, high detail."
)
NEGATIVE = (
    "blurry, photorealistic, 3d render, low quality, deformed buildings, "
    "text, watermark, smooth gradients, realistic textures, noise, "
    "voxel, minecraft, crosshatch, watercolor"
)
NUM_INFERENCE_STEPS = 8
TRUE_CFG_SCALE = 2.5
FULL_SIGMAS = [1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568]
WIN = 1024
STEP = 512
RAMP = 32.0
SEED = 5074
STRENGTH = 0.75


def origins(length):
    pts = list(range(0, length - WIN + 1, STEP))
    last = length - WIN
    if not pts or pts[-1] != last:
        pts.append(last)
    return pts


def stitch_weights(length, starts):
    centers = torch.tensor([s + WIN / 2.0 for s in starts], dtype=torch.float32)
    if centers.numel() == 1:
        return torch.ones(1, length)
    xs = torch.arange(length, dtype=torch.float32)
    dist = (xs[None, :] - centers[:, None]).abs()
    order = dist.argsort(dim=0)
    nearest = order[0]
    second = order[1]
    d0 = dist.gather(0, nearest[None, :]).squeeze(0)
    d1 = dist.gather(0, second[None, :]).squeeze(0)
    gap = d1 - d0
    blending = gap < RAMP
    t = (gap / RAMP).clamp(0, 1)
    w_near = torch.where(blending, 0.5 + 0.5 * t, torch.ones_like(t))
    w_second = torch.where(blending, 0.5 - 0.5 * t, torch.zeros_like(t))
    weights = torch.zeros_like(dist)
    weights.scatter_(0, nearest[None, :], w_near[None, :])
    weights.scatter_(0, second[None, :], w_second[None, :])
    return weights


def load_pipe():
    pipe = QwenImage21Pipeline.from_pretrained(
        MODEL, torch_dtype=torch.bfloat16, local_files_only=LOCAL_ONLY
    )
    pipe.load_lora_weights(LORA_REPO, adapter_name="mndf", local_files_only=LOCAL_ONLY)
    pipe.set_adapters(["mndf"], adapter_weights=[SCALE])
    print(f"district {DISTRICT} scale {SCALE}", flush=True)
    pipe.set_progress_bar_config(disable=False)
    pipe.enable_model_cpu_offload()
    if hasattr(pipe.vae, "enable_slicing"):
        pipe.vae.enable_slicing()
    if hasattr(pipe.vae, "enable_tiling"):
        pipe.vae.enable_tiling()
    return pipe


def noise_canvas(image, strength, seed):
    generator = torch.Generator(device="cpu").manual_seed(seed)
    pixels = torch.tensor(list(image.getdata()), dtype=torch.float32).reshape(
        image.height, image.width, 3
    )
    signal = pixels / 255.0 * 2.0 - 1.0
    epsilon = torch.randn(signal.shape, generator=generator)
    noised = (1.0 - strength) * signal + strength * epsilon
    raw = ((noised.clamp(-1, 1) + 1.0) * 127.5).round().clamp(0, 255).to(torch.uint8)
    return Image.frombytes("RGB", image.size, raw.numpy().tobytes())


def redraw(pipe, image, noised, seed):
    result = pipe(
        prompt=PROMPT,
        negative_prompt=NEGATIVE,
        image=noised,
        width=image.width,
        height=image.height,
        output_resolution=WIN,
        sigmas=FULL_SIGMAS[:NUM_INFERENCE_STEPS],
        true_cfg_scale=TRUE_CFG_SCALE,
        use_kv_cache=False,
        generator=torch.Generator(device="cpu").manual_seed(seed),
    )
    out = result.images[0].convert("RGB")
    if out.size != image.size:
        out = out.resize(image.size, Image.Resampling.LANCZOS)
    return out


def main():
    print(f"job {DISTRICT} source {SOURCE}", flush=True)
    if not os.path.exists(SOURCE):
        print(f"missing {SOURCE}", flush=True)
        return 2
    if os.path.exists(OUT):
        print(f"exists {os.path.getsize(OUT)}", flush=True)
        return 0
    source = Image.open(SOURCE).convert("RGB")
    width, height = source.size
    xs = origins(width)
    ys = origins(height)
    total = len(xs) * len(ys)
    print(f"source {width}x{height} windows {total} shared-noise resume", flush=True)
    noised_source = noise_canvas(source, STRENGTH, SEED)
    wx = stitch_weights(width, xs)
    wy = stitch_weights(height, ys)
    if os.path.exists(CKPT):
        state = torch.load(CKPT, weights_only=True)
        acc = state["acc"]
        wsum = state["wsum"]
        done = int(state["n"])
        print(f"resume {done}/{total}", flush=True)
    else:
        acc = torch.zeros(height, width, 3, dtype=torch.float32)
        wsum = torch.zeros(height, width, 1, dtype=torch.float32)
        done = 0
    pipe = load_pipe()
    n = 0
    for iy, y in enumerate(ys):
        for ix, x in enumerate(xs):
            n += 1
            if n <= done:
                continue
            print(f"window {n}/{total} x={x} y={y}", flush=True)
            tile = source.crop((x, y, x + WIN, y + WIN))
            noised = noised_source.crop((x, y, x + WIN, y + WIN))
            torch.cuda.empty_cache()
            image = redraw(pipe, tile, noised, SEED)
            pixels = torch.tensor(list(image.getdata()), dtype=torch.float32).reshape(
                WIN, WIN, 3
            )
            local = wy[iy, y : y + WIN][:, None, None] * wx[ix, x : x + WIN][None, :, None]
            acc[y : y + WIN, x : x + WIN] += pixels * local
            wsum[y : y + WIN, x : x + WIN] += local
            del pixels, image, local
            if n % 4 == 0:
                torch.save({"acc": acc, "wsum": wsum, "n": n}, CKPT)
                print(f"checkpoint {n}/{total}", flush=True)
    uncovered = int((wsum.squeeze(-1) <= 0).sum())
    print(f"uncovered {uncovered}", flush=True)
    blended = acc / wsum.clamp_min(1e-6)
    raw = blended.round().clamp(0, 255).to(torch.uint8)
    out = Image.frombytes("RGB", (width, height), raw.numpy().tobytes())
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    out.save(OUT)
    if MEDIA:
        os.makedirs(os.path.dirname(MEDIA), exist_ok=True)
        out.save(MEDIA)
    if os.path.exists(CKPT):
        os.remove(CKPT)
    print(f"{OUT} {width}x{height} {os.path.getsize(OUT)}", flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except torch.OutOfMemoryError as error:
        print(f"GPU out of memory: {error}", flush=True)
        sys.exit(1)
