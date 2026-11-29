"""Put the tiles of a trial blend together for a look.
usage: python docs/goteborg/trial_view.py <out jpg> <x0> <y0> <x1> <y1> [scale]   (canvas px; scale 1 = full size)
Reads tiles/goteborg-prov_files/18. With scale under 1 the picture is reduced."""
import os
import sys
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
T = r"C:\Users\<user>\Documents\SimCIty-AIkarta\tiles\goteborg-prov_files\18"
out, x0, y0, x1, y1 = sys.argv[1], *map(int, sys.argv[2:6])
scale = float(sys.argv[6]) if len(sys.argv) > 6 else 1.0
pic = Image.new("RGB", (x1 - x0, y1 - y0), (27, 33, 24))
for ty in range(y0 // 256, (y1 - 1) // 256 + 1):
    for tx in range(x0 // 256, (x1 - 1) // 256 + 1):
        p = os.path.join(T, f"{tx}_{ty}.jpg")
        if os.path.exists(p):
            pic.paste(Image.open(p).convert("RGB"), (tx * 256 - x0, ty * 256 - y0))
if scale != 1.0:
    pic = pic.resize((int(pic.width * scale), int(pic.height * scale)), Image.Resampling.LANCZOS)
pic.save(out, quality=90)
print(out, pic.size)
