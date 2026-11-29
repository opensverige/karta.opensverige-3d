"""Draw the windows of the test canvases the map's way, but each from its piece of the noise fixed to the ground.

usage: python docs/forskning-5x/e1/markbrus/ground_draw.py [prepare] [canvas ...]      (default: all four canvases)

Everything is the recipe of diffusion/run_block.py as it stands (imported, not copied): model, LoRA,
prompt, 8 sigmas, no guidance, KV cache on, each window alone and decoded in one piece. The one
difference is the starting noise: the recipe's own 64 x 64 cells (seed 5074) moved to where the
window lies in the map (ground_lib.py says how it is anchored), given to the pipeline as `latents`.

"prepare" only cuts the colour crops and copies the map's windows (CPU), and draws nothing.
Writes data/<canvas>/ground/w_<map x>_<map y>.png as each window is drawn, so a stopped run goes on
where it was, and data/<canvas>/draw.json. Local card only: it stops when something else is using the card.
"""
from __future__ import annotations

import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import ground_lib as gl  # noqa: E402

OTHERS_LIMIT_MIB = 3500  # more than this in use on the card by something else: a game, or another session drawing


def main():
    args = sys.argv[1:]
    only_prepare = "prepare" in args
    names = [a for a in args if a != "prepare"] or list(gl.CANVASES)
    canvases = gl.all_canvases(names)
    state = gl.blend_state()
    for canvas in canvases:
        differ = gl.prepare(canvas, state)
        shifts = sorted({canvas.shift(*place) for place in canvas.windows})
        print(
            f"{canvas.name}: north canvas {canvas.box()}, {len(canvas.windows)} windows, {len(canvas.water_windows)} water windows, "
            f"{len(shifts)} noise shifts; colour crops that differ from the grid shots: {differ}",
            flush=True,
        )
    if only_prepare:
        return
    used, load = gl.gpu_use()
    print(f"gpu before the run: {used} MiB in use, {load}% busy", flush=True)
    if used > 3000 or load > 60:
        raise SystemExit("the card is in use; not starting")

    import e1_joint as joint  # noqa: E402  loads torch and the recipe
    import torch  # noqa: E402

    recipe = joint.recipe
    pipe = joint.load_pipe()
    scale = pipe.vae_scale_factor
    channels = pipe.transformer.config.in_channels
    cells = gl.WIN // scale
    if scale != gl.CELL or cells != gl.PERIOD:
        raise SystemExit(f"the pipeline has {scale} px per cell and {cells} cells per window; ground_lib.py counts on {gl.CELL} and {gl.PERIOD}")
    # the recipe's noise: what the pipeline draws for one window from seed 5074
    one = joint.canvas_noise("tiled", channels, cells, cells, torch.device("cpu"), torch.bfloat16)
    began_all = time.perf_counter()
    done = 0
    total = sum(len(c.windows) for c in canvases)
    for canvas in canvases:
        os.makedirs(os.path.join(canvas.dir, "ground"), exist_ok=True)
        rows = []
        for (x, y) in canvas.windows:
            done += 1
            path = canvas.path("ground", x, y)
            sx, sy = canvas.shift(x, y)
            if os.path.exists(path):
                continue
            used, _ = gl.gpu_use()
            others = used - torch.cuda.memory_reserved() / 2**20
            if others > OTHERS_LIMIT_MIB:
                raise SystemExit(f"something else took {others:.0f} MiB of the card; stopped before window {x},{y} of {canvas.name}")
            tile = gl.Image.open(canvas.colour_tile(x, y)).convert("RGB")
            # the pattern is one[c, row mod 64, column mod 64]; the window's first cell lies at (sy, sx) in it
            piece = torch.roll(one, shifts=(-sy, -sx), dims=(1, 2))
            packed = piece.reshape(1, channels, cells * cells).transpose(1, 2).contiguous()
            torch.cuda.empty_cache()
            began = time.perf_counter()
            image = pipe(
                prompt=recipe.PROMPT,
                negative_prompt=recipe.NEGATIVE,
                image=tile,
                width=gl.WIN,
                height=gl.WIN,
                output_resolution=gl.WIN,
                sigmas=recipe.FULL_SIGMAS[: recipe.NUM_INFERENCE_STEPS],
                true_cfg_scale=recipe.TRUE_CFG_SCALE,
                use_kv_cache=True,
                latents=packed,
            ).images[0].convert("RGB")
            if image.size != (gl.WIN, gl.WIN):
                raise SystemExit(f"the pipeline gave {image.size}")
            image.save(path + ".tmp", format="PNG")
            os.replace(path + ".tmp", path)
            seconds = time.perf_counter() - began
            rows.append({"x": x, "y": y, "shift": [sx, sy], "seconds": round(seconds, 1)})
            print(f"{canvas.name} window {done}/{total} x={x} y={y} noise shift {sx},{sy} {seconds:.1f}s  ({time.perf_counter() - began_all:.0f}s in all)", flush=True)
        if rows:
            info = {
                "what": "run_block.py's recipe, each window alone with the KV cache, started from the recipe's noise (seed 5074) moved to the window's place in the map",
                "anchor": {"x": canvas.layout.anchor_x, "y": canvas.layout.anchor_y, "note": "north canvas px of the corner of shot 0,-1, which the window grid is counted from"},
                "periodPx": gl.PERIOD * gl.CELL,
                "windows": rows,
                "secondsPerWindow": round(sum(r["seconds"] for r in rows) / len(rows), 1),
                "peakGB": round(torch.cuda.max_memory_allocated() / 2**30, 2),
            }
            with open(os.path.join(canvas.dir, "draw.json"), "w", encoding="utf-8") as handle:
                json.dump(info, handle, indent=1)
    print(f"done: {total} windows, {time.perf_counter() - began_all:.0f}s", flush=True)


if __name__ == "__main__":
    main()
