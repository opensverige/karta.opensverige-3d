"""En 1024-omritning. Beskärningen är redan sparad. Ingen ny modell laddas ner."""

from __future__ import annotations

import gc
import os
import sys

os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:False"
os.environ.setdefault("HF_HUB_OFFLINE", "1")

import torch
from PIL import Image
from diffusers import QwenImage21Pipeline

MODEL = r"C:\Users\<user>\.cache\huggingface\hub\models--addlabsviral--Qwen-Image-2.1-Turbo-4bit\snapshots\a5ba55677958edac3444ee8633dbfe9b9ffc4b50"
CROP = r"C:\Users\<user>\Documents\SimCIty-AIkarta\diffusion\out\gamla-stan-crop-1024.png"
OUT = r"C:\Users\<user>\Documents\SimCIty-AIkarta\diffusion\out\gamla-stan-omritning-1024-v5.png"
PROMPT = (
    "Redraw this aerial view as a clean isometric architectural illustration. "
    "Flat solid colors, hard edges, a regular grid of dark rectangular windows on every facade, "
    "clay tile roofs, Stockholm stone and plaster walls."
)
NEGATIVE = "crosshatch, hatching, diagonal lines, woven canvas, sketch, fabric texture, noise, blur, stipple"
# Bilden går in som nästan ren latent. 0.75 brus gör att de 8 stegen faktiskt ritar om ytan.
STRENGTH = 0.75
FULL_SIGMAS = [1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568]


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


def noise_condition(image: Image.Image, strength: float) -> Image.Image:
    generator = torch.Generator(device="cpu").manual_seed(5070)
    pixels = torch.tensor(list(image.getdata()), dtype=torch.float32).reshape(image.height, image.width, 3)
    signal = pixels / 255.0 * 2.0 - 1.0
    epsilon = torch.randn(signal.shape, generator=generator)
    noised = (1.0 - strength) * signal + strength * epsilon
    raw = ((noised.clamp(-1, 1) + 1.0) * 127.5).round().clamp(0, 255).to(torch.uint8)
    return Image.frombytes("RGB", image.size, raw.numpy().tobytes())


def redraw(pipe: QwenImage21Pipeline, sigmas: list[float], use_kv_cache: bool, cfg: float) -> None:
    image = noise_condition(Image.open(CROP).convert("RGB"), STRENGTH)
    result = pipe(
        prompt=PROMPT,
        negative_prompt=NEGATIVE,
        image=image,
        width=1024,
        height=1024,
        output_resolution=1024,
        sigmas=sigmas,
        true_cfg_scale=cfg,
        use_kv_cache=use_kv_cache,
        generator=torch.Generator(device="cpu").manual_seed(5070),
    )
    result.images[0].save(OUT)
    print(
        f"SAVED {OUT} steps={len(sigmas)} strength={STRENGTH} cfg={cfg} kv_cache={use_kv_cache}",
        flush=True,
    )


def main() -> int:
    print("loading", MODEL, flush=True)
    pipe = load_pipe()
    for cfg in (2.5,):
        try:
            torch.cuda.empty_cache()
            print(f"redraw steps={len(FULL_SIGMAS)} cfg={cfg} kv_cache=False", flush=True)
            redraw(pipe, FULL_SIGMAS, False, cfg)
            return 0
        except Exception as error:
            print(f"FAIL cfg={cfg}: {type(error).__name__}: {error}", flush=True)
            torch.cuda.empty_cache()
            gc.collect()
    print("cfg 4.0 och 2.5 misslyckades", flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(main())
