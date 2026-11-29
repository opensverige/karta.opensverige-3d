"""One 1024 window after splitting tiny-london gate_up into gate_layer and proj."""
from __future__ import annotations

import os
import sys

os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:False"
os.environ["HF_HUB_OFFLINE"] = "1"

import torch
from PIL import Image, ImageDraw
from diffusers import QwenImage21Pipeline
from safetensors.torch import load_file, save_file

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
MODEL = r"C:\Users\<user>\.cache\huggingface\hub\models--addlabsviral--Qwen-Image-2.1-Turbo-4bit\snapshots\a5ba55677958edac3444ee8633dbfe9b9ffc4b50"
LORA = r"C:\Users\<user>\.cache\huggingface\hub\models--ktoyame--tiny-london-lora\snapshots\0491a7c7e518bcd91af5f75a16bb2a6cf3740631\tiny-london-v3.safetensors"
SPLIT = r"C:\Users\<user>\.cache\huggingface\hub\models--ktoyame--tiny-london-lora\snapshots\0491a7c7e518bcd91af5f75a16bb2a6cf3740631\tiny-london-v3-split.safetensors"
SOURCE = os.path.join(ROOT, "renderer", "output", "gamla-stan-color.png")
OUT = os.path.join(ROOT, "diffusion", "out", "gamla-stan-tiny-london-scale.png")
MEDIA = r"C:\Users\<user>\AppData\Local\Cursor\AgentStores\cursor_agent_stores\bc-9fb1ccf5-07b1-4b02-a46b-2137f289601b\files\media\gamla-stan-tiny-london-scale.png"
PROMPT = (
    "Fill in the outlined section with the missing pixels corresponding to the style, "
    "removing the border and exactly following the shape/style/structure of the surrounding image (if present)."
)
NEGATIVE = "crosshatch, canvas weave, watercolor, soft painterly texture, voxel, minecraft"
NUM_INFERENCE_STEPS = 8
TRUE_CFG_SCALE = 1.0
FULL_SIGMAS = [1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568]
CROP_X, CROP_Y = 1024, 1024
WIN = 1024
SEED = 5071
STRENGTH = 0.75
SCALE = 0.35


def split_gate_up(tensors):
    out = {}
    grouped = {}
    for key, value in tensors.items():
        if ".gate_up." not in key:
            out[key] = value
            continue
        base, rest = key.split(".gate_up.", 1)
        grouped.setdefault(base, {})[rest] = value
    print(f"gate_up groups {len(grouped)}", flush=True)
    for base, parts in grouped.items():
        weight_b = parts["lora_B.weight"]
        weight_a = parts["lora_A.weight"]
        if weight_b.shape[0] % 2 != 0:
            raise RuntimeError(f"odd fused dim {weight_b.shape} {base}")
        half = weight_b.shape[0] // 2
        print(f"split {base} A{tuple(weight_a.shape)} B{tuple(weight_b.shape)}", flush=True)
        out[base + ".gate_layer.lora_B.weight"] = weight_b[:half].clone()
        out[base + ".proj.lora_B.weight"] = weight_b[half:].clone()
        out[base + ".gate_layer.lora_A.weight"] = weight_a.clone()
        out[base + ".proj.lora_A.weight"] = weight_a.clone()
        for extra, tensor in parts.items():
            if extra in ("lora_A.weight", "lora_B.weight"):
                continue
            out[base + ".gate_layer." + extra] = tensor.clone()
            out[base + ".proj." + extra] = tensor.clone()
    return out


def ensure_split():
    if os.path.exists(SPLIT) and os.path.getsize(SPLIT) > 100_000_000:
        print(f"split exists {os.path.getsize(SPLIT)}", flush=True)
        return SPLIT
    tensors = load_file(LORA)
    converted = split_gate_up(tensors)
    save_file(converted, SPLIT)
    print(f"wrote {SPLIT} {os.path.getsize(SPLIT)}", flush=True)
    return SPLIT


def load_pipe(lora_file):
    pipe = QwenImage21Pipeline.from_pretrained(
        MODEL, torch_dtype=torch.bfloat16, local_files_only=True
    )
    pipe.load_lora_weights(lora_file, adapter_name="tiny")
    try:
        print(f"adapters {pipe.get_list_adapters()}", flush=True)
    except Exception as error:
        print(f"adapter list failed {type(error).__name__} {error}", flush=True)
    pipe.set_adapters(["tiny"], adapter_weights=[SCALE])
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


def red_border(image):
    framed = image.copy()
    draw = ImageDraw.Draw(framed)
    draw.rectangle((0, 0, image.width - 1, image.height - 1), outline=(255, 0, 0), width=2)
    return framed


def main():
    if os.path.exists(OUT):
        print(f"exists {os.path.getsize(OUT)}", flush=True)
        return 0
    lora = ensure_split()
    source = Image.open(SOURCE).convert("RGB")
    tile = red_border(source.crop((CROP_X, CROP_Y, CROP_X + WIN, CROP_Y + WIN)))
    print(f"tile {tile.size}", flush=True)
    pipe = load_pipe(lora)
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
