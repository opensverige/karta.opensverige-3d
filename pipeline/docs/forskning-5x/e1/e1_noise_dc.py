"""E1 side test: what in the starting noise decides how much edge energy a window gets?

usage: python docs/forskning-5x/e1/e1_noise_dc.py

The middle window of the test canvas, drawn alone with the shipped recipe (KV cache on) from mixes
of two noise fields: N, the recipe's own (seed 5074), and M, another seed that gives a softer picture.
  swap means    M with each channel's mean set to N's, and N with M's
  swap coarse   M with its 8 x 8 block means (per channel) set to N's, and N with M's
Prints edge energy and flat share for each. Writes data/noise-dc/*.png and noise-dc.json.
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "diffusion")]
import e1_joint as joint  # noqa: E402
import e1_lib as lib  # noqa: E402
import e1_noise as noise  # noqa: E402
import torch  # noqa: E402

recipe = joint.recipe
OTHER = 3
BLOCK = 8


def field(seed, channels, cells):
    return joint.randn_tensor((1, 1, channels, cells, cells), generator=torch.Generator(device="cpu").manual_seed(seed), device=torch.device("cpu"), dtype=torch.bfloat16).view(channels, cells, cells).float()


def coarse(x):
    """Each 8 x 8 block replaced by its mean."""
    c, h, w = x.shape
    means = x.reshape(c, h // BLOCK, BLOCK, w // BLOCK, BLOCK).mean(dim=(2, 4))
    return means.repeat_interleave(BLOCK, dim=1).repeat_interleave(BLOCK, dim=2)


def main():
    lib.gpu_must_be_free()
    colour = lib.colour_canvas()
    x, y = lib.ORIGINS[4]
    tile = colour.crop((x, y, x + lib.WIN, y + lib.WIN))
    pipe = joint.load_pipe()
    channels = pipe.transformer.config.in_channels
    cells = lib.WIN // pipe.vae_scale_factor
    n, m = field(recipe.SEED, channels, cells), field(OTHER, channels, cells)
    mean = lambda v: v.mean(dim=(1, 2), keepdim=True)  # noqa: E731
    cases = {
        f"N (seed {recipe.SEED})": n,
        f"M (seed {OTHER})": m,
        "M with the channel means of N": m - mean(m) + mean(n),
        "N with the channel means of M": n - mean(n) + mean(m),
        "M with the 8x8 block means of N": m - coarse(m) + coarse(n),
        "N with the 8x8 block means of M": n - coarse(n) + coarse(m),
    }
    out = os.path.join(lib.DATA, "noise-dc")
    os.makedirs(out, exist_ok=True)
    rows = []
    for index, (name, start) in enumerate(cases.items()):
        packed = start.to(torch.bfloat16).reshape(1, channels, cells * cells).transpose(1, 2).contiguous()
        image = noise.draw(pipe, tile, latents=packed)
        image.save(os.path.join(out, f"case-{index}.png"))
        energy, flat = noise.numbers(image)
        rows.append({"case": name, "edgeEnergy": energy, "flat8Middle": flat, "noiseStd": round(float(start.std()), 4)})
        print(f"{name}: edge energy {energy}, flat share of the middle {flat}, noise std {float(start.std()):.4f}", flush=True)
    with open(os.path.join(out, "noise-dc.json"), "w", encoding="utf-8") as handle:
        json.dump(rows, handle, indent=1)


if __name__ == "__main__":
    main()
