import os, sys, warnings
warnings.filterwarnings("ignore")
import numpy as np, torch, torch.nn.functional as F
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
base = sys.argv[1]
x0, y0 = 71936, 36352
render = np.asarray(Image.open(os.path.join(base, "gamla-stan-render.png")).convert("RGB"), dtype=np.float32)
def page(folder):
    p = Image.new("RGB", (2560, 2560))
    for ty in range(y0 // 256, y0 // 256 + 10):
        for tx in range(x0 // 256, x0 // 256 + 10):
            p.paste(Image.open(os.path.join(base, folder, "18", f"{tx}_{ty}.jpg")), (tx * 256 - x0, ty * 256 - y0))
    return np.asarray(p, dtype=np.float32)
old, new = page("old_files"), page("new_files")
grey = render.mean(axis=2)
def local_std(g, k):
    t = torch.from_numpy(g)[None, None]
    m = F.avg_pool2d(t, k, 1, k // 2, count_include_pad=False)
    m2 = F.avg_pool2d(t * t, k, 1, k // 2, count_include_pad=False)
    return torch.sqrt(torch.clamp(m2 - m * m, min=0))[0, 0].numpy()
r, g, b = render[..., 0], render[..., 1], render[..., 2]
dark_blue = (b > r + 6) & (b > g - 4) & (grey < 95)
# where the new handling filled and the old did not: the pictures differ and the new one is the fill colour
fill = np.array([0.0, 78.0, 111.0], dtype=np.float32)
is_fill_new = np.abs(new - fill).max(axis=2) < 14
is_fill_old = np.abs(old - fill).max(axis=2) < 14
newly = is_fill_new & ~is_fill_old
# what the old blend had there: land-like when it is not blue-dominant
ob = old
old_land = ~((ob[..., 2] > ob[..., 0] + 20) & (ob[..., 2] > ob[..., 1]))
print("nine windows: newly filled", round(float(newly.mean()) * 100, 2), "% of the area; of that, the old blend had land-like colour on", round(float((newly & old_land).sum() / max(newly.sum(), 1)) * 100, 1), "%")
for k in (5, 9, 15):
    s = local_std(grey, k)
    deep = is_fill_old  # filled by both: open water
    print(f"local std {k}x{k}: open water median {np.median(s[deep]):.2f} 90th {np.percentile(s[deep], 90):.2f} 99th {np.percentile(s[deep], 99):.2f} | newly filled, old blend blue: median {np.median(s[newly & ~old_land]):.2f} 90th {np.percentile(s[newly & ~old_land], 90):.2f} | newly filled, old blend land-like: median {np.median(s[newly & old_land]):.2f} 10th {np.percentile(s[newly & old_land], 10):.2f} 25th {np.percentile(s[newly & old_land], 25):.2f}")
np.save(os.path.join(base, "newly.npy"), newly); np.save(os.path.join(base, "old_land.npy"), old_land)
# picture: newly filled & old land-like in red over the render, half size
mark = render.copy()
mark[newly & old_land] = (255, 40, 40)
mark[newly & ~old_land] = mark[newly & ~old_land] * 0.5 + np.array([40, 255, 255]) * 0.5
Image.fromarray(mark.astype(np.uint8)).resize((1280, 1280), Image.Resampling.BOX).save(os.path.join(base, "newly-filled.jpg"), quality=88)
