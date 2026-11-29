"""One Pampas 1024 crop cut from the max-edge 2560 colour plate. Not a full plate.

Four variants that separate what scale, the LoRA trigger word and strength each do:
  a  the 14:18 prompt, strength 0.5          -> only the scale changed (0.45 m/px, as Norrmalm)
  b  same prompt with `mndfstyle`, 0.5       -> what the trigger word adds
  c  same prompt with `mndfstyle`, 0.6       -> a little more strength
  d  same prompt with `mndfstyle`, 0.75      -> the Norrmalm strength without the roof words
"""
from __future__ import annotations

import os
import sys

os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:False"
os.environ.pop("HF_HUB_OFFLINE", None)

import torch
import torch.nn.functional as F
from PIL import Image, ImageFilter
from diffusers import QwenImage21Pipeline

MODEL = os.environ.get("SIMCITY_MODEL", "addlabsviral/Qwen-Image-2.1-Turbo-4bit")
LOCAL_ONLY = os.environ.get("SIMCITY_DOWNLOAD") != "1"
LORA_REPO = "handful/mndf-pixel-qwen-image-2.1"
LORA_WEIGHT = "pytorch_lora_weights.safetensors"  # offline loading needs the file name
SCALE = 0.4
TRUE_CFG_SCALE = 2.5
NUM_INFERENCE_STEPS = 8
FULL_SIGMAS = [1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568]
SEED = 5074
SOURCE = os.environ.get("CROP_SOURCE", "/workspace/pampas-crop-2560-color.png")
OUT_DIR = os.environ.get("CROP_OUT", "/workspace/out2560")
BASE_PROMPT = (
    "Strictly follow the structure and content of the input image. "
    "Do not add, remove or change buildings, water, parks or roads. "
    "Only apply a subtle isometric style. "
    "Preserve all water, green areas and street layout exactly as in the source."
)
TRIGGER_PROMPT = "mndfstyle. " + BASE_PROMPT
FACADE_PROMPT = TRIGGER_PROMPT + " Buildings keep sharp edges and regular window grids."
# The one-line prompt from the reference write-up, and the same line with our LoRA word in it.
ORIGINAL_PROMPT = "Redraw this aerial view as detailed isometric pixel art."
ORIGINAL_TRIGGER_PROMPT = "Redraw this aerial view as mndfstyle detailed isometric pixel art."
# The prompt the LoRA's author publishes for it (marceloeduardo.com/pixel-lora-training/log/race.html):
# the generic form, the form this LoRA was trained with (Brasília), and the same with our city.
REPAINT_PROMPT = (
    "Repaint this 3D map render as mndfstyle isometric pixel-art map, "
    "keeping every road, building and tree in place"
)
REPAINT_BRASILIA_PROMPT = REPAINT_PROMPT.replace("pixel-art map,", "pixel-art map of Brasília,")
REPAINT_STOCKHOLM_PROMPT = REPAINT_PROMPT.replace("pixel-art map,", "pixel-art map of Stockholm,")
# The mask is read from an already stylised pass, where water and vegetation have clean colours.
MASK_FROM = os.environ.get("CROP_MASK_FROM", os.path.join(OUT_DIR, "g-mndf-s050-lora100.png"))
NEGATIVE = (
    "blurry, low quality, text, watermark, deformed buildings, invented buildings, "
    "missing water, missing park"
)
# (tag, prompt, strength, LoRA scale). First argument picks the set, default "strength".
RUN_SETS = {
    "strength": (
        ("a-base-s050", BASE_PROMPT, 0.5, SCALE),
        ("b-mndf-s050", TRIGGER_PROMPT, 0.5, SCALE),
        ("c-mndf-s060", TRIGGER_PROMPT, 0.6, SCALE),
        ("d-mndf-s075", TRIGGER_PROMPT, 0.75, SCALE),
    ),
    # variant b with a stronger LoRA: more style without more noise on the colour image
    "lora": (
        ("e-mndf-s050-lora060", TRIGGER_PROMPT, 0.5, 0.6),
        ("f-mndf-s050-lora080", TRIGGER_PROMPT, 0.5, 0.8),
        ("g-mndf-s050-lora100", TRIGGER_PROMPT, 0.5, 1.0),
    ),
    # strength per area: (low on water and vegetation, high on buildings and hard ground)
    "mask": (
        ("h-mask-050-075-lora040", TRIGGER_PROMPT, (0.5, 0.75), 0.4),
        ("i-mask-050-075-lora100", TRIGGER_PROMPT, (0.5, 0.75), 1.0),
        ("j-mask-050-065-lora100", TRIGGER_PROMPT, (0.5, 0.65), 1.0),
        ("k-mask-050-075-lora100-facade", FACADE_PROMPT, (0.5, 0.75), 1.0),
    ),
    # the window sentence at strengths that kept the buildings in place
    "facade": (
        ("l-facade-s050-lora100", FACADE_PROMPT, 0.5, 1.0),
        ("m-facade-mask-050-065-lora100", FACADE_PROMPT, (0.5, 0.65), 1.0),
    ),
    # the reference recipe: the clean render (no noise) and the one-line prompt.
    # A fifth value sets CFG for that run; 1.0 means no negative prompt pass.
    "original": (
        ("n-orig-s000-lora100", ORIGINAL_PROMPT, 0.0, 1.0),
        ("o-orig-s000-lora100-cfg1", ORIGINAL_PROMPT, 0.0, 1.0, 1.0),
        ("p-orig-mndf-s000-lora100", ORIGINAL_TRIGGER_PROMPT, 0.0, 1.0),
        ("q-orig-mndf-s000-lora100-cfg1", ORIGINAL_TRIGGER_PROMPT, 0.0, 1.0, 1.0),
    ),
    # for a new crop: the reference recipe next to variant l, the best of the noised runs
    "combo": (
        ("n-orig-s000-lora100", ORIGINAL_PROMPT, 0.0, 1.0),
        ("o-orig-s000-lora100-cfg1", ORIGINAL_PROMPT, 0.0, 1.0, 1.0),
        ("p-orig-mndf-s000-lora100", ORIGINAL_TRIGGER_PROMPT, 0.0, 1.0),
        ("q-orig-mndf-s000-lora100-cfg1", ORIGINAL_TRIGGER_PROMPT, 0.0, 1.0, 1.0),
        ("l-facade-s050-lora100", FACADE_PROMPT, 0.5, 1.0),
    ),
    # which prompt, all on the clean render with no guidance
    "prompt": (
        ("o-orig-s000-lora100-cfg1", ORIGINAL_PROMPT, 0.0, 1.0, 1.0),
        ("r-repaint-s000-lora100-cfg1", REPAINT_PROMPT, 0.0, 1.0, 1.0),
        ("s-repaint-brasilia-s000-lora100-cfg1", REPAINT_BRASILIA_PROMPT, 0.0, 1.0, 1.0),
        ("t-repaint-stockholm-s000-lora100-cfg1", REPAINT_STOCKHOLM_PROMPT, 0.0, 1.0, 1.0),
    ),
}
RUN_SET = sys.argv[1] if len(sys.argv) > 1 else "strength"
if RUN_SET not in RUN_SETS:
    raise SystemExit("run set is strength, lora, mask, facade, original, combo, or prompt")
RUNS = RUN_SETS[RUN_SET]
BANNED = ("roof", "tile", "orange", "clay", "brick")


def _pool(mask, size, grow):
    plane = mask.float()[None, None]
    pad = size // 2
    if grow:
        return F.max_pool2d(plane, size, stride=1, padding=pad)[0, 0] > 0.5
    return (-F.max_pool2d(-plane, size, stride=1, padding=pad))[0, 0] > 0.5


def keep_mask(styled, grid=256):
    """Water and vegetation in a stylised image, as an "L" image where 255 means keep."""
    small = styled.resize((grid, grid), Image.Resampling.BOX)
    pixels = torch.tensor(list(small.getdata()), dtype=torch.float32).reshape(grid, grid, 3)
    red, green, blue = pixels[..., 0], pixels[..., 1], pixels[..., 2]
    vegetation = (green > red + 12) & (green > blue + 2)
    water = (blue > green + 12) & (blue > red + 25) & ((red + green + blue) / 3 < 110)
    water = _pool(_pool(water, 5, True), 5, False)  # fill boats and jetties
    water = _pool(_pool(water, 21, False), 21, True) & water  # drop shadows and dark flat tops
    vegetation = _pool(_pool(vegetation, 3, True), 3, False)  # close gaps between crowns
    keep = (vegetation | water).to(torch.uint8) * 255
    mask = Image.frombytes("L", (grid, grid), keep.numpy().tobytes())
    return mask.resize(styled.size, Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(6))


def strength_map(mask, low, high):
    keep = torch.tensor(list(mask.getdata()), dtype=torch.float32).reshape(
        mask.height, mask.width, 1
    )
    return high + (low - high) * keep / 255.0


def noise_canvas(image, strength, seed):
    # strength is one number, or a per-pixel map shaped (height, width, 1)
    generator = torch.Generator(device="cpu").manual_seed(seed)
    pixels = torch.tensor(list(image.getdata()), dtype=torch.float32).reshape(
        image.height, image.width, 3
    )
    signal = pixels / 255.0 * 2.0 - 1.0
    epsilon = torch.randn(signal.shape, generator=generator)
    noised = (1.0 - strength) * signal + strength * epsilon
    raw = ((noised.clamp(-1, 1) + 1.0) * 127.5).round().clamp(0, 255).to(torch.uint8)
    return Image.frombytes("RGB", image.size, raw.numpy().tobytes())


def main():
    for run in RUNS:
        lowered = run[1].lower()
        for word in BANNED:
            if word in lowered:
                print(f"banned word in prompt: {word}", flush=True)
                return 2
    print(f"run set {RUN_SET} cfg {TRUE_CFG_SCALE} steps {NUM_INFERENCE_STEPS} seed {SEED}", flush=True)
    image = Image.open(SOURCE).convert("RGB")
    if image.size != (1024, 1024):
        print(f"bad size {image.size}", flush=True)
        return 2
    os.makedirs(OUT_DIR, exist_ok=True)
    pipe = QwenImage21Pipeline.from_pretrained(
        MODEL, torch_dtype=torch.bfloat16, local_files_only=LOCAL_ONLY
    )
    pipe.load_lora_weights(
        LORA_REPO, weight_name=LORA_WEIGHT, adapter_name="mndf", local_files_only=LOCAL_ONLY
    )
    pipe.set_adapters(["mndf"], adapter_weights=[SCALE])
    pipe.set_progress_bar_config(disable=False)
    pipe.enable_model_cpu_offload()
    if hasattr(pipe.vae, "enable_slicing"):
        pipe.vae.enable_slicing()
    if hasattr(pipe.vae, "enable_tiling"):
        pipe.vae.enable_tiling()
    mask = None
    for run in RUNS:
        tag, prompt, strength, scale = run[:4]
        cfg = run[4] if len(run) > 4 else TRUE_CFG_SCALE
        print(f"run {tag} strength {strength} lora {scale} cfg {cfg}", flush=True)
        pipe.set_adapters(["mndf"], adapter_weights=[scale])
        print(f"prompt {prompt}", flush=True)
        if isinstance(strength, tuple):
            if mask is None:
                mask = keep_mask(Image.open(MASK_FROM).convert("RGB"))
                mask.save(os.path.join(OUT_DIR, "mask-keep.png"))
                print(f"mask from {MASK_FROM}", flush=True)
            level = strength_map(mask, *strength)
        else:
            level = strength
        noised = noise_canvas(image, level, SEED)
        torch.cuda.empty_cache()
        result = pipe(
            prompt=prompt,
            negative_prompt=NEGATIVE,
            image=noised,
            width=1024,
            height=1024,
            output_resolution=1024,
            sigmas=FULL_SIGMAS[:NUM_INFERENCE_STEPS],
            true_cfg_scale=cfg,
            use_kv_cache=False,
            generator=torch.Generator(device="cpu").manual_seed(SEED),
        )
        out = result.images[0].convert("RGB")
        if out.size != (1024, 1024):
            out = out.resize((1024, 1024), Image.Resampling.LANCZOS)
        path = os.path.join(OUT_DIR, f"{tag}.png")
        out.save(path)
        print(f"wrote {path} {os.path.getsize(path)}", flush=True)
        del result, out, noised
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except torch.OutOfMemoryError as error:
        print(f"GPU out of memory: {error}", flush=True)
        sys.exit(1)
