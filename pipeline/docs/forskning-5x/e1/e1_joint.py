"""E1: draw the test canvas as ONE picture. One latent for the whole canvas; at every step the
windows' predictions are averaged before the step is taken (MultiDiffusion).

usage: python docs/forskning-5x/e1/e1_joint.py [--out joint] [--schedule sf|alternate|both|a] [--selfcheck]

Reads   the colour canvas (e1_lib.colour_canvas) and the recipe of diffusion/run_block.py:
        model, LoRA, prompt, sigmas, seed. Nothing of the recipe is changed.
Writes  data/<out>/w_<x>_<y>.png   the nine windows of grid A, each decoded in one piece
        data/<out>/canvas.png      those nine blended with the weights of diffusion/blend_map.py
        data/<out>/latent.pt       the canvas latent after the last step
        data/<out>/run.json        times per stage, model calls, peak memory

How it differs from run_block.py. There, each 1024 px window is denoised alone to a finished
picture, and finished pixels are cross-faded. Here:
- the noise is one field for the canvas (160 x 160 latent cells for 2560 px), from the same seed;
- at each of the 8 steps every window of the step's grid is cut out of the canvas latent and run
  through the model with ITS OWN colour crop as condition (text encoder and VAE, as in the
  pipeline). The predictions are put back with a tent weight, flat over the middle 512 px and
  falling to zero at the window's edge, and divided by the summed weight. One Euler step is then
  taken on the whole canvas. This is the loop tiny.london publishes (https://tiny.london/how/);
- grid A is the map's own windows. Grid B is shifted half a step (384 px), so what is a window
  edge in one grid is a window middle in the other;
- schedule "sf" (the default): one grid per step, A on even steps and B on odd, and both grids on
  the last two steps. That is 10 model calls per window on a large canvas instead of 8.
  "alternate" never runs both, "both" runs both at every step, "a" uses grid A only.
- on a step with grid B alone, B does not reach the outer 384 px of the canvas. There the A
  windows that touch that ring are run too and count only where B has no weight. A large map has
  the same at its outer edge and nowhere else.
- the KV cache is off. Its keys and values are per window (about 2.8 GB each) and every window is
  needed again at every step, so nine and four of them would have to be kept at once.

--selfcheck draws one window three ways (the pipeline without the cache, this loop on a canvas of
one window, the pipeline with the cache) and prints how much they differ. The loop is right when
the first two agree as closely as the first and the third.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "diffusion")]
import run_block as recipe  # noqa: E402  sets the CUDA allocator before torch is loaded

import numpy as np  # noqa: E402
import torch  # noqa: E402
from diffusers import QwenImage21Pipeline  # noqa: E402
from diffusers.pipelines.qwenimage21.pipeline_qwenimage21 import (  # noqa: E402
    calculate_dimensions,
    calculate_shift,
    retrieve_timesteps,
)
from diffusers.utils.torch_utils import randn_tensor  # noqa: E402

import e1_lib as lib  # noqa: E402

WIN, STEP = lib.WIN, lib.STEP
FLAT = 512  # px in the middle of a window that count fully
timers: dict[str, list[float]] = {}


def timed(obj, name, label):
    inner = getattr(obj, name)

    def outer(*args, **kwargs):
        torch.cuda.synchronize()
        start = time.perf_counter()
        value = inner(*args, **kwargs)
        torch.cuda.synchronize()
        timers.setdefault(label, []).append(time.perf_counter() - start)
        return value

    setattr(obj, name, outer)


def load_pipe():
    pipe = QwenImage21Pipeline.from_pretrained(recipe.MODEL, torch_dtype=torch.bfloat16, local_files_only=recipe.LOCAL_ONLY)
    pipe.load_lora_weights(recipe.LORA_REPO, weight_name=recipe.LORA_WEIGHT, adapter_name="mndf", local_files_only=recipe.LOCAL_ONLY)
    pipe.set_adapters(["mndf"], adapter_weights=[recipe.SCALE])
    pipe.set_progress_bar_config(disable=True)
    pipe.enable_model_cpu_offload()
    pipe.vae.enable_slicing()
    timed(pipe, "encode_prompt", "text")
    timed(pipe.transformer, "forward", "call")
    timed(pipe.vae, "decode", "decode")
    timed(pipe.vae, "encode", "encode")
    return pipe


def tent(cells, flat_cells):
    """blend_map.window_weight() in latent cells: a ramp at each edge, flat in the middle."""
    edge = (cells - flat_cells) // 2
    ramp = torch.linspace(0.0, 1.0, edge + 1)[1:]
    line = torch.ones(cells)
    line[:edge] = ramp
    line[-edge:] = ramp.flip(0)
    return torch.clamp(line[:, None] * line[None, :], min=1e-3)


def cut(cells, overlap_cells, cross):
    """Weight for a step where every cell is to take its prediction from ONE window: nothing in the
    outer part of the overlap, everything past its middle, and a change-over `cross` cells wide
    between them. Two neighbouring windows sum to one."""
    line = torch.ones(cells)
    for d in range(overlap_cells):
        centre = d + 0.5
        value = float(centre > overlap_cells / 2) if cross <= 0 else min(max((centre - (overlap_cells - cross) / 2) / cross, 0.0), 1.0)
        line[d] = line[cells - 1 - d] = value
    return torch.clamp(line[:, None] * line[None, :], min=1e-3)


def canvas_noise(kind, channels, canvas_cells, cells, device, dtype):
    """The noise the canvas starts from, as (channels, rows, columns).

    field   one field for the whole canvas from the recipe's seed. Every window gets a different
            piece of it, and the pictures come out with a quarter less edge energy than the map's:
            the recipe's own 64 x 64 noise happens to have channel means that give a crisp picture
            (e1_noise.py, e1_noise_dc.py).
    tiled   the recipe's own 64 x 64 noise, repeated over the canvas. Every window, wherever it
            lies, then starts from that noise shifted around its edges, so it has the same values
            and the same channel means as in the map today, and two windows still have the same
            noise on the ground they share.
    """
    generator = torch.Generator(device="cpu").manual_seed(recipe.SEED)
    if kind == "tiled":
        one = randn_tensor((1, 1, channels, cells, cells), generator=generator, device=device, dtype=dtype).view(channels, cells, cells)
        times = -(-canvas_cells // cells)
        return one.repeat(1, times, times)[:, :canvas_cells, :canvas_cells].contiguous()
    return randn_tensor((1, 1, channels, canvas_cells, canvas_cells), generator=generator, device=device, dtype=dtype).view(channels, canvas_cells, canvas_cells)


def origins(size, first):
    return [(x, y) for y in range(first, size - WIN + 1, STEP) for x in range(first, size - WIN + 1, STEP)]


PRESETS = {
    "sf": "A,B,A,B,A,B,AB,AB",
    "alternate": "A,B,A,B,A,B,A,B",
    "both": "AB,AB,AB,AB,AB,AB,AB,AB",
    "a": "A,A,A,A,A,A,A,A",
    # as "alternate", but on the last two steps every cell takes its prediction from one window
    "cut": "A,B,A,B,A,B,Bc,Ac",
}


def schedule_of(name, steps, have_b):
    """One entry per step: the grids that run (A, B or AB), with a c when the step uses the cut weight."""
    plan = PRESETS.get(name, name).split(",")
    if len(plan) != steps or any(entry not in ("A", "B", "AB", "Ac", "Bc", "ABc") for entry in plan):
        raise SystemExit(f"schedule {name}: {steps} entries of A, B, AB, Ac, Bc, ABc")
    if not have_b:  # a canvas of one window has no shifted grid
        plan = ["A" + ("c" if entry.endswith("c") else "") for entry in plan]
    return plan


@torch.no_grad()
def conditions(pipe, colour, places):
    """Per window what the model is conditioned on: the text encoder's reading of prompt and colour
    crop, and the VAE's latent of the crop. All text first, then all VAE, so each model is moved
    to the card once."""
    device = pipe._execution_device
    side_w, side_h, _ = calculate_dimensions(WIN * WIN, 1.0)
    channels = pipe.transformer.config.in_channels
    cells = WIN // pipe.vae_scale_factor
    tiles = [colour.crop((x, y, x + WIN, y + WIN)).convert("RGBA") for x, y in places]
    entries = []
    for tile in tiles:
        resized = pipe.image_processor.resize(tile, width=side_w, height=side_h)
        embeds, mask, pad = pipe.encode_prompt(image=[resized], prompt=recipe.PROMPT, device=device, num_images_per_prompt=1)
        # one slot per 2 x 2 latent cells of the picture being drawn, as in the pipeline
        pad = torch.cat([pad, pad.new_ones(pad.shape[0], cells * cells // 4)], dim=1)
        entries.append({"embeds": embeds, "mask": mask, "pad": pad})
    for entry, tile in zip(entries, tiles):
        pixels = pipe.image_processor.preprocess(tile, width=side_w, height=side_h).unsqueeze(2)
        unused = torch.zeros(1, cells * cells, channels, dtype=entry["embeds"].dtype)
        _, entry["image"] = pipe.prepare_latents([pixels], 1, channels, WIN, WIN, entry["embeds"].dtype, device, None, latents=unused)
    shapes = [[(1, side_h // pipe.vae_scale_factor, side_w // pipe.vae_scale_factor), (1, cells, cells)]]
    return entries, shapes


@torch.no_grad()
def joint_sample(pipe, colour, schedule_name, say=print, cross=2, noise_kind="field"):
    """The canvas latent after the last step, and what the run did."""
    device = pipe._execution_device
    size = colour.size[0]
    scale = pipe.vae_scale_factor
    channels = pipe.transformer.config.in_channels
    cells, canvas_cells = WIN // scale, size // scale
    grid_a, grid_b = origins(size, 0), origins(size, STEP // 2)
    sigmas_in = recipe.FULL_SIGMAS[: recipe.NUM_INFERENCE_STEPS]
    schedule = schedule_of(schedule_name, len(sigmas_in), bool(grid_b))
    if "B" not in "".join(schedule):
        grid_b = []
    say(f"canvas {size} px, latent {canvas_cells} x {canvas_cells} x {channels}; grid A {len(grid_a)} windows, grid B {len(grid_b)}; schedule {' '.join(schedule)}")

    entries, shapes = conditions(pipe, colour, grid_a + grid_b)
    for entry, (x, y) in zip(entries, grid_a + grid_b):
        entry["box"] = (y // scale, x // scale)
    in_a, in_b = entries[: len(grid_a)], entries[len(grid_a) :]
    say(f"conditions for {len(entries)} windows: text {sum(timers.get('text', [])):.0f}s, VAE {sum(timers.get('encode', [])):.0f}s")

    dtype = entries[0]["embeds"].dtype
    weights, rings = {}, {}
    for kind, shape in (("tent", tent(cells, FLAT // scale)), ("cut", cut(cells, (WIN - STEP) // scale, cross))):
        weights[kind] = shape.to(device)
        # where grid B has no weight, the A windows carry the step
        b_sum = torch.zeros(canvas_cells, canvas_cells, device=device)
        for entry in in_b:
            r, c = entry["box"]
            b_sum[r : r + cells, c : c + cells] += weights[kind]
        rings[kind] = torch.clamp(1.0 - b_sum, 0.0, 1.0)

    canvas = canvas_noise(noise_kind, channels, canvas_cells, cells, device, dtype)

    mu = calculate_shift(
        cells * cells,
        pipe.scheduler.config.get("base_image_seq_len", 256),
        pipe.scheduler.config.get("max_image_seq_len", 4096),
        pipe.scheduler.config.get("base_shift", 0.5),
        pipe.scheduler.config.get("max_shift", 1.15),
    )
    timesteps, _ = retrieve_timesteps(pipe.scheduler, len(sigmas_in), device, sigmas=sigmas_in, mu=mu)
    sigmas = pipe.scheduler.sigmas.to(device=device, dtype=torch.float32)

    calls_per_step = []
    started = time.perf_counter()
    for i, t in enumerate(timesteps):
        work = []
        kind = "cut" if schedule[i].endswith("c") else "tent"
        grids = schedule[i].rstrip("c")
        weight, ring = weights[kind], rings[kind]
        if "A" in grids:
            work += [(entry, weight) for entry in in_a]
        if "B" in grids:
            work += [(entry, weight) for entry in in_b]
        if grids == "B":
            for entry in in_a:
                r, c = entry["box"]
                part = weight * ring[r : r + cells, c : c + cells]
                if float(part.max()) > 0:
                    work.append((entry, part))
        velocity = torch.zeros(channels, canvas_cells, canvas_cells, device=device, dtype=torch.float32)
        total = torch.zeros(1, canvas_cells, canvas_cells, device=device, dtype=torch.float32)
        timestep = t.expand(1).to(dtype)
        for entry, part in work:
            r, c = entry["box"]
            window = canvas[:, r : r + cells, c : c + cells].reshape(1, channels, cells * cells).transpose(1, 2)
            with pipe.transformer.cache_context("cond"):
                out = pipe.transformer(
                    hidden_states=torch.cat([entry["image"], window], dim=1),
                    timestep=timestep / 1000,
                    encoder_hidden_states=entry["embeds"],
                    encoder_hidden_states_mask=entry["mask"],
                    img_shapes=shapes,
                    img_mask=entry["pad"],
                    attention_kwargs={},
                    kv_cache=None,
                    kv_cache_mode=None,
                    return_dict=False,
                )[0]
            raw = out[:, -window.size(1) :].transpose(1, 2).reshape(channels, cells, cells)
            velocity[:, r : r + cells, c : c + cells] += raw.float() * part
            total[:, r : r + cells, c : c + cells] += part
        if float(total.min()) <= 0:
            raise SystemExit(f"step {i}: part of the canvas has no window")
        # the scheduler's own step: sample + (sigma_next - sigma) * model output, summed in float32
        # and kept in the model's dtype
        if len(work) == 1 and cells == canvas_cells:
            # one window is the whole canvas: to the bit what the scheduler does (it multiplies in the model's dtype)
            canvas = (canvas.float() + (sigmas[i + 1] - sigmas[i]) * raw).to(dtype)
        else:
            canvas = (canvas.float() + (sigmas[i + 1] - sigmas[i]) * velocity / total).to(dtype)
        calls_per_step.append(len(work))
        say(f"step {i + 1}/{len(timesteps)} grid {schedule[i]} {len(work)} calls, {time.perf_counter() - started:.0f}s")
    info = {
        "size": size,
        "gridA": grid_a,
        "gridB": grid_b,
        "schedule": schedule,
        "callsPerStep": calls_per_step,
        "calls": sum(calls_per_step),
        "sigmas": [round(float(s), 6) for s in sigmas],
    }
    return canvas, info


@torch.no_grad()
def decode_window(pipe, canvas, x, y):
    """One 1024 px window of the canvas latent, decoded in one piece as the recipe does."""
    scale = pipe.vae_scale_factor
    cells = WIN // scale
    latent = canvas[:, y // scale : y // scale + cells, x // scale : x // scale + cells]
    latent = latent.reshape(1, latent.shape[0], 1, cells, cells).to(pipe.vae.dtype)
    mean = torch.tensor(pipe.vae.config.latents_mean).view(1, pipe.vae.config.z_dim, 1, 1, 1).to(latent.device, latent.dtype)
    std = torch.tensor(pipe.vae.config.latents_std).view(1, pipe.vae.config.z_dim, 1, 1, 1).to(latent.device, latent.dtype)
    image = pipe.vae.decode(latent * std + mean, return_dict=False)[0][:, :, 0]
    return pipe.image_processor.postprocess(image, output_type="pil")[0].convert("RGB")


def selfcheck(pipe, colour):
    x, y = lib.ORIGINS[4]
    tile = colour.crop((x, y, x + WIN, y + WIN))

    def shipped(cache):
        torch.cuda.empty_cache()
        return pipe(
            prompt=recipe.PROMPT,
            negative_prompt=recipe.NEGATIVE,
            image=tile,
            width=WIN,
            height=WIN,
            output_resolution=WIN,
            sigmas=recipe.FULL_SIGMAS[: recipe.NUM_INFERENCE_STEPS],
            true_cfg_scale=recipe.TRUE_CFG_SCALE,
            use_kv_cache=cache,
            generator=torch.Generator(device="cpu").manual_seed(recipe.SEED),
        ).images[0].convert("RGB")

    out = os.path.join(lib.DATA, "selfcheck")
    os.makedirs(out, exist_ok=True)
    plain = shipped(False)
    canvas, _ = joint_sample(pipe, tile, "sf")
    mine = decode_window(pipe, canvas, 0, 0)
    pipe.maybe_free_model_hooks()
    cached = shipped(True)
    for name, image in (("pipeline-no-cache", plain), ("loop", mine), ("pipeline-cache", cached)):
        image.save(os.path.join(out, name + ".png"))
    a, b, c = (np.asarray(v, dtype=np.float32) for v in (plain, mine, cached))
    print(f"selfcheck, mean difference of 255: loop against pipeline without cache {np.abs(a - b).mean():.3f}", flush=True)
    print(f"  pipeline with cache against without {np.abs(a - c).mean():.3f}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="joint")
    parser.add_argument("--schedule", default="sf", help="sf, alternate, both, a, cut, or eight entries such as A,B,A,B,A,B,Bc,Ac")
    parser.add_argument("--cross", type=int, default=2, help="latent cells (16 px each) of the change-over in a cut step")
    parser.add_argument("--noise", default="field", choices=("field", "tiled"), help="see canvas_noise()")
    parser.add_argument("--selfcheck", action="store_true")
    args = parser.parse_args()
    if recipe.TRUE_CFG_SCALE > 1:
        raise SystemExit("the recipe uses guidance; this loop has none")
    lib.gpu_must_be_free()
    colour = lib.colour_canvas()
    print(f"recipe: {recipe.MODEL}, LoRA {recipe.LORA_REPO} {recipe.SCALE}, steps {recipe.NUM_INFERENCE_STEPS}, seed {recipe.SEED}", flush=True)
    print(f"prompt {recipe.PROMPT}", flush=True)
    wall = time.perf_counter()
    pipe = load_pipe()
    loaded = time.perf_counter() - wall
    print(f"model loaded {loaded:.0f}s", flush=True)
    if args.selfcheck:
        selfcheck(pipe, colour)
        return 0
    out = os.path.join(lib.DATA, args.out)
    os.makedirs(out, exist_ok=True)
    torch.cuda.reset_peak_memory_stats()
    timers.clear()
    start = time.perf_counter()
    canvas, info = joint_sample(pipe, colour, args.schedule, say=lambda text: print(text, flush=True), cross=args.cross, noise_kind=args.noise)
    info["crossCells"] = args.cross
    info["noise"] = args.noise
    sampled = time.perf_counter() - start
    torch.save(canvas.float().cpu(), os.path.join(out, "latent.pt"))
    for x, y in lib.ORIGINS:
        decode_window(pipe, canvas, x, y).save(os.path.join(out, f"w_{x}_{y}.png"))
    pipe.maybe_free_model_hooks()
    total = time.perf_counter() - start
    from PIL import Image

    Image.fromarray(lib.blend(lib.load_windows(out)), "RGB").save(os.path.join(out, "canvas.png"))
    calls = timers.get("call", [])
    info.update(
        {
            "recipe": {"model": recipe.MODEL, "lora": recipe.LORA_REPO, "loraScale": recipe.SCALE, "prompt": recipe.PROMPT, "steps": recipe.NUM_INFERENCE_STEPS, "seed": recipe.SEED, "kvCache": False},
            "windows": len(lib.ORIGINS),
            "secondsTotal": round(total, 1),
            "secondsPerWindow": round(total / len(lib.ORIGINS), 1),
            "secondsSampling": round(sampled, 1),
            "secondsText": round(sum(timers.get("text", [])), 1),
            "secondsVaeEncode": round(sum(timers.get("encode", [])), 1),
            "secondsModelCalls": round(sum(calls), 1),
            "secondsPerCallMedian": round(float(np.median(calls)), 3),
            "secondsDecode": round(sum(timers.get("decode", [])), 1),
            "secondsLoad": round(loaded, 1),
            "peakGB": round(torch.cuda.max_memory_allocated() / 2**30, 2),
        }
    )
    with open(os.path.join(out, "run.json"), "w", encoding="utf-8") as handle:
        json.dump(info, handle, indent=1)
    print(json.dumps({k: v for k, v in info.items() if k not in ("gridA", "gridB", "recipe")}), flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except torch.OutOfMemoryError as error:
        print(f"GPU out of memory: {error}", flush=True)
        sys.exit(1)
