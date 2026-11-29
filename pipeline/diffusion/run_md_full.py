"""Photoreal district redraw. This is not the flat probe 5 script.

Gamla Stan continues diffusion/out/gamla-stan-tiles-full.png.ckpt.photoreal.
Östermalm starts from renderer/output/ostermalm-color.png.
Kungsholmen starts from renderer/output/kungsholmen-color.png.
Djurgården starts from renderer/output/djurgarden-color.png.
Vasastan starts from renderer/output/vasastan-color.png.
Adolf Fredrik starts from renderer/output/adolf-fredrik-color.png.
Humlegården starts from renderer/output/humlegarden-color.png.
Gärdet starts from renderer/output/gardet-color.png.
Odenplan starts from renderer/output/odenplan-color.png.
Observatorielunden starts from renderer/output/observatorielunden-color.png.
Norrmalm starts from renderer/output/norrmalm-color.png.
Pampas starts from renderer/output/pampas-color.png.
Local defaults are LoRA 0.4, strength 0.75, cfg 2.5, window 1024, stride 512, ramp 32.
Pass --profile 24gb for the larger window. The 512px overlap stays the same.
"""
from __future__ import annotations

import os
import sys

os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:False"
os.environ.pop("HF_HUB_OFFLINE", None)

import torch
from PIL import Image
from diffusers import QwenImage21Pipeline

_DEFAULT_ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
ROOT = _DEFAULT_ROOT if os.path.isdir(_DEFAULT_ROOT) else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LOCAL_MODEL = r"C:\Users\<user>\.cache\huggingface\hub\models--addlabsviral--Qwen-Image-2.1-Turbo-4bit\snapshots\a5ba55677958edac3444ee8633dbfe9b9ffc4b50"
if os.environ.get("QWEN_MODEL"):
    MODEL = os.environ["QWEN_MODEL"]
elif os.path.isdir(_LOCAL_MODEL):
    MODEL = _LOCAL_MODEL
else:
    MODEL = "addlabsviral/Qwen-Image-2.1-Turbo-4bit"


def parse_args(argv):
    profile = "local"
    rest = []
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--profile":
            if index + 1 >= len(argv):
                raise SystemExit("run_md_full.py --profile needs local or 24gb")
            profile = argv[index + 1]
            index += 2
            continue
        if arg.startswith("--profile="):
            profile = arg.split("=", 1)[1]
            index += 1
            continue
        rest.append(arg)
        index += 1
    if profile not in ("local", "24gb"):
        raise SystemExit("run_md_full.py --profile is local or 24gb")
    return profile, rest


PROFILE, _REST = parse_args(sys.argv[1:])
DISTRICT = _REST[0] if _REST else "gamla-stan"
if DISTRICT == "gamla-stan":
    SOURCE = os.path.join(ROOT, "renderer", "output", "gamla-stan-color.png")
    OUT = os.path.join(ROOT, "diffusion", "out", "gamla-stan-tiles-full.png")
    CKPT = os.path.join(ROOT, "diffusion", "out", "gamla-stan-tiles-full.png.ckpt.photoreal")
    MEDIA = r"C:\Users\<user>\AppData\Local\Cursor\AgentStores\cursor_agent_stores\bc-9fb1ccf5-07b1-4b02-a46b-2137f289601b\files\media\gamla-stan-tiles-full.png"
    REQUIRE_CKPT = True
elif DISTRICT == "ostermalm":
    SOURCE = os.path.join(ROOT, "renderer", "output", "ostermalm-color.png")
    OUT = os.path.join(ROOT, "diffusion", "out", "ostermalm-tiles-full.png")
    CKPT = OUT + ".ckpt"
    MEDIA = ""
    REQUIRE_CKPT = False
elif DISTRICT == "kungsholmen":
    SOURCE = os.path.join(ROOT, "renderer", "output", "kungsholmen-color.png")
    OUT = os.path.join(ROOT, "diffusion", "out", "kungsholmen-tiles-full.png")
    CKPT = OUT + ".ckpt"
    MEDIA = ""
    REQUIRE_CKPT = False
elif DISTRICT == "djurgarden":
    SOURCE = os.path.join(ROOT, "renderer", "output", "djurgarden-color.png")
    OUT = os.path.join(ROOT, "diffusion", "out", "djurgarden-tiles-full.png")
    CKPT = OUT + ".ckpt"
    MEDIA = ""
    REQUIRE_CKPT = False
elif DISTRICT == "vasastan":
    SOURCE = os.path.join(ROOT, "renderer", "output", "vasastan-color.png")
    OUT = os.path.join(ROOT, "diffusion", "out", "vasastan-tiles-full.png")
    CKPT = OUT + ".ckpt"
    MEDIA = ""
    REQUIRE_CKPT = False
elif DISTRICT == "adolf-fredrik":
    SOURCE = os.path.join(ROOT, "renderer", "output", "adolf-fredrik-color.png")
    OUT = os.path.join(ROOT, "diffusion", "out", "adolf-fredrik-tiles-full.png")
    CKPT = OUT + ".ckpt"
    MEDIA = ""
    REQUIRE_CKPT = False
elif DISTRICT == "humlegarden":
    SOURCE = os.path.join(ROOT, "renderer", "output", "humlegarden-color.png")
    OUT = os.path.join(ROOT, "diffusion", "out", "humlegarden-tiles-full.png")
    CKPT = OUT + ".ckpt"
    MEDIA = ""
    REQUIRE_CKPT = False
elif DISTRICT == "gardet":
    SOURCE = os.path.join(ROOT, "renderer", "output", "gardet-color.png")
    OUT = os.path.join(ROOT, "diffusion", "out", "gardet-tiles-full.png")
    CKPT = OUT + ".ckpt"
    MEDIA = ""
    REQUIRE_CKPT = False
elif DISTRICT == "odenplan":
    SOURCE = os.path.join(ROOT, "renderer", "output", "odenplan-color.png")
    OUT = os.path.join(ROOT, "diffusion", "out", "odenplan-tiles-full.png")
    CKPT = OUT + ".ckpt"
    MEDIA = ""
    REQUIRE_CKPT = False
elif DISTRICT == "observatorielunden":
    SOURCE = os.path.join(ROOT, "renderer", "output", "observatorielunden-color.png")
    OUT = os.path.join(ROOT, "diffusion", "out", "observatorielunden-tiles-full.png")
    CKPT = OUT + ".ckpt"
    MEDIA = ""
    REQUIRE_CKPT = False
elif DISTRICT == "villastaden":
    SOURCE = os.path.join(ROOT, "renderer", "output", "villastaden-color.png")
    OUT = os.path.join(ROOT, "diffusion", "out", "villastaden-tiles-full.png")
    CKPT = OUT + ".ckpt"
    MEDIA = ""
    REQUIRE_CKPT = False
elif DISTRICT == "tessinparken":
    SOURCE = os.path.join(ROOT, "renderer", "output", "tessinparken-color.png")
    OUT = os.path.join(ROOT, "diffusion", "out", "tessinparken-tiles-full.png")
    CKPT = OUT + ".ckpt"
    MEDIA = ""
    REQUIRE_CKPT = False
elif DISTRICT == "norra-djurgarden":
    SOURCE = os.path.join(ROOT, "renderer", "output", "norra-djurgarden-color.png")
    OUT = os.path.join(ROOT, "diffusion", "out", "norra-djurgarden-tiles-full.png")
    CKPT = OUT + ".ckpt"
    MEDIA = ""
    REQUIRE_CKPT = False
elif DISTRICT == "norrmalm":
    SOURCE = os.path.join(ROOT, "renderer", "output", "norrmalm-color.png")
    OUT = os.path.join(ROOT, "diffusion", "out", "norrmalm-tiles-full.png")
    CKPT = OUT + ".ckpt"
    MEDIA = ""
    REQUIRE_CKPT = False
elif DISTRICT == "pampas":
    SOURCE = os.path.join(ROOT, "renderer", "output", "pampas-color.png")
    OUT = os.path.join(ROOT, "diffusion", "out", "pampas-tiles-full.png")
    CKPT = OUT + ".ckpt"
    MEDIA = ""
    REQUIRE_CKPT = False
elif DISTRICT == "vanadislunden":
    SOURCE = os.path.join(ROOT, "renderer", "output", "vanadislunden-color.png")
    OUT = os.path.join(ROOT, "diffusion", "out", "vanadislunden-tiles-full.png")
    CKPT = OUT + ".ckpt"
    MEDIA = ""
    REQUIRE_CKPT = False
elif DISTRICT == "albano":
    SOURCE = os.path.join(ROOT, "renderer", "output", "albano-color.png")
    OUT = os.path.join(ROOT, "diffusion", "out", "albano-tiles-full.png")
    CKPT = OUT + ".ckpt"
    MEDIA = ""
    REQUIRE_CKPT = False
elif DISTRICT == "hjorthagen":
    SOURCE = os.path.join(ROOT, "renderer", "output", "hjorthagen-color.png")
    OUT = os.path.join(ROOT, "diffusion", "out", "hjorthagen-tiles-full.png")
    CKPT = OUT + ".ckpt"
    MEDIA = ""
    REQUIRE_CKPT = False
else:
    raise SystemExit("run_md_full.py takes gamla-stan, ostermalm, kungsholmen, djurgarden, vasastan, adolf-fredrik, humlegarden, gardet, odenplan, observatorielunden, villastaden, tessinparken, norra-djurgarden, norrmalm, pampas, vanadislunden, albano, or hjorthagen")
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
FULL_SIGMAS = [1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568]
WIN = 1024
STEP = 512
RAMP = 32.0
SEED = 5073
STRENGTH = 0.75
if PROFILE == "24gb":
    # Local overlap is 1024 - 512. A 1536 window with stride 1024 keeps that 512px overlap,
    # so the blend seams stay as wide while each 24 GB card covers the plate in fewer windows.
    WIN = 1536
    STEP = 1024
if WIN - STEP < 512:
    raise SystemExit("window overlap shrank below the local 512px seam")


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
        MODEL, torch_dtype=torch.bfloat16, local_files_only=os.path.isdir(MODEL)
    )
    pipe.load_lora_weights(LORA_REPO, adapter_name="mndf")
    pipe.set_adapters(["mndf"], adapter_weights=[SCALE])
    print(f"district {DISTRICT} scale {SCALE} strength {STRENGTH} cfg {TRUE_CFG_SCALE}", flush=True)
    if PROFILE == "24gb":
        print(f"profile 24gb window {WIN} stride {STEP} overlap {WIN - STEP}", flush=True)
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
    if os.path.exists(OUT):
        print(f"exists {os.path.getsize(OUT)}", flush=True)
        return 0
    if REQUIRE_CKPT and not os.path.exists(CKPT):
        print(f"missing photoreal checkpoint {CKPT}", flush=True)
        return 2
    source = Image.open(SOURCE).convert("RGB")
    width, height = source.size
    xs = origins(width)
    ys = origins(height)
    total = len(xs) * len(ys)
    print(f"source {width}x{height} windows {total} photoreal resume", flush=True)
    print(f"checkpoint {CKPT}", flush=True)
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
        print("fresh start", flush=True)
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
