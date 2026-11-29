"""Två 512-omritningar med överlapp. Ingen ny modell laddas ner."""

from __future__ import annotations

import gc
import os
import sys

os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:False"
os.environ.setdefault("HF_HUB_OFFLINE", "1")

import torch
from PIL import Image
from diffusers import QwenImage21Pipeline

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
MODEL = r"C:\Users\<user>\.cache\huggingface\hub\models--addlabsviral--Qwen-Image-2.1-Turbo-4bit\snapshots\a5ba55677958edac3444ee8633dbfe9b9ffc4b50"
SOURCE = os.path.join(ROOT, "renderer", "output", "gamla-stan-color.png")
OUT = os.path.join(ROOT, "diffusion", "out", "gamla-stan-multidiffusion-test.png")
PROMPT = (
    "flat solid colors, hard edges, regular grid of dark rectangular windows, "
    "clay tile roofs, orthographic isometric Stockholm"
)
NEGATIVE = "crosshatch, canvas weave, watercolor, soft painterly texture"
STRENGTH = 0.75
NUM_INFERENCE_STEPS = 8
TRUE_CFG_SCALE = 2.5
FULL_SIGMAS = [1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568]
CROP = 512


def load_pipe() -> QwenImage21Pipeline:
    pipe = QwenImage21Pipeline.from_pretrained(
        MODEL,
        torch_dtype=torch.bfloat16,
        local_files_only=True,
    )
    pipe.set_progress_bar_config(disable=False)
    pipe.enable_model_cpu_offload()
    if hasattr(pipe.vae, "enable_slicing"):
        pipe.vae.enable_slicing()
    if hasattr(pipe.vae, "enable_tiling"):
        pipe.vae.enable_tiling()
    return pipe


def noise_condition(image: Image.Image, strength: float, seed: int) -> Image.Image:
    generator = torch.Generator(device="cpu").manual_seed(seed)
    pixels = torch.tensor(list(image.getdata()), dtype=torch.float32).reshape(
        image.height, image.width, 3
    )
    signal = pixels / 255.0 * 2.0 - 1.0
    epsilon = torch.randn(signal.shape, generator=generator)
    noised = (1.0 - strength) * signal + strength * epsilon
    raw = ((noised.clamp(-1, 1) + 1.0) * 127.5).round().clamp(0, 255).to(torch.uint8)
    return Image.frombytes("RGB", image.size, raw.numpy().tobytes())


def img2img(pipe: QwenImage21Pipeline, image: Image.Image, seed: int) -> Image.Image:
    noised = noise_condition(image, STRENGTH, seed)
    result = pipe(
        prompt=PROMPT,
        negative_prompt=NEGATIVE,
        image=noised,
        width=CROP,
        height=CROP,
        output_resolution=CROP,
        sigmas=FULL_SIGMAS[:NUM_INFERENCE_STEPS],
        true_cfg_scale=TRUE_CFG_SCALE,
        use_kv_cache=False,
        generator=torch.Generator(device="cpu").manual_seed(seed),
    )
    out = result.images[0].convert("RGB")
    if out.size != (CROP, CROP):
        out = out.resize((CROP, CROP), Image.Resampling.LANCZOS)
    return out


def blend_pair(left: Image.Image, right: Image.Image) -> Image.Image:
    canvas = Image.new("RGB", (768, CROP))
    canvas.paste(left, (0, 0))
    canvas.paste(right.crop((256, 0, CROP, CROP)), (512, 0))
    overlap = Image.blend(
        left.crop((256, 0, CROP, CROP)),
        right.crop((0, 0, 256, CROP)),
        0.5,
    )
    canvas.paste(overlap, (256, 0))
    return canvas


def main() -> int:
    print("loading", MODEL, flush=True)
    try:
        pipe = load_pipe()
        source = Image.open(SOURCE).convert("RGB")
        crop_a = source.crop((2304, 1280, 2304 + CROP, 1280 + CROP))
        crop_b = source.crop((2560, 1280, 2560 + CROP, 1280 + CROP))
        torch.cuda.empty_cache()
        print(
            f"img2img A steps={NUM_INFERENCE_STEPS} strength={STRENGTH} cfg={TRUE_CFG_SCALE}",
            flush=True,
        )
        redraw_a = img2img(pipe, crop_a, 5070)
        torch.cuda.empty_cache()
        gc.collect()
        print(
            f"img2img B steps={NUM_INFERENCE_STEPS} strength={STRENGTH} cfg={TRUE_CFG_SCALE}",
            flush=True,
        )
        redraw_b = img2img(pipe, crop_b, 5071)
    except torch.OutOfMemoryError as error:
        print(f"GPU out of memory: {error}", flush=True)
        return 1
    canvas = blend_pair(redraw_a, redraw_b)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    canvas.save(OUT)
    print(f"{OUT} {os.path.getsize(OUT)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
