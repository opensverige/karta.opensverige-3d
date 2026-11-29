"""model_tone.py <blend dir> <name> ... -- the model's own colours on sure water and in the zone the rule takes out of today's fill"""
import os, sys
import numpy as np
from PIL import Image
folder = sys.argv[1]
fill = np.array([0.0, 78.0, 111.0])
qs = (2, 10, 50, 90, 98)
for name in sys.argv[2:]:
    pic = lambda way: np.asarray(Image.open(os.path.join(folder, f"{name}-{way}.png")).convert("RGB"), dtype=np.float32)
    model, old, today, rule = pic("model"), pic("old"), pic("today"), pic("rule")
    sure = np.abs(old - fill).max(axis=2) < 6
    zone = (np.abs(today - fill).max(axis=2) < 6) & (np.abs(rule - today).max(axis=2) > 12)
    print(f"{name}: sure water {int(sure.sum())} px, zone {int(zone.sum())} px")
    for tag, mask in (("sure", sure), ("zone", zone)):
        if mask.sum() < 50:
            continue
        m = model[mask]
        r, g, b = m[:, 0], m[:, 1], m[:, 2]
        line = lambda v: " ".join(f"{x:5.0f}" for x in np.percentile(v, qs))
        print(f"   {tag} r {line(r)} | g {line(g)} | b {line(b)} | b-r {line(b - r)} | g-r {line(g - r)}")
        v0 = np.clip((b - r - 50) / 30, 0, 1) * np.clip((g - r - 25) / 20, 0, 1)
        v1 = np.clip((b - r - 70) / 20, 0, 1) * np.clip((14 - r) / 8, 0, 1)
        v2 = np.clip((b - r - 70) / 20, 0, 1) * np.clip((g - r - 40) / 15, 0, 1) * np.clip((b - 80) / 15, 0, 1)
        v3 = np.clip((b - r - 70) / 20, 0, 1) * np.clip((14 - r) / 8, 0, 1) * np.clip((b - 80) / 15, 0, 1)
        print(f"   {tag} counted as the model's water: v0 {v0.mean():.2f}  v1 {v1.mean():.2f}  v2 {v2.mean():.2f}  v3 {v3.mean():.2f}")
