"""E4, step 1: a water mask at full resolution for each test window, and the pre-painted inputs. CPU only.

Per window folder <out>/<x>_<y>/:
  colour.png    the colour image as the model gets it today
  alpha.png     the water mask, feathered inside the shore (255 = water)
  in_fill.png   the colour image with the water painted in the map's own water fill
  in_navy.png   the same with the water painted in one flat colour taken from the render
  v0.png        the window that is in the map
  v1.png        v0 with the water fill laid over the masked water, right up to the shore
"""
import json, os, sys
import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageFilter

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from mapgrid import SHOT, WIN, Layout

Image.MAX_IMAGE_PIXELS = None
GRID = os.path.join(ROOT, "renderer", "output", "grid")
MARGIN = 128
WATER_COLOUR = np.array([0.0, 78.0, 111.0], dtype=np.float32)


def water_texture(height, width, x0, y0):  # as diffusion/blend_map.py
    ys = ((np.arange(height, dtype=np.int64) + y0) // 4)[:, None]
    xs = ((np.arange(width, dtype=np.int64) + x0) // 4)[None, :]
    mixed = (xs * 73856093) ^ (ys * 19349663)
    return ((mixed & 255).astype(np.float32) / 255.0 - 0.5) * 5.0


def from_shots(layout, x0, y0, x1, y1, suffix, mode):
    out = Image.new(mode, (x1 - x0, y1 - y0))
    for sx in range(x0 // SHOT, (x1 - 1) // SHOT + 1):
        for sy in range(y0 // SHOT, (y1 - 1) // SHOT + 1):
            path = os.path.join(GRID, f"shot_{layout.cmin + sx}_{layout.rmax - sy}-{suffix}.png")
            if os.path.exists(path):
                out.paste(Image.open(path).convert(mode), (sx * SHOT - x0, sy * SHOT - y0))
    return out


def spread(mask, size, grow):
    plane = torch.from_numpy(np.ascontiguousarray(mask)).float()[None, None]
    if not grow:
        plane = 1.0 - plane
    plane = F.max_pool2d(plane, size, stride=1, padding=size // 2)
    if not grow:
        plane = 1.0 - plane
    return (plane[0, 0] > 0.5).numpy()


def fine_mask(colour, height, coarse):
    rgb = np.asarray(colour.filter(ImageFilter.BoxBlur(1)), dtype=np.float32)
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    dark_blue = (blue > red + 6) & (blue > green - 4) & (rgb.mean(axis=2) < 95)
    high = np.asarray(height, dtype=np.float32)
    seed = coarse & dark_blue
    if seed.sum() < 500:
        return np.zeros(coarse.shape, dtype=bool), None
    level = float(np.bincount(high[seed].round().astype(np.int64)).argmax())
    near = spread(coarse, 33, True)
    water = near & dark_blue & (np.abs(high - level) <= 3.0)
    water = spread(spread(water, 7, True), 7, False)   # close glints and pinholes
    water = spread(spread(water, 5, False), 5, True)   # drop specks
    return water, level


def main():
    windows = json.load(open(sys.argv[1]))
    out_root = sys.argv[2]
    layout = Layout(os.path.join(ROOT, "renderer", "boundary", "stockholm-shots.json"))
    small = Image.open(os.path.join(ROOT, "diffusion", "blocks", "stockholm", "water-small.png")).convert("L")
    for w in windows:
        x, y = w["x"], w["y"]
        x0, y0 = max(x - MARGIN, 0), max(y - MARGIN, 0)
        x1, y1 = min(x + WIN + MARGIN, layout.width), min(y + WIN + MARGIN, layout.height)
        colour = from_shots(layout, x0, y0, x1, y1, "color", "RGB")
        height = from_shots(layout, x0, y0, x1, y1, "height", "L")
        part = small.crop((x0 // 8, y0 // 8, -(-x1 // 8), -(-y1 // 8)))
        part = part.resize((part.width * 8, part.height * 8), Image.Resampling.NEAREST)
        left, top = x0 - (x0 // 8) * 8, y0 - (y0 // 8) * 8
        coarse = np.asarray(part.crop((left, top, left + (x1 - x0), top + (y1 - y0)))) > 127
        water, level = fine_mask(colour, height, coarse)
        inner = spread(water, 5, False)
        alpha_img = Image.fromarray((inner * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.5))
        box = (x - x0, y - y0, x - x0 + WIN, y - y0 + WIN)
        alpha = np.asarray(alpha_img.crop(box), dtype=np.float32)[..., None] / 255.0
        col = np.asarray(colour.crop(box), dtype=np.float32)
        wmask = water[box[1]:box[3], box[0]:box[2]]
        fill = WATER_COLOUR[None, None, :] + water_texture(WIN, WIN, x, y)[..., None]
        navy = np.median(col[wmask], axis=0) if wmask.sum() > 100 else WATER_COLOUR
        folder = os.path.join(out_root, f"{x}_{y}")
        os.makedirs(folder, exist_ok=True)
        save = lambda arr, name: Image.fromarray(np.clip(np.rint(arr), 0, 255).astype(np.uint8), "RGB").save(os.path.join(folder, name))
        save(col, "colour.png")
        alpha_img.crop(box).save(os.path.join(folder, "alpha.png"))
        save(col * (1 - alpha) + fill * alpha, "in_fill.png")
        save(col * (1 - alpha) + navy[None, None, :] * alpha, "in_navy.png")
        v0 = np.asarray(Image.open(os.path.join(ROOT, w["file"])).convert("RGB"), dtype=np.float32)
        save(v0, "v0.png")
        save(v0 * (1 - alpha) + fill * alpha, "v1.png")
        coarse_share = float(coarse[box[1]:box[3], box[0]:box[2]].mean())
        print(f"{x:6d} {y:6d} {w['kind']:8s} level {level} coarse mask {coarse_share:.3f} fine mask {float(wmask.mean()):.3f} render water colour {np.round(navy).astype(int).tolist()}", flush=True)


if __name__ == "__main__":
    main()
