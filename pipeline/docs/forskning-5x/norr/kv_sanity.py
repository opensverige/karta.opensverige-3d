"""Rented-card windows drawn with the KV cache (today from 14:10) against windows drawn without it this morning. Read-only."""
import glob, json, os, random, sys, time
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
out = sys.argv[1]
day = time.strftime("%Y-%m-%d")
def stamp(hm):
    return time.mktime(time.strptime(f"{day} {hm}", "%Y-%m-%d %H:%M"))
groups = {"kv cache, from 14:10": (stamp("14:10"), stamp("23:59")), "no cache, 07:30-09:00": (stamp("07:30"), stamp("09:00"))}
found = {key: [] for key in groups}
for block_path in glob.glob(os.path.join(ROOT, "diffusion", "blocks", "stockholm", "region-*", "block.json")):
    folder = os.path.dirname(block_path)
    block = json.load(open(block_path, encoding="utf-8"))
    for entry in block["windows"]:
        if entry.get("water", 0) > 0.3:
            continue
        path = os.path.join(folder, "windows", f"w_{entry['x']}_{entry['y']}.png")
        if not os.path.exists(path):
            continue
        t = os.path.getmtime(path)
        for key, (a, b) in groups.items():
            if a <= t <= b:
                found[key].append((folder, entry["x"], entry["y"], path))
random.seed(7)
def edges(grey):
    small = grey.reshape(256, 4, 256, 4).mean(axis=(1, 3))
    gx = np.abs(np.diff(small, axis=1))[:-1]; gy = np.abs(np.diff(small, axis=0))[:, :-1]
    return gx + gy
def flat(rgb):
    g = rgb.astype(np.int16).sum(axis=2)
    mx = g.copy(); mn = g.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            s = np.roll(np.roll(g, dy, 0), dx, 1); mx = np.maximum(mx, s); mn = np.minimum(mn, s)
    return float(((mx - mn) <= 6)[1:-1, 1:-1].mean())
canvases = {}
rows = {}
picks = {}
for key, items in found.items():
    random.shuffle(items)
    items = items[:60]
    picks[key] = items
    vals = []
    for folder, x, y, path in items:
        if folder not in canvases:
            canvases.clear(); canvases[folder] = Image.open(os.path.join(folder, "color.png")).convert("RGB")
        colour = np.asarray(canvases[folder].crop((x, y, x + 1024, y + 1024)), dtype=np.float32)
        window = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)
        a, b = edges(colour.mean(axis=2)).ravel(), edges(window.mean(axis=2)).ravel()
        vals.append((float(np.corrcoef(a, b)[0, 1]), flat(window.astype(np.uint8)), float(np.abs(colour.mean(axis=(0, 1)) - window.mean(axis=(0, 1))).mean())))
    if not vals:
        print(f"{key}: no windows on disk yet")
        continue
    v = np.array(vals)
    rows[key] = v
    print(f"{key}: windows on disk {len(found[key])}, measured {len(v)} | edge correlation median {np.median(v[:, 0]):.2f} (10th pct {np.percentile(v[:, 0], 10):.2f}, lowest {v[:, 0].min():.2f}) | flat share median {np.median(v[:, 1]):.2f} | mean colour shift {np.median(v[:, 2]):.1f}")
# a sheet: four windows of the first group beside their colour
key = "kv cache, from 14:10"
sheet = Image.new("RGB", (4 * 512 + 3 * 6, 2 * 512 + 6), (255, 255, 255))
canvases.clear()
for i, (folder, x, y, path) in enumerate(sorted(picks[key][:4])):
    colour = Image.open(os.path.join(folder, "color.png")).convert("RGB").crop((x, y, x + 1024, y + 1024))
    sheet.paste(colour.resize((512, 512), Image.Resampling.LANCZOS), (i * 518, 0))
    sheet.paste(Image.open(path).convert("RGB").resize((512, 512), Image.Resampling.LANCZOS), (i * 518, 518))
    print("sheet:", os.path.basename(folder), x, y, time.strftime("%H:%M:%S", time.localtime(os.path.getmtime(path))))
sheet.save(out, quality=90)

