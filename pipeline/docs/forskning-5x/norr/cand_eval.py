"""The 13 E4 footprints: this morning's tiles before the fix, the map's tiles now, and the candidate."""
import json, os, sys
import numpy as np
from PIL import Image
ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sp = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, sp); sys.path.insert(0, os.path.join(ROOT, "docs", "forskning-5x")); sys.path.insert(0, os.path.join(ROOT, "docs", "forskning-5x", "e4"))
from e4_eval import stats
windows = json.load(open(os.path.join(sp, "e4", "windows.json")))
def cut(folder, x, y):
    pic = Image.new("RGB", (1024, 1024))
    for ty in range(y // 256, (y + 1023) // 256 + 1):
        for tx in range(x // 256, (x + 1023) // 256 + 1):
            pic.paste(Image.open(os.path.join(folder, f"{tx}_{ty}.jpg")).convert("RGB"), (tx * 256 - x, ty * 256 - y))
    return pic
fill = np.array([0.0, 78.0, 111.0], dtype=np.float32)
rows = {}
sheet_rows = []
for w in windows:
    x, y = w["x"], w["y"]
    folder = os.path.join(sp, "e4", f"{x}_{y}")
    colour = np.asarray(Image.open(os.path.join(folder, "colour.png")).convert("RGB"))
    water = np.asarray(Image.open(os.path.join(folder, "alpha.png")).convert("L")) > 127
    before = Image.open(os.path.join(sp, "tiles-before", f"{x}_{y}.png")).convert("RGB")
    now = cut(os.path.join(ROOT, "tiles", "stockholm-kommun_files", "17"), x, y)
    cand = cut(os.path.join(sp, "trial-g1", "cand_files", "17"), x, y)
    f_now = np.abs(np.asarray(now, dtype=np.float32) - fill).max(axis=2) < 14
    f_cand = np.abs(np.asarray(cand, dtype=np.float32) - fill).max(axis=2) < 14
    f_before = np.abs(np.asarray(before, dtype=np.float32) - fill).max(axis=2) < 14
    for tag, pic in (("before", before), ("now", now), ("candidate", cand)):
        rows.setdefault((w["kind"], tag), []).append(stats(np.asarray(pic), colour, water))
    added = int((f_now & ~f_before).sum()); kept = int((f_cand & ~f_before).sum()); dropped = int((f_now & ~f_cand).sum())
    print(f"{x:6d} {y:6d} {w['kind']:8s} fill added by today's test {added:7d} px, by the candidate {kept:7d} px, not filled by the candidate {dropped:6d} px")
    sheet_rows.append((dropped, x, y, colour, before, now, cand))
for (kind, tag), r in sorted(rows.items()):
    print(f"{kind:8s} {tag:9s} busy on water {np.mean([t[0] for t in r]):.3f} land drawn on water {np.mean([t[1] for t in r]):.3f} land edge correlation {np.nanmean([t[2] for t in r]):.3f}")
sheet_rows.sort(key=lambda t: -t[0])
page = Image.new("RGB", (4 * 520 - 8, 4 * 520 - 8), (255, 255, 255))
for r, (dropped, x, y, colour, before, now, cand) in enumerate(sheet_rows[:4]):
    for k, img in enumerate((Image.fromarray(colour), before, now, cand)):
        page.paste(img.resize((512, 512), Image.Resampling.LANCZOS), (k * 520, r * 520))
    print("sheet row", r, "window", x, y, "pixels the candidate does not fill:", dropped)
page.save(os.path.join(sp, "trial-g1", "candidate-sheet.jpg"), quality=88)
