"""Compare the windows of the option test: the draw scripts as they were and as they are, option off and on."""
import os
import numpy as np
from PIL import Image

T = os.path.dirname(os.path.abspath(__file__))
G = os.path.join(os.path.dirname(os.path.dirname(T)), "markbrus", "data", "hamn", "ground")
X0, Y0 = 84224, 36352
WINS = [(0, 0), (768, 1536)]


def load(folder, x, y, fix=False):
    name = f"w_{X0 + x}_{Y0 + y}.png" if fix else f"w_{x}_{y}.png"
    path = os.path.join(T, folder, "windows", name)
    return np.asarray(Image.open(path).convert("RGB")).astype(np.int16) if os.path.exists(path) else None


def say(text, a, b):
    if a is None or b is None:
        print(f"{text}: not drawn yet")
    else:
        d = np.abs(a - b)
        print(f"{text}: {'the same array' if not d.any() else f'DIFFERENT, mean {d.mean():.3f} of 255, largest {d.max()}'}")


for x, y in WINS:
    earlier = np.asarray(Image.open(os.path.join(G, f"w_{X0 + x}_{Y0 + y}.png")).convert("RGB")).astype(np.int16)
    place = f"window {X0 + x},{Y0 + y} (shift {(X0 + x) // 16 % 64},{(Y0 + y) // 16 % 64})"
    say(f"{place} run_block.py: as it was / as it is, option off", load("block-before", x, y), load("block-off", x, y))
    say(f"{place} run_block.py --ground-noise / ground_draw.py of the earlier test", load("block-on", x, y), earlier)
    say(f"{place} run_block.py SIMCITY_GROUND_NOISE=1 / --ground-noise", load("block-env", x, y), load("block-on", x, y))
    say(f"{place} run_block.py option on / option off", load("block-on", x, y), load("block-off", x, y))
    say(f"{place} run_fix.py: as it was / as it is, option off", load("fix-before", x, y, True), load("fix-off", x, y, True))
    say(f"{place} run_fix.py as it was / run_block.py as it was", load("fix-before", x, y, True), load("block-before", x, y))
    say(f"{place} run_fix.py --ground-noise / run_block.py --ground-noise", load("fix-on", x, y, True), load("block-on", x, y))
for name in ("block-before", "block-off", "block-on", "block-env", "fix-before", "fix-off", "fix-on"):
    log = os.path.join(T, name + ".log")
    if os.path.exists(log):
        lines = [l.strip() for l in open(log, encoding="utf-8", errors="replace") if l.startswith(("window ", "start noise", "lora ", "done", "fix "))]
        print(name, "|", " | ".join(l[:150] for l in lines))
