"""E4, step 2: draw each test window from its pre-painted inputs. Recipe of diffusion/run_fix.py."""
import json, os, sys, time
sys.path.insert(0, r"C:\Users\<user>\Documents\SimCIty-AIkarta\diffusion")
import run_block as recipe
import torch
from PIL import Image
from diffusers import QwenImage21Pipeline

def main():
    windows = json.load(open(sys.argv[1]))
    root = sys.argv[2]
    pipe = QwenImage21Pipeline.from_pretrained(recipe.MODEL, torch_dtype=torch.bfloat16, local_files_only=True)
    pipe.load_lora_weights(recipe.LORA_REPO, weight_name=recipe.LORA_WEIGHT, adapter_name="mndf", local_files_only=True)
    pipe.set_adapters(["mndf"], adapter_weights=[recipe.SCALE])
    pipe.set_progress_bar_config(disable=True)
    pipe.enable_model_cpu_offload()
    pipe.vae.enable_slicing()
    started = time.time()
    for w in windows:
        folder = os.path.join(root, f"{w['x']}_{w['y']}")
        for name in ("fill", "navy"):
            out = os.path.join(folder, f"raw_{name}.png")
            if os.path.exists(out):
                continue
            tile = Image.open(os.path.join(folder, f"in_{name}.png")).convert("RGB")
            torch.cuda.empty_cache()
            image = pipe(prompt=recipe.PROMPT, negative_prompt=recipe.NEGATIVE, image=tile, width=1024, height=1024, output_resolution=1024,
                         sigmas=recipe.FULL_SIGMAS[: recipe.NUM_INFERENCE_STEPS], true_cfg_scale=recipe.TRUE_CFG_SCALE, use_kv_cache=True,
                         generator=torch.Generator(device="cpu").manual_seed(recipe.SEED)).images[0].convert("RGB")
            image.save(out)
            print(f"{w['x']}_{w['y']} {name} {time.time() - started:.0f}s", flush=True)
    print("done", flush=True)

if __name__ == "__main__":
    main()
