"""One 1024 window with handful/mndf-pixel-qwen-image-2.1."""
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
OUT = os.path.join(ROOT, "diffusion", "out", "gamla-stan-mndf-scale.png")
MEDIA = r"C:\Users\<user>\AppData\Local\Cursor\AgentStores\cursor_agent_stores\bc-9fb1ccf5-07b1-4b02-a46b-2137f289601b\files\media\gamla-stan-mndf-scale.png"
LORA_REPO = "handful/mndf-pixel-qwen-image-2.1"
PROMPT = (
    "Redraw this aerial view as mndfstyle detailed isometric pixel art of Stockholm. "
    "Brick buildings, plaster facades, regular window grids, orange clay tile roofs, "
    "clean solid colors, sharp edges, orthographic view, high detail."
)
NEGATIVE = "blurry, photorealistic, noise, voxel, minecraft, crosshatch, watercolor, text, watermark"
NUM_INFERENCE_STEPS = 8
TRUE_CFG_SCALE = 2.5
SCALE = 0.4
FULL_SIGMAS = [1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568]
CROP_X, CROP_Y = 1024, 1024
WIN = 1024
SEED = 5073
STRENGTH = 0.75


def load_pipe():
    pipe = QwenImage21Pipeline.from_pretrained(
        MODEL, torch_dtype=torch.bfloat16, local_files_only=True
    )
    pipe.load_lora_weights(LORA_REPO, adapter_name="mndf")
    try:
        print(f"adapters {pipe.get_list_adapters()}", flush=True)
    except Exception as error:
        print(f"adapter list failed {type(error).__name__} {error}", flush=True)
    pipe.set_adapters(["mndf"], adapter_weights=[SCALE])
    print(f"scale {SCALE}", flush=True)
    pipe.set_progress_bar_config(disable=False)
    pipe.enable_model_cpu_offload()
    if hasattr(pipe.vae, "enable_slicing"):
        pipe.vae.enable_slicing()
    if hasattr(pipe.vae, "enable_tiling"):
        pipe.vae.enable_tiling()
    return pipe


def noise_condition(image, strength, seed):
    generator = torch.Generator(device="cpu").manual_seed(seed)
    pixels = torch.tensor(list(image.getdata()), dtype=torch.float32).reshape(
        image.height, image.width, 3
    )
    signal = pixels / 255.0 * 2.0 - 1.0
    epsilon = torch.randn(signal.shape, generator=generator)
    noised = (1.0 - strength) * signal + strength * epsilon
    raw = ((noised.clamp(-1, 1) + 1.0) * 127.5).round().clamp(0, 255).to(torch.uint8)
    return Image.frombytes("RGB", image.size, raw.numpy().tobytes())


def main():
    if os.path.exists(OUT):
        print(f"exists {os.path.getsize(OUT)}", flush=True)
        return 0
    source = Image.open(SOURCE).convert("RGB")
    tile = source.crop((CROP_X, CROP_Y, CROP_X + WIN, CROP_Y + WIN))
    print(f"tile {tile.size}", flush=True)
    pipe = load_pipe()
    noised = noise_condition(tile, STRENGTH, SEED)
    result = pipe(
        prompt=PROMPT,
        negative_prompt=NEGATIVE,
        image=noised,
        width=tile.width,
        height=tile.height,
        output_resolution=WIN,
        sigmas=FULL_SIGMAS[:NUM_INFERENCE_STEPS],
        true_cfg_scale=TRUE_CFG_SCALE,
        use_kv_cache=False,
        generator=torch.Generator(device="cpu").manual_seed(SEED),
    )
    out = result.images[0].convert("RGB")
    if out.size != tile.size:
        out = out.resize(tile.size, Image.Resampling.LANCZOS)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    out.save(OUT)
    os.makedirs(os.path.dirname(MEDIA), exist_ok=True)
    out.save(MEDIA)
    print(f"{OUT} {out.size[0]}x{out.size[1]} {os.path.getsize(OUT)}", flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except torch.OutOfMemoryError as error:
        print(f"GPU out of memory: {error}", flush=True)
        sys.exit(1)
