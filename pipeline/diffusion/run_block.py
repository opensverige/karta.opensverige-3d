"""Draw the redraw windows of one block. Several cards can share a block.

usage: python diffusion/run_block.py <block dir> [parts] [--ground-noise]

  <block dir>   holds color.png and block.json from scripts/plan_block.py
  parts         which share of the windows this card takes, as "k/n" or "k,m/n":
                "0/1" is all of them (default), "0,1/3" is two thirds, "2/3" the last third
  --ground-noise   start each window from the noise of its place in the map (see below).
                SIMCITY_GROUND_NOISE=1 in the environment does the same, and so does
                "groundNoise": true in block.json (the plan of a map drawn that way). Off by default.

Each window is written to <block dir>/windows/w_<x>_<y>.png as soon as it is drawn, so a stopped
run continues where it was, and the windows from several cards go into one folder.
diffusion/blend_block.py puts them together. Windows of open water are not in the list.

Recipe: the clean colour image with no noise mixed in, the prompt the LoRA's author publishes,
LoRA 1.0, no guidance, 8 steps.
SIMCITY_MODEL overrides the Qwen model path or repo. SIMCITY_DOWNLOAD=1 allows downloads.

Since 11 Nov the KV cache is on and each window is decoded in one piece. Measured on the local
RTX 5070: the cache gives the same picture in two thirds of the time (34 s to 24 s), and the
tiled decode changed the picture by 9 of 255 on average and left a 192 px grid. The windows drawn
before that used neither. SIMCITY_KV_CACHE=0 and SIMCITY_VAE_TILING=1 bring the old behaviour back.

Noise fixed to the ground (--ground-noise, added 12 Nov, off by default). Without it every window
starts from the same noise (the seed), so two windows that share ground start from different noise
there, draw it differently, and their cross-fade is soft (measured: edge energy 0.82 to 0.85 of a
window's own where two meet, 0.66 to 0.74 where four meet). With it the same noise is laid over
the map as a repeating pattern, one window (1024 px) to the period, and a window starts from the
piece under it: 0.97 and 0.95 to 0.97 (docs/forskning-5x/e1/). A window's place is block.json's
"offset" plus the window's x and y. Every plan counts "offset" from the corner of a grid shot, and
a shot is two periods wide, so the place in the pattern is the same from whichever shot corner it
is counted, and stays the same when the canvas grows. Without the option nothing is changed.
"""
from __future__ import annotations

import json
import os
import sys
import time

os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:False"
os.environ.pop("HF_HUB_OFFLINE", None)

import torch
from PIL import Image
from diffusers import QwenImage21Pipeline

Image.MAX_IMAGE_PIXELS = None

MODEL = os.environ.get("SIMCITY_MODEL", "addlabsviral/Qwen-Image-2.1-Turbo-4bit")
LOCAL_ONLY = os.environ.get("SIMCITY_DOWNLOAD") != "1"
LORA_REPO = "handful/mndf-pixel-qwen-image-2.1"
LORA_WEIGHT = "pytorch_lora_weights.safetensors"
SCALE = 1.0
TRUE_CFG_SCALE = 1.0
NUM_INFERENCE_STEPS = 8
FULL_SIGMAS = [1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568]
SEED = 5074
PROMPT = (
    "Repaint this 3D map render as mndfstyle isometric pixel-art map, "
    "keeping every road, building and tree in place"
)
NEGATIVE = (
    "blurry, low quality, text, watermark, deformed buildings, invented buildings, "
    "missing water, missing park"
)
BANNED = ("roof", "tile", "orange", "clay", "brick")


def parse_parts(text):
    picks, total = text.split("/")
    total = int(total)
    picks = sorted({int(value) for value in picks.split(",")})
    if total < 1 or not picks or picks[0] < 0 or picks[-1] >= total:
        raise SystemExit("parts is k/n or k,m/n with every k below n")
    return picks, total


def ground_noise_asked():
    """--ground-noise on the command line, or SIMCITY_GROUND_NOISE=1 (how a rented card can be told)."""
    return "--ground-noise" in sys.argv or os.environ.get("SIMCITY_GROUND_NOISE") == "1"


def recipe_noise(pipe, win):
    """The noise the pipeline itself starts one window from with the recipe's seed, as
    channels x cells x cells (a window drawn from it unmoved is the window the seed gives)."""
    from diffusers.utils.torch_utils import randn_tensor

    cells = win // pipe.vae_scale_factor
    channels = pipe.transformer.config.in_channels
    noise = randn_tensor(
        (1, 1, channels, cells, cells),
        generator=torch.Generator(device="cpu").manual_seed(SEED),
        device=torch.device("cpu"),
        dtype=torch.bfloat16,
    )
    return noise.view(channels, cells, cells)


def ground_latents(noise, map_x, map_y, scale):
    """The start of the window whose corner lies map_x, map_y px from the corner of a grid shot:
    the recipe's noise as a pattern over the map, the piece under the window, packed as the
    pipeline takes it in `latents`."""
    if map_x % scale or map_y % scale:
        raise SystemExit(f"a window at {map_x},{map_y} does not lie on whole cells of {scale} px")
    channels, cells = noise.shape[0], noise.shape[-1]
    piece = torch.roll(noise, shifts=(-((map_y // scale) % cells), -((map_x // scale) % cells)), dims=(1, 2))
    return piece.reshape(1, channels, cells * cells).transpose(1, 2).contiguous()


def load_pipe(model=None, local_only=None, vae_tiling=False):
    """The pipeline with the style LoRA, set up as every card draws with it.
    bidrag/bidrag.py (the contributors' program) uses this too, so the recipe lives here only."""
    model = model or MODEL
    local_only = LOCAL_ONLY if local_only is None else local_only
    pipe = QwenImage21Pipeline.from_pretrained(
        model, torch_dtype=torch.bfloat16, local_files_only=local_only
    )
    pipe.load_lora_weights(
        LORA_REPO, weight_name=LORA_WEIGHT, adapter_name="mndf", local_files_only=local_only
    )
    pipe.set_adapters(["mndf"], adapter_weights=[SCALE])
    pipe.set_progress_bar_config(disable=True)
    pipe.enable_model_cpu_offload()
    if hasattr(pipe.vae, "enable_slicing"):
        pipe.vae.enable_slicing()
    # each window is decoded in one piece (9.3 GB at the peak); SIMCITY_VAE_TILING=1 decodes in tiles
    if hasattr(pipe.vae, "enable_tiling") and vae_tiling:
        pipe.vae.enable_tiling()
    return pipe


def draw_window(pipe, tile, win, kv_cache=True, latents=None):
    """One window drawn from its colour piece. latents: the start noise of its place in the map
    (ground_latents); without it the window starts from the recipe's seed."""
    torch.cuda.empty_cache()
    if latents is not None:
        # the noise of the window's place; the pipeline then draws no noise of its own
        start = {"latents": latents}
    else:
        start = {"generator": torch.Generator(device="cpu").manual_seed(SEED)}
    result = pipe(
        prompt=PROMPT,
        negative_prompt=NEGATIVE,
        image=tile,
        width=win,
        height=win,
        output_resolution=win,
        sigmas=FULL_SIGMAS[:NUM_INFERENCE_STEPS],
        true_cfg_scale=TRUE_CFG_SCALE,
        use_kv_cache=kv_cache,
        **start,
    )
    image = result.images[0].convert("RGB")
    if image.size != (win, win):
        image = image.resize((win, win), Image.Resampling.LANCZOS)
    return image


def main():
    args = [value for value in sys.argv[1:] if value != "--ground-noise"]
    if len(args) < 1:
        raise SystemExit("usage: run_block.py <block dir> [parts] [--ground-noise]")
    block_dir = args[0]
    parts_text = args[1] if len(args) > 1 else "0/1"
    ground = ground_noise_asked()
    # a parts.txt in the block folder wins, so the share of a waiting card can be changed
    override = os.path.join(block_dir, "parts.txt")
    if os.path.exists(override):
        parts_text = open(override, encoding="utf-8").read().strip()
    picks, total = parse_parts(parts_text)
    lowered = PROMPT.lower()
    for word in BANNED:
        if word in lowered:
            print(f"banned word in prompt: {word}", flush=True)
            return 2
    block = json.load(open(os.path.join(block_dir, "block.json"), encoding="utf-8"))
    # a map planned for it says so in its block.json ("groundNoise": true; Gothenburg, since 13 Nov)
    ground = ground or bool(block.get("groundNoise"))
    win = int(block["window"])
    out_dir = os.path.join(block_dir, "windows")
    os.makedirs(out_dir, exist_ok=True)
    mine = [entry for index, entry in enumerate(block["windows"]) if index % total in picks]
    # BLOCK_RANGE=a:b takes a slice of the list, so two cards can split a band between them
    span = os.environ.get("BLOCK_RANGE", "")
    if span:
        first, last = span.split(":")
        mine = mine[int(first) if first else None : int(last) if last else None]
    todo = [
        entry
        for entry in mine
        if not os.path.exists(os.path.join(out_dir, f"w_{entry['x']}_{entry['y']}.png"))
    ]
    if os.environ.get("BLOCK_ORDER") == "reverse":
        # a second card on the same band starts from the far end and meets the first one
        todo.reverse()
    print(
        f"block {block['name']} {block['width']}x{block['height']} windows {len(block['windows'])} "
        f"mine {len(mine)} left {len(todo)} parts {picks}/{total}",
        flush=True,
    )
    kv_cache = os.environ.get("SIMCITY_KV_CACHE", "1") != "0"
    vae_tiling = os.environ.get("SIMCITY_VAE_TILING", "0") == "1"
    print(
        f"window {win} lora {SCALE} cfg {TRUE_CFG_SCALE} steps {NUM_INFERENCE_STEPS} seed {SEED} noise 0 "
        f"kv cache {'on' if kv_cache else 'off'} decode {'tiled' if vae_tiling else 'in one piece'}",
        flush=True,
    )
    print(f"prompt {PROMPT}", flush=True)
    if ground:
        if "offset" not in block:
            print("block.json has no offset: the windows' place in the map is not known, so --ground-noise cannot be used", flush=True)
            return 2
        print(
            f"start noise fixed to the ground: the seed's noise as a pattern of {win} px over the map, "
            f"block offset {block['offset']['x']},{block['offset']['y']}",
            flush=True,
        )
    if not todo:
        print("nothing left", flush=True)
        return 0
    source = Image.open(os.path.join(block_dir, "color.png")).convert("RGB")
    if source.size != (block["width"], block["height"]):
        print(f"color.png is {source.size}", flush=True)
        return 2
    pipe = load_pipe(vae_tiling=vae_tiling)
    noise = recipe_noise(pipe, win) if ground else None
    started = time.time()
    for number, entry in enumerate(todo, 1):
        x, y = entry["x"], entry["y"]
        if os.path.exists(os.path.join(out_dir, f"w_{x}_{y}.png")):
            continue  # another card delivered it while this one was working
        tile = source.crop((x, y, x + win, y + win))
        latents = ground_latents(noise, block["offset"]["x"] + x, block["offset"]["y"] + y, pipe.vae_scale_factor) if ground else None
        image = draw_window(pipe, tile, win, kv_cache, latents)
        path = os.path.join(out_dir, f"w_{x}_{y}.png")
        image.save(path + ".tmp", format="PNG")
        os.replace(path + ".tmp", path)
        print(f"window {number}/{len(todo)} x={x} y={y} {time.time() - started:.0f}s", flush=True)
    print(f"done {len(todo)} windows in {time.time() - started:.0f}s", flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except torch.OutOfMemoryError as error:
        print(f"GPU out of memory: {error}", flush=True)
        sys.exit(1)
