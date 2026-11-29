from pathlib import Path
from PIL import Image
src = Path(r"renderer/output/gamla-stan-color.png")
out = Path(r"diffusion/lora-data/inputs")
out.mkdir(parents=True, exist_ok=True)
im = Image.open(src).convert("RGB")
w, h = im.size
step = 1024
n = 0
lines = []
for y in range(0, h - step + 1, step):
    for x in range(0, w - step + 1, step):
        crop = im.crop((x, y, x + step, y + step))
        hist = crop.convert("L").histogram()
        total = sum(hist) or 1
        mean = sum(i * c for i, c in enumerate(hist)) / total
        var = sum(((i - mean) ** 2) * c for i, c in enumerate(hist)) / total
        if var < 80:
            continue
        name = f"crop_{n:03d}.png"
        crop.save(out / name)
        lines.append(name + "\tisometric orthographic aerial crop of Stockholm, Gamla Stan, source render")
        n += 1
Path(r"diffusion/lora-data/captions.txt").write_text("\n".join(lines), encoding="utf-8")
print(f"SIZE={w}x{h} CROPS={n}")
