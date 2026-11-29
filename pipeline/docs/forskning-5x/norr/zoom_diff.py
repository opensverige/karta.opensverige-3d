"""zoom_diff.py <blend dir> <out jpg> <a> <b> <name> ...  -- per site the 256 px square where ways a and b differ most: render, model, a, b
A name may carry its own square: name@x,y"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw
folder, out, one, two = sys.argv[1:5]
rows = []
for text in sys.argv[5:]:
    name, _, at = text.partition("@")
    if not os.path.exists(os.path.join(folder, f"{name}-render.png")):
        continue
    pics = {way: Image.open(os.path.join(folder, f"{name}-{way}.png")).convert("RGB") for way in ("render", "model", one, two)}
    diff = (np.abs(np.asarray(pics[one], dtype=np.int16) - np.asarray(pics[two], dtype=np.int16)).max(axis=2) > 20).astype(np.float32)
    total = diff.sum()
    sums = np.pad(diff.cumsum(axis=0).cumsum(axis=1), ((1, 0), (1, 0)))
    best, where = -1, (0, 0)
    for y in range(0, 1024 - 256 + 1, 32):
        for x in range(0, 1024 - 256 + 1, 32):
            s = sums[y + 256, x + 256] - sums[y, x + 256] - sums[y + 256, x] + sums[y, x]
            if s > best:
                best, where = s, (x, y)
    if at:
        where = tuple(int(v) for v in at.split(","))
    x, y = where
    print(f"{name}: {int(total)} px differ between {one} and {two}, square at {x},{y}")
    rows.append((name, [pics[way].crop((x, y, x + 256, y + 256)).resize((384, 384), Image.Resampling.LANCZOS) for way in ("render", "model", one, two)]))
page = Image.new("RGB", (4 * 388 - 4, len(rows) * 388 - 4), (255, 255, 255))
for r, (name, pics) in enumerate(rows):
    for k, pic in enumerate(pics):
        page.paste(pic, (k * 388, r * 388))
    ImageDraw.Draw(page).text((4, r * 388 + 4), name, fill=(255, 255, 0))
page.save(out, quality=93)
