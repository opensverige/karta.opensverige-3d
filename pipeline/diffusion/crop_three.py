"""One Pampas 1024 crop at three strengths. Not a full plate."""
from __future__ import annotations

import os
import sys

os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:False"
os.environ.pop("HF_HUB_OFFLINE", None)

import torch
from PIL import Image
from diffusers import QwenImage21Pipeline

MODEL = os.environ.get("SIMCITY_MODEL", "addlabsviral/Qwen-Image-2.1-Turbo-4bit")
LOCAL_ONLY = os.environ.get("SIMCITY_DOWNLOAD") != "1"
LORA_REPO = "handful/mndf-pixel-qwen-image-2.1"
SCALE = 0.4
TRUE_CFG_SCALE = 2.5
NUM_INFERENCE_STEPS = 8
FULL_SIGMAS = [1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568]
SEED = 5074
STRENGTHS = (0.3, 0.4, 0.5)
SOURCE = "/workspace/pampas-crop.png"
OUT_DIR = "/workspace/out"
PROMPT = (
    "Strictly follow the structure and content of the input image. "
    "Do not add, remove or change buildings, water, parks or roads. "
    "Only apply a subtle isometric style. "
    "Preserve all water, green areas and street layout exactly as in the source."
)
NEGATIVE = (
    "blurry, low quality, text, watermark, deformed buildings, invented buildings, "
    "missing water, missing park"
)
BANNED = ("roof", "tile", "orange", "clay")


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


def main():
    lowered = PROMPT.lower()
    for word in BANNED:
        if word in lowered:
            print(f"banned word in prompt: {word}", flush=True)
            return 2
    print(f"scale {SCALE} cfg {TRUE_CFG_SCALE} steps {NUM_INFERENCE_STEPS} seed {SEED}", flush=True)
    print(f"strengths {STRENGTHS}", flush=True)
    print(f"prompt {PROMPT}", flush=True)
    image = Image.open(SOURCE).convert("RGB")
    if image.size != (1024, 1024):
        print(f"bad size {image.size}", flush=True)
        return 2
    os.makedirs(OUT_DIR, exist_ok=True)
    pipe = QwenImage21Pipeline.from_pretrained(
        MODEL, torch_dtype=torch.bfloat16, local_files_only=LOCAL_ONLY
    )
    pipe.load_lora_weights(LORA_REPO, adapter_name="mndf", local_files_only=LOCAL_ONLY)
    pipe.set_adapters(["mndf"], adapter_weights=[SCALE])
    pipe.set_progress_bar_config(disable=False)
    pipe.enable_model_cpu_offload()
    if hasattr(pipe.vae, "enable_slicing"):
        pipe.vae.enable_slicing()
    if hasattr(pipe.vae, "enable_tiling"):
        pipe.vae.enable_tiling()
    for strength in STRENGTHS:
        tag = f"s{int(round(strength * 100)):03d}"
        print(f"run {tag} strength {strength}", flush=True)
        noised = noise_canvas(image, strength, SEED)
        torch.cuda.empty_cache()
        result = pipe(
            prompt=PROMPT,
            negative_prompt=NEGATIVE,
            image=noised,
            width=1024,
            height=1024,
            output_resolution=1024,
            sigmas=FULL_SIGMAS[:NUM_INFERENCE_STEPS],
            true_cfg_scale=TRUE_CFG_SCALE,
            use_kv_cache=False,
            generator=torch.Generator(device="cpu").manual_seed(SEED),
        )
        out = result.images[0].convert("RGB")
        if out.size != (1024, 1024):
            out = out.resize((1024, 1024), Image.Resampling.LANCZOS)
        path = os.path.join(OUT_DIR, f"{tag}.png")
        out.save(path)
        print(f"wrote {path} {os.path.getsize(path)}", flush=True)
        del result, out, noised
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except torch.OutOfMemoryError as error:
        print(f"GPU out of memory: {error}", flush=True)
        sys.exit(1)
