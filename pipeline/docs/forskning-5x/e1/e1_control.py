"""E1 control: is the shared-latent picture softer because of its noise, or because of its neighbours?

usage: python docs/forskning-5x/e1/e1_control.py

Draws the middle window of the test canvas ALONE (a canvas of one window, same loop as e1_joint.py),
starting from exactly the noise that window has in the shared-latent runs: the 64 x 64 cells of the
canvas noise field that lie under it. Everything is then as in the shared-latent run except that
no neighbour takes part. Writes data/control/w_768_768.png and prints its edge energy beside the
same window from the other runs.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "diffusion")]
import e1_joint as joint  # noqa: E402
import e1_lib as lib  # noqa: E402
import measure_baseline as mb  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from PIL import Image  # noqa: E402

recipe = joint.recipe


def main():
    lib.gpu_must_be_free()
    colour = lib.colour_canvas()
    x, y = lib.ORIGINS[4]
    tile = colour.crop((x, y, x + lib.WIN, y + lib.WIN))
    pipe = joint.load_pipe()
    scale = pipe.vae_scale_factor
    channels = pipe.transformer.config.in_channels
    cells, canvas_cells = lib.WIN // scale, lib.SIZE // scale
    field = joint.canvas_noise("field", channels, canvas_cells, cells, pipe._execution_device, torch.bfloat16)
    crop = field[:, y // scale : y // scale + cells, x // scale : x // scale + cells].contiguous()
    joint.canvas_noise = lambda *args, **kwargs: crop  # the loop asks for its noise once
    canvas, _ = joint.joint_sample(pipe, tile, "a")
    out = os.path.join(lib.DATA, "control")
    os.makedirs(out, exist_ok=True)
    joint.decode_window(pipe, canvas, 0, 0).save(os.path.join(out, f"w_{x}_{y}.png"))
    pipe.maybe_free_model_hooks()

    def numbers(path):
        picture = np.asarray(Image.open(path).convert("RGB"))
        return float(mb.grad(mb.luma(picture)).mean()), mb.flat_share(picture[256:768, 256:768], 8)

    for name in ("control", "baseline", "joint-a", "joint", "joint-alternate", "joint-cut", "joint-allcut"):
        path = os.path.join(lib.DATA, name, f"w_{x}_{y}.png")
        if os.path.exists(path):
            energy, flat = numbers(path)
            print(f"{name:16} window {x},{y}: edge energy {energy:.2f}, flat share of the middle {flat:.3f}", flush=True)


if __name__ == "__main__":
    main()
