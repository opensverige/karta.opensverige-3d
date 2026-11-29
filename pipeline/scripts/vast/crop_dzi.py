"""Cut a rectangle (full-size canvas pixels) out of the top level of a Deep Zoom pyramid.
usage: crop_dzi.py <files dir> <x0> <y0> <width> <height> <out>
"""
import os, sys
from PIL import Image
folder = sys.argv[1]
x0, y0, w, h = (int(v) for v in sys.argv[2:6])
level = max(int(name) for name in os.listdir(folder) if name.isdigit())
T = 256
canvas = Image.new("RGB", (w, h))
for ty in range(y0 // T, (y0 + h - 1) // T + 1):
    for tx in range(x0 // T, (x0 + w - 1) // T + 1):
        path = f"{folder}/{level}/{tx}_{ty}.jpg"
        if os.path.exists(path):
            canvas.paste(Image.open(path), (tx * T - x0, ty * T - y0))
canvas.save(sys.argv[6], quality=92)
