"""Shared-noise redraw for one Stockholm district. Does not touch the Gamla Stan checkpoint.

District comes from the first argument, default sodermalm.
SIMCITY_ROOT overrides the project root.
SIMCITY_MODEL overrides the Qwen snapshot path.
SIMCITY_DOWNLOAD=1 allows the model and LoRA to download. Otherwise files must already be local.
SIMCITY_MEDIA, if set, is an extra copy of the finished png.
SIMCITY_PROBE=1 paints the first window only and writes diffusion/out/<district>-probe.png.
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
PROBE = os.path.join(ROOT, "diffusion", "out", f"{DISTRICT}-probe.png")
MEDIA = os.environ.get("SIMCITY_MEDIA", "")
LORA_REPO = "handful/mndf-pixel-qwen-image-2.1"
LOCAL_ONLY = os.environ.get("SIMCITY_DOWNLOAD") != "1"
PROBE_ONLY = os.environ.get("SIMCITY_PROBE") == "1"
SCALE = 1.0
STRENGTH = 0.85
PROMPT = (
    "mndfstyle. Same Södermalm waterfront in Stockholm. Keep the Swedish apartment blocks, "
    "the water, the boats, and the street grid where they are. "
    "Roofs and facades are flat solid colors with no dark outlines and no contour lines. "
    "Separate roof colors, regular windows, street trees, soft daylight, filled shapes only."
)
NEGATIVE = (
    "ink, ink outline, black outline, dark contour, contour line, line art, sketch, "
    "pencil, pencil lines, crosshatch, comic, cel outline, watercolor, paper texture, "
    "San Francisco, Golden Gate, California, another city, photorealistic, photograph, "
    "tilt-shift, 8-bit, chunky pixels, minecraft, voxel, blurry, text"
)
NUM_INFERENCE_STEPS = 8
TRUE_CFG_SCALE = 2.0
FULL_SIGMAS = [1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568]
WIN = 1024
STEP = 256
SEED = 5074


def origins(length):
    pts = list(range(0, max(length - WIN, 0) + 1, STEP))
    if not pts:
        pts = [0]
    return pts


def pad_canvas(image, multiple):
    def target(length):
        span = max(length - WIN, 0)
        k = (span + STEP - 1) // STEP
        size = WIN + STEP * k
        while size < length or size % multiple:
            k += 1
            size = WIN + STEP * k
        return size

    tw, th = target(image.width), target(image.height)
    if (tw, th) == image.size:
        return image
    padded = Image.new("RGB", (tw, th))
    padded.paste(image, (0, 0))
    if tw > image.width:
        strip = image.crop((image.width - 1, 0, image.width, image.height))
        strip = strip.resize((tw - image.width, image.height), Image.Resampling.NEAREST)
        padded.paste(strip, (image.width, 0))
    if th > image.height:
        row = padded.crop((0, image.height - 1, tw, image.height))
        row = row.resize((tw, th - image.height), Image.Resampling.NEAREST)
        padded.paste(row, (0, image.height))
    return padded


def latent_side(pixels, factor):
    multiple = factor * 2
    return 2 * (int(pixels) // multiple)


def tent_weights(length, starts):
    xs = torch.arange(length, dtype=torch.float32)
    half = WIN / 2.0
    rows = []
    for start in starts:
        center = start + half - 0.5
        weight = (1.0 - (xs - center).abs() / half).clamp(min=0)
        outside = (xs < start) | (xs >= start + WIN)
        weight = torch.where(outside, torch.zeros_like(weight), weight)
        rows.append(weight)
    return torch.stack(rows, 0)


def load_pipe():
    pipe = QwenImage21Pipeline.from_pretrained(
        MODEL, torch_dtype=torch.bfloat16, local_files_only=LOCAL_ONLY
    )
    pipe.load_lora_weights(LORA_REPO, adapter_name="mndf", local_files_only=LOCAL_ONLY)
    pipe.set_adapters(["mndf"], adapter_weights=[SCALE])
    print(f"district {DISTRICT} scale {SCALE} strength {STRENGTH} cfg {TRUE_CFG_SCALE}", flush=True)
    pipe.set_progress_bar_config(disable=False)
    pipe.enable_model_cpu_offload()
    if hasattr(pipe.vae, "enable_slicing"):
        pipe.vae.enable_slicing()
    if hasattr(pipe.vae, "enable_tiling"):
        pipe.vae.enable_tiling()
    return pipe


def shared_latents(pipe, width, height):
    factor = int(pipe.vae_scale_factor)
    channels = int(pipe.transformer.config.in_channels)
    lat_win = latent_side(WIN, factor)
    scale = WIN / lat_win
    generator = torch.Generator(device="cpu").manual_seed(SEED)
    field = torch.randn(
        1,
        channels,
        latent_side(height, factor),
        latent_side(width, factor),
        generator=generator,
    )
    print(
        f"latent field {tuple(field.shape)} window {lat_win} scale {scale}",
        flush=True,
    )

    def crop(x, y):
        lx = int(round(x / scale))
        ly = int(round(y / scale))
        tile = field[:, :, ly : ly + lat_win, lx : lx + lat_win]
        if tile.shape[-2:] != (lat_win, lat_win):
            raise RuntimeError(f"latent crop {tuple(tile.shape)} at {x},{y}")
        return tile.reshape(1, channels, lat_win * lat_win).transpose(1, 2).contiguous()

    return crop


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


def redraw(pipe, image, latents):
    conditioned = noise_condition(image, STRENGTH, SEED)
    result = pipe(
        prompt=PROMPT,
        negative_prompt=NEGATIVE,
        image=conditioned,
        width=image.width,
        height=image.height,
        output_resolution=WIN,
        sigmas=FULL_SIGMAS[:NUM_INFERENCE_STEPS],
        true_cfg_scale=TRUE_CFG_SCALE,
        use_kv_cache=False,
        latents=latents,
        generator=torch.Generator(device="cpu").manual_seed(SEED),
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
    if os.path.exists(OUT) and not PROBE_ONLY:
        print(f"exists {os.path.getsize(OUT)}", flush=True)
        return 0
    source = Image.open(SOURCE).convert("RGB")
    orig_w, orig_h = source.size
    pipe = load_pipe()
    multiple = int(pipe.vae_scale_factor) * 2
    source = pad_canvas(source, multiple)
    width, height = source.size
    xs = origins(width)
    ys = origins(height)
    total = len(xs) * len(ys)
    print(
        f"source {orig_w}x{orig_h} padded {width}x{height} windows {total} tent-blend",
        flush=True,
    )
    crop = shared_latents(pipe, width, height)
    wx = tent_weights(width, xs)
    wy = tent_weights(height, ys)
    if os.path.exists(CKPT) and not PROBE_ONLY:
        state = torch.load(CKPT, weights_only=True)
        acc = state["acc"]
        wsum = state["wsum"]
        done = int(state["n"])
        print(f"resume {done}/{total}", flush=True)
    else:
        acc = torch.zeros(height, width, 3, dtype=torch.float32)
        wsum = torch.zeros(height, width, 1, dtype=torch.float32)
        done = 0
    n = 0
    for iy, y in enumerate(ys):
        for ix, x in enumerate(xs):
            n += 1
            if n <= done:
                continue
            print(f"window {n}/{total} x={x} y={y}", flush=True)
            tile = source.crop((x, y, x + WIN, y + WIN))
            torch.cuda.empty_cache()
            image = redraw(pipe, tile, crop(x, y))
            if PROBE_ONLY:
                os.makedirs(os.path.dirname(PROBE), exist_ok=True)
                image.save(PROBE)
                print(f"{PROBE} {image.size[0]}x{image.size[1]} {os.path.getsize(PROBE)}", flush=True)
                return 0
            pixels = torch.tensor(list(image.getdata()), dtype=torch.float32).reshape(WIN, WIN, 3)
            local = wy[iy, y : y + WIN][:, None, None] * wx[ix, x : x + WIN][None, :, None]
            acc[y : y + WIN, x : x + WIN] += pixels * local
            wsum[y : y + WIN, x : x + WIN] += local
            del pixels, image, local
            if n % 4 == 0:
                torch.save({"acc": acc, "wsum": wsum, "n": n}, CKPT)
                print(f"checkpoint {n}/{total}", flush=True)
    uncovered = int((wsum[:orig_h, :orig_w].squeeze(-1) <= 0).sum())
    print(f"uncovered {uncovered}", flush=True)
    blended = acc / wsum.clamp_min(1e-6)
    raw = blended[:orig_h, :orig_w].round().clamp(0, 255).to(torch.uint8)
    out = Image.frombytes("RGB", (orig_w, orig_h), raw.numpy().tobytes())
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    out.save(OUT)
    if MEDIA:
        os.makedirs(os.path.dirname(MEDIA), exist_ok=True)
        out.save(MEDIA)
    if os.path.exists(CKPT):
        os.remove(CKPT)
    print(f"{OUT} {orig_w}x{orig_h} {os.path.getsize(OUT)}", flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except torch.OutOfMemoryError as error:
        print(f"GPU out of memory: {error}", flush=True)
        sys.exit(1)
