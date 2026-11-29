"""Baseline measurements on the windows already on disk. CPU only, read-only on the project.

Writes results.json and review sheets into the folder given as argv[1].
"""
from __future__ import annotations

import glob
import io
import json
import os
import random
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
WIN, STEP = 1024, 768
CELL = 32


def luma(a):
    a = a.astype(np.float32)
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]


def grad(l):
    g = np.zeros_like(l)
    g[:, :-1] += np.abs(l[:, 1:] - l[:, :-1])
    g[:-1, :] += np.abs(l[1:, :] - l[:-1, :])
    return g


def flat_share(a, tol):
    """Share of pixels whose 3x3 neighbourhood spans at most tol levels in every channel."""
    a = a.astype(np.int16)
    h, w, _ = a.shape
    mx = a[1:-1, 1:-1].copy()
    mn = mx.copy()
    for dy in (0, 1, 2):
        for dx in (0, 1, 2):
            part = a[dy : h - 2 + dy, dx : w - 2 + dx]
            np.maximum(mx, part, out=mx)
            np.minimum(mn, part, out=mn)
    return float(((mx - mn).max(axis=2) <= tol).mean())


def colours(a):
    """Distinct colours, and how many 5-bit colours cover 90% of the pixels."""
    flat = a.reshape(-1, 3).astype(np.uint32)
    full = len(np.unique((flat[:, 0] << 16) | (flat[:, 1] << 8) | flat[:, 2]))
    q = flat >> 3
    counts = np.bincount((q[:, 0] << 10) | (q[:, 1] << 5) | q[:, 2], minlength=32768)
    counts = np.sort(counts)[::-1]
    need = int(np.searchsorted(np.cumsum(counts), 0.9 * flat.shape[0]) + 1)
    return full, need


def cells(g):
    h, w = g.shape
    return g.reshape(h // CELL, CELL, w // CELL, CELL).mean(axis=(1, 3))


def corr(a, b):
    a = a - a.mean()
    b = b - b.mean()
    d = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d > 0 else 0.0


def block_job(block_path):
    """Per window of one block: fidelity against the colour image, and style numbers."""
    block = json.load(open(block_path, encoding="utf-8"))
    folder = os.path.dirname(block_path)
    colour = Image.open(os.path.join(folder, "color.png")).convert("RGB")
    rows = []
    for entry in block["windows"]:
        x, y = entry["x"], entry["y"]
        path = os.path.join(folder, "windows", f"w_{x}_{y}.png")
        if not os.path.exists(path):
            continue
        red = np.asarray(Image.open(path).convert("RGB"))
        col = np.asarray(colour.crop((x, y, x + WIN, y + WIN)))
        lr, lc = luma(red), luma(col)
        gr, gc = grad(lr), grad(lc)
        cr, cc = cells(gr), cells(gc)
        # the same pictures at a quarter size: where the edges are
        small_r = lr.reshape(256, 4, 256, 4).mean(axis=(1, 3))
        small_c = lc.reshape(256, 4, 256, 4).mean(axis=(1, 3))
        mid_r, mid_c = red[256:768, 256:768], col[256:768, 256:768]
        tiny_r = red.reshape(16, 64, 16, 64, 3).mean(axis=(1, 3))
        tiny_c = col.reshape(16, 64, 16, 64, 3).mean(axis=(1, 3))
        rows.append(
            {
                "path": path,
                "block": block["name"],
                "x": x,
                "y": y,
                "water": entry.get("water", 0.0),
                "edgeCorr": corr(grad(small_r), grad(small_c)),
                "invented": float(((cc < 2.0) & (cr > 6.0)).mean()),
                "lost": float(((cc > 6.0) & (cr < 2.0)).mean()),
                "flatColourCells": float((cc < 2.0).mean()),
                "colourShift": float(np.abs(tiny_r - tiny_c).mean()),
                "energyRedraw": float(gr.mean()),
                "energyColour": float(gc.mean()),
                "flat4Redraw": flat_share(mid_r, 4),
                "flat4Colour": flat_share(mid_c, 4),
                "flat8Redraw": flat_share(mid_r, 8),
                "flat8Colour": flat_share(mid_c, 8),
                "flat0Redraw": flat_share(mid_r, 0),
            }
        )
    return rows


def pair_job(job):
    """Two windows side by side: how much they disagree where they overlap, and what blending costs."""
    left, right = job
    a = np.asarray(Image.open(left).convert("RGB")).astype(np.float32)[256:768, STEP:WIN]
    b = np.asarray(Image.open(right).convert("RGB")).astype(np.float32)[256:768, 0 : WIN - STEP]
    ramp = np.linspace(0.0, 1.0, WIN - STEP, dtype=np.float32)[None, :, None]
    mix = a * (1 - ramp) + b * ramp
    centre = np.asarray(Image.open(left).convert("RGB")).astype(np.float32)[256:768, 384:640]
    ea, eb, em, ec = (float(grad(luma(v)).mean()) for v in (a, b, mix, centre))
    mid = slice(96, 160)  # the middle of the ramp, where both windows weigh about the same
    return {
        "disagree": float(np.abs(a - b).mean()),
        "disagreeP95": float(np.percentile(np.abs(luma(a) - luma(b)), 95)),
        "softness": em / max((ea + eb) / 2, 1e-6),
        "softnessMid": float(grad(luma(mix))[:, mid].mean()) / max(float((grad(luma(a))[:, mid].mean() + grad(luma(b))[:, mid].mean()) / 2), 1e-6),
        "edgeVsCentre": ((ea + eb) / 2) / max(ec, 1e-6),
        "flat4Single": (flat_share(a.astype(np.uint8), 4) + flat_share(b.astype(np.uint8), 4)) / 2,
        "flat4Mix": flat_share(np.rint(mix).astype(np.uint8), 4),
    }


def tile_job(path):
    """What the tile format costs: bytes per megapixel and what JPEG does to flat areas."""
    image = Image.open(path).convert("RGB").crop((256, 256, 768, 768))
    arr = np.asarray(image)
    out = {}

    def size(fmt, **kw):
        buf = io.BytesIO()
        image.save(buf, fmt, **kw)
        return buf

    jpeg = size("JPEG", quality=90, subsampling=0)
    out["jpeg90"] = jpeg.tell()
    back = np.asarray(Image.open(io.BytesIO(jpeg.getvalue())).convert("RGB"))
    out["flat4Png"] = flat_share(arr, 4)
    out["flat4Jpeg"] = flat_share(back, 4)
    out["png"] = size("PNG", optimize=True).tell()
    out["webpLossless"] = size("WEBP", lossless=True, quality=80, method=4).tell()
    out["webp90"] = size("WEBP", quality=90, method=4).tell()
    for n in (48, 64, 256):
        pal = image.quantize(n, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        buf = io.BytesIO()
        pal.save(buf, "PNG", optimize=True)
        out[f"pal{n}Png"] = buf.tell()
        buf = io.BytesIO()
        pal.convert("RGB").save(buf, "WEBP", lossless=True, quality=80, method=4)
        out[f"pal{n}Webp"] = buf.tell()
        out[f"pal{n}Err"] = float(np.abs(np.asarray(pal.convert("RGB")).astype(np.float32) - arr).mean())
        out[f"pal{n}Flat4"] = flat_share(np.asarray(pal.convert("RGB")), 4)
    return out


def summary(values):
    v = np.asarray(values, dtype=np.float64)
    return {k: round(float(np.percentile(v, p)), 4) for k, p in (("p05", 5), ("p25", 25), ("p50", 50), ("p75", 75), ("p95", 95))} | {"mean": round(float(v.mean()), 4)}


def sheet(row, out_path):
    """Colour image beside the redraw, for the eye."""
    folder = os.path.dirname(os.path.dirname(row["path"]))
    colour = Image.open(os.path.join(folder, "color.png")).convert("RGB").crop((row["x"], row["y"], row["x"] + WIN, row["y"] + WIN))
    page = Image.new("RGB", (2 * WIN + 16, WIN), (255, 255, 255))
    page.paste(colour, (0, 0))
    page.paste(Image.open(row["path"]).convert("RGB"), (WIN + 16, 0))
    page.save(out_path, quality=88)


def main():
    out_dir = sys.argv[1]
    os.makedirs(out_dir, exist_ok=True)
    random.seed(7)
    blocks = sorted(glob.glob(os.path.join(ROOT, "diffusion", "blocks", "stockholm", "region-*", "block.json")))
    blocks += sorted(glob.glob(os.path.join(ROOT, "diffusion", "blocks", "innerstad", "band-*", "block.json")))
    blocks = [b for b in blocks if os.path.exists(os.path.join(os.path.dirname(b), "color.png"))]
    if len(sys.argv) > 2:
        blocks = blocks[: int(sys.argv[2])]
    rows = []
    with Pool(6) as pool:
        for part in pool.imap_unordered(block_job, blocks):
            rows.extend(part)
            print(f"windows {len(rows)}", flush=True)
        have = {(r["block"], r["x"], r["y"]): r["path"] for r in rows}
        pairs = [(p, have[(b, x + STEP, y)]) for (b, x, y), p in have.items() if (b, x + STEP, y) in have]
        random.shuffle(pairs)
        pair_rows = pool.map(pair_job, pairs[:600], chunksize=8)
        land = [r["path"] for r in rows if r["water"] < 0.05]
        random.shuffle(land)
        tile_rows = pool.map(tile_job, land[:160], chunksize=4)
    result = {"windows": len(rows), "pairs": len(pair_rows), "tileSamples": len(tile_rows)}
    for key in ("edgeCorr", "invented", "lost", "colourShift", "energyRedraw", "energyColour", "flat4Redraw", "flat4Colour", "flat8Redraw", "flat8Colour", "flat0Redraw"):
        result[key] = summary([r[key] for r in rows])
    land_rows = [r for r in rows if r["water"] < 0.05]
    result["landWindows"] = len(land_rows)
    for key in ("edgeCorr", "flat4Redraw", "flat4Colour", "flat8Redraw", "flat8Colour"):
        result[key + "Land"] = summary([r[key] for r in land_rows])
    for limit in (0.02, 0.05, 0.10):
        result[f"inventedOver{int(limit * 100)}pct"] = sum(r["invented"] > limit for r in rows)
        result[f"lostOver{int(limit * 100)}pct"] = sum(r["lost"] > limit for r in rows)
    for limit in (0.3, 0.4, 0.5):
        result[f"edgeCorrUnder{int(limit * 100)}"] = sum(r["edgeCorr"] < limit for r in rows)
    result["pairStats"] = {k: summary([p[k] for p in pair_rows]) for k in pair_rows[0]}
    mp = 512 * 512 / 1e6
    result["tileStats"] = {k: round(float(np.mean([t[k] for t in tile_rows])) / (mp if not k.startswith(("flat", "pal")) or k.endswith(("Png", "Webp")) and not k.startswith("flat") else 1), 4) for k in tile_rows[0]}
    worst_inv = sorted(rows, key=lambda r: -r["invented"])[:8]
    worst_lost = sorted(rows, key=lambda r: -r["lost"])[:6]
    worst_corr = sorted([r for r in rows if r["flatColourCells"] < 0.5], key=lambda r: r["edgeCorr"])[:6]
    median = sorted(land_rows, key=lambda r: r["edgeCorr"])[len(land_rows) // 2 : len(land_rows) // 2 + 2]
    for name, group in (("invented", worst_inv), ("lost", worst_lost), ("lowcorr", worst_corr), ("median", median)):
        for index, row in enumerate(group):
            sheet(row, os.path.join(out_dir, f"{name}-{index}.jpg"))
        result[name + "List"] = [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items() if k in ("block", "x", "y", "water", "edgeCorr", "invented", "lost", "colourShift")} for r in group]
    with open(os.path.join(out_dir, "rows.json"), "w", encoding="utf-8") as handle:
        json.dump(rows, handle)
    with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8") as handle:
        json.dump(result, handle, indent=1)
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
