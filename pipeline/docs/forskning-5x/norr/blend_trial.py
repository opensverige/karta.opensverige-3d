"""Run diffusion/blend_map.py with its outputs in a folder of its own. Reads the real map, writes nothing into it.

usage: blend_trial.py <real map name | blocks.json> <trial map dir> <shots json> <out .dzi> [flags of blend_map.py]
"""
import json, os, sys
ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "diffusion"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import blend_map

if __name__ == "__main__":
    source, out_map, rest = sys.argv[1], os.path.abspath(sys.argv[2]), sys.argv[3:]
    os.makedirs(out_map, exist_ok=True)
    real = blend_map.region_blocks
    if source.endswith(".json"):
        blocks = json.load(open(source, encoding="utf-8"))
        blend_map.region_blocks = lambda map_dir, layout=None: [dict(block) for block in blocks]
    else:
        blend_map.region_blocks = lambda map_dir, layout=None: real(os.path.join(ROOT, "diffusion", "blocks", source), layout)
    sys.argv = ["blend_map.py", out_map] + rest
    blend_map.main()
