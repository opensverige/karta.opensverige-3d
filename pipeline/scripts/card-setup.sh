#!/bin/bash
# Prepare a rented card: Python environment and the model. Run once per instance.
# Log: /var/log/setup.log, last line "SETUP <time> READY" or "SETUP <time> FAILED".
set -u
export DEBIAN_FRONTEND=noninteractive
export HF_HOME=/workspace/hf
export PYTHONUNBUFFERED=1
log() { echo "SETUP $(date -u +%H:%M:%S) $*"; }
log "gpu $(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader)"
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-dev ca-certificates curl >/tmp/apt-setup.log 2>&1
py=python3
if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)'; then
  apt-get install -y -qq software-properties-common >/dev/null 2>&1
  timeout 60 add-apt-repository -y ppa:deadsnakes/ppa >/dev/null 2>&1 || true
  apt-get update -qq || true
  apt-get install -y -qq python3.12 python3.12-venv python3.12-dev >/dev/null 2>&1 || true
  if command -v python3.12 >/dev/null 2>&1; then py=python3.12; fi
  if [ "$py" = "python3" ]; then
    # Launchpad did not answer on 11 Nov, so no python3.12 from apt: take it from uv, or from
    # the conda that the pytorch image carries
    log "no python3.12 from apt, trying uv and conda"
    curl -LsSf --max-time 120 https://astral.sh/uv/install.sh 2>/dev/null | sh >/tmp/uv-setup.log 2>&1
    if [ -x "$HOME/.local/bin/uv" ] && "$HOME/.local/bin/uv" python install 3.12 >>/tmp/uv-setup.log 2>&1; then
      found=$("$HOME/.local/bin/uv" python find 3.12 2>/dev/null)
      if [ -n "$found" ] && [ -x "$found" ]; then py=$found; fi
    fi
    if [ "$py" = "python3" ] && command -v conda >/dev/null 2>&1; then
      if timeout 900 conda create -y -q -p /opt/py312 python=3.12 >/tmp/conda-setup.log 2>&1; then py=/opt/py312/bin/python; fi
    fi
  fi
fi
log "base $($py -V)"
$py -m venv /opt/venv
/opt/venv/bin/python -m pip install -q -U pip
/opt/venv/bin/python -m pip install -q -r /workspace/requirements.txt "diffusers==0.42.1" transformers accelerate pillow numpy safetensors peft sentencepiece protobuf "bitsandbytes==0.50.2"
log "PIP_EXIT:$?"
/opt/venv/bin/python -c "import torch,diffusers; print('torch', torch.__version__, 'cuda', torch.cuda.is_available(), 'diffusers', diffusers.__version__); raise SystemExit(0 if torch.cuda.is_available() else 1)" || { log "FAILED: torch does not see the GPU"; exit 1; }
ok=1
for attempt in 1 2 3 4; do
  /opt/venv/bin/python - <<'PY'
from huggingface_hub import hf_hub_download, snapshot_download
snapshot_download("addlabsviral/Qwen-Image-2.1-Turbo-4bit")
hf_hub_download("handful/mndf-pixel-qwen-image-2.1", "pytorch_lora_weights.safetensors")
print("model ready")
PY
  ok=$?
  log "MODEL_EXIT:$ok attempt $attempt"
  [ "$ok" = "0" ] && break
  sleep 5
done
if [ "$ok" = "0" ]; then log "READY"; else log "FAILED"; fi
