"""Three overlapping 1024 windows on the photoreal Gamla Stan tiles render. Shared noise. Output gamla-stan-tiles-shared."""
from __future__ import annotations

import os
import sys

os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:False"
os.environ.pop("HF_HUB_OFFLINE", None)

import torch
from PIL import Image
from diffusers import QwenImage21Pipeline

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
MODEL = r"C:\Users\<user>\.cache\huggingface\hub\models--addlabsviral--Qwen-Image-2.1-Turbo-4bit\snapshots\a5ba55677958edac3444ee8633dbfe9b9ffc4b50"
SOURCE = os.path.join(ROOT, "renderer", "output", "gamla-stan-color.png")
OUT = os.path.join(ROOT, "diffusion", "out", "gamla-stan-tiles-shared.png")
MEDIA = r"C:\Users\<user>\AppData\Local\Cursor\AgentStores\cursor_agent_stores\bc-9fb1ccf5-07b1-4b02-a46b-2137f289601b\files\media\gamla-stan-tiles-shared.png"
LORA_REPO = "handful/mndf-pixel-qwen-image-2.1"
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
FULL_SIGMAS = [
    1.0,
    0.978453,
    0.95418,
    0.926626,
    0.89508,
    0.845148,
    0.704534,
    0.414568,
]
CROP_X, CROP_Y = 1024, 1024
CANVAS_W, CANVAS_H = 2048, 1024
WIN = 1024
STRIDE = 768
SEED = 5070
STRENGTH = 0.75


def load_pipe():
    pipe = QwenImage21Pipeline.from_pretrained(
        MODEL, torch_dtype=torch.bfloat16, local_files_only=True
    )
    pipe.load_lora_weights(LORA_REPO, adapter_name="mndf")
    pipe.set_adapters(["mndf"], adapter_weights=[SCALE])
    print(f"scale {SCALE}", flush=True)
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
    side = int(round((image.width * image.height) ** 0.5))
    result = pipe(
        prompt=PROMPT,
        negative_prompt=NEGATIVE,
        image=noised,
        width=image.width,
        height=image.height,
        output_resolution=side,
        sigmas=FULL_SIGMAS[:NUM_INFERENCE_STEPS],
        true_cfg_scale=TRUE_CFG_SCALE,
        use_kv_cache=False,
        generator=torch.Generator(device="cpu").manual_seed(seed),
    )
    out = result.images[0].convert("RGB")
    if out.size != image.size:
        out = out.resize(image.size, Image.Resampling.LANCZOS)
    return out


def window_weight(size=WIN, flat=512):
    axis = torch.arange(size, dtype=torch.float32)
    center = (size - 1) / 2.0
    dist = (axis - center).abs()
    half_flat = flat / 2.0
    edge = size / 2.0
    t = ((dist - half_flat) / (edge - half_flat)).clamp(0, 1)
    w = 1.0 - t
    return w[:, None] * w[None, :]


def origins(shift):
    pts = []
    y = shift
    while y + WIN <= CANVAS_H:
        x = shift
        while x + WIN <= CANVAS_W:
            pts.append((x, y))
            x += STRIDE
        y += STRIDE
    return pts


def main():
    if os.path.exists(OUT):
        print(f"exists {os.path.getsize(OUT)}", flush=True)
        return 0
    source = Image.open(SOURCE).convert("RGB")
    canvas = source.crop((CROP_X, CROP_Y, CROP_X + CANVAS_W, CROP_Y + CANVAS_H))
    print(f"canvas {canvas.size} crop {CROP_X},{CROP_Y} shared-noise", flush=True)
    noised_canvas = noise_canvas(canvas, STRENGTH, SEED)
    pipe = load_pipe()
    acc = torch.zeros(CANVAS_H, CANVAS_W, 3, dtype=torch.float32)
    wsum = torch.zeros(CANVAS_H, CANVAS_W, 1, dtype=torch.float32)
    origins = ((0, 0), (512, 0), (1024, 0))
    drawn = []
    for n, (x, y) in enumerate(origins, start=1):
        print(f"window {n} x={x} y={y}", flush=True)
        tile = canvas.crop((x, y, x + WIN, y + WIN))
        noised = noised_canvas.crop((x, y, x + WIN, y + WIN))
        torch.cuda.empty_cache()
        image = redraw(pipe, tile, noised, SEED)
        pixels = torch.tensor(list(image.getdata()), dtype=torch.float32).reshape(
            WIN, WIN, 3
        )
        drawn.append((x, y, pixels))
    xs = torch.arange(CANVAS_W, dtype=torch.float32)
    ramp = 32.0

    def band(left, right):
        w = torch.ones_like(xs)
        if left is not None:
            w = torch.where(xs < left - ramp, torch.zeros_like(xs), w)
            mid = (xs >= left - ramp) & (xs < left + ramp)
            w = torch.where(mid, (xs - (left - ramp)) / (2 * ramp), w)
        if right is not None:
            w = torch.where(xs > right + ramp, torch.zeros_like(xs), w)
            mid = (xs > right - ramp) & (xs <= right + ramp)
            w = torch.where(mid, ((right + ramp) - xs) / (2 * ramp), w)
        return w.clamp(0, 1)

    bands = (band(None, 768), band(768, 1280), band(1280, None))
    n = 0
    for (x, y, pixels), col in zip(drawn, bands):
        n += 1
        local = col[x : x + WIN][None, :, None]
        acc[y : y + WIN, x : x + WIN] += pixels * local
        wsum[y : y + WIN, x : x + WIN] += local
    uncovered = int((wsum.squeeze(-1) <= 0).sum())
    print(f"uncovered {uncovered}", flush=True)
    blended = acc / wsum.clamp_min(1e-6)
    raw = blended.round().clamp(0, 255).to(torch.uint8)
    out = Image.frombytes("RGB", (CANVAS_W, CANVAS_H), raw.numpy().tobytes())
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    out.save(OUT)
    os.makedirs(os.path.dirname(MEDIA), exist_ok=True)
    out.save(MEDIA)
    print(
        f"{OUT} {CANVAS_W}x{CANVAS_H} {os.path.getsize(OUT)} origin {CROP_X},{CROP_Y} windows {n}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except torch.OutOfMemoryError as error:
        print(f"GPU out of memory: {error}", flush=True)
        sys.exit(1)
