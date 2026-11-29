"""A sheet of the shots the last check held back (goteborg-rerender.json), for a look by eye.
usage: python docs/goteborg/flagged_sheet.py <out jpg>"""
import json
import os
import sys

from PIL import Image, ImageDraw

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
G = os.path.join(ROOT, "renderer", "output", "grid-goteborg-north")
shots = [tuple(s) for s in json.load(open(os.path.join(ROOT, "renderer", "boundary", "goteborg", "goteborg-rerender.json")))["shots"]]
T = 380
per = 5
lines = max(1, (len(shots[:20]) + per - 1) // per)
sheet = Image.new("RGB", (per * (T + 4), lines * (T + 4)), "white")
d = ImageDraw.Draw(sheet)
for n, (c, r) in enumerate(shots[:20]):
    im = Image.open(os.path.join(G, f"shot_{c}_{r}-color.png")).convert("RGB").resize((T, T), Image.Resampling.LANCZOS)
    x, y = (n % per) * (T + 4), (n // per) * (T + 4)
    sheet.paste(im, (x, y))
    d.text((x + 6, y + 4), f"{c},{r}", fill=(255, 255, 0))
sheet.save(sys.argv[1], quality=85)
print(len(shots), "held back; sheet shows", min(len(shots), 20))
