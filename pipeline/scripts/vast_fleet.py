"""List or rent one Vast.ai GPU. The rent command caps spend and never prints the API key."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

KEY_FILE = r"C:\Users\<user>\AppData\Local\Temp\vast-sodermalm-api.key"
STATE_FILE = r"C:\Users\<user>\AppData\Local\Temp\vast-pampas-state.json"
SSH_KEY = r"C:\Users\<user>\AppData\Local\Temp\vast-pampas-ssh"
API = "https://console.vast.ai/api/v0"
OFFERS_URL = API + "/bundles/"
GPU_NAMES = ("RTX 4090", "RTX 5090")
CAP_USD = 85.0
DISK_GB = 100
PLATE = "pampas"


def load_key():
    env = os.environ.get("VAST_API_KEY", "").strip()
    if env:
        return env
    if os.path.isfile(KEY_FILE):
        with open(KEY_FILE, encoding="utf-8") as handle:
            file_key = handle.read().strip()
        if file_key:
            return file_key
    return ""


def refuse_without_key():
    print(
        "No Vast API key. Set VAST_API_KEY or leave the temp key file in place.",
        file=sys.stderr,
    )
    return 2


def request_json(method, url, key, payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read().decode("utf-8")
            return response.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        print(f"Vast request failed: HTTP {error.code}", file=sys.stderr)
        if detail and "key" not in detail.lower() and "bearer" not in detail.lower():
            print(detail[:400], file=sys.stderr)
        return error.code, None
    except urllib.error.URLError as error:
        print(f"Vast request failed: {error.reason}", file=sys.stderr)
        return 0, None


def fetch_offers(key, gpu_name):
    query = {
        "limit": 40,
        "type": "ondemand",
        "rentable": {"eq": True},
        "rented": {"eq": False},
        "num_gpus": {"eq": 1},
        "gpu_name": {"eq": gpu_name},
        "order": [["dph_total", "asc"]],
        "allocated_storage": DISK_GB,
    }
    status, body = request_json("POST", OFFERS_URL, key, query)
    if body is None:
        return None
    if status != 200:
        return None
    return body.get("offers") or []


def ram_gb(offer):
    raw = offer.get("gpu_ram")
    if raw is None:
        return None
    return float(raw) / 1000.0


def print_offers(offers):
    if not offers:
        print("No offers.")
        return
    for offer in offers:
        price = offer.get("dph_total")
        disk = offer.get("disk_space")
        place = offer.get("geolocation") or "unknown"
        name = offer.get("gpu_name") or "GPU"
        memory = ram_gb(offer)
        price_text = f"{price:.4f}" if isinstance(price, (int, float)) else "?"
        ram_text = f"{memory:.1f}" if memory is not None else "?"
        disk_text = f"{disk:.0f}" if isinstance(disk, (int, float)) else "?"
        print(f"{name}  ${price_text}/hr  {ram_text} GB  disk {disk_text} GB  {place}")


def list_offers(key):
    found = []
    for name in GPU_NAMES:
        rows = fetch_offers(key, name)
        if rows is None:
            return 1
        for row in rows:
            if row.get("num_gpus") not in (None, 1):
                continue
            if row.get("gpu_name") != name:
                continue
            found.append(row)
    found.sort(key=lambda row: row.get("dph_total") if isinstance(row.get("dph_total"), (int, float)) else 1e9)
    print_offers(found)
    return 0


def eligible_4090s(offers):
    rows = []
    for row in offers:
        if row.get("gpu_name") != "RTX 4090":
            continue
        if row.get("num_gpus") not in (None, 1):
            continue
        if row.get("type") in ("bid", "interruptible"):
            continue
        if row.get("rentable") is False or row.get("rented") is True:
            continue
        memory = ram_gb(row)
        if memory is None or memory < 22 or memory > 28:
            continue
        disk = row.get("disk_space") or 0
        if disk < DISK_GB:
            continue
        price = row.get("dph_total")
        if not isinstance(price, (int, float)) or price <= 0:
            continue
        if not row.get("id"):
            continue
        rows.append(row)
    rows.sort(key=lambda row: row["dph_total"])
    while len(rows) >= 2 and rows[0]["dph_total"] < 0.75 * rows[1]["dph_total"]:
        rows.pop(0)
    return rows


def create_instance(key, offer):
    payload = {
        "client_id": "me",
        "image": "pytorch/pytorch:latest",
        "disk": DISK_GB,
        "label": "pampas-24gb",
        "runtype": "ssh_direc ssh_proxy",
        "python_utf8": True,
        "lang_utf8": True,
        "cancel_unavail": True,
        "onstart": "mkdir -p /workspace && touch /workspace/vast-ready\n",
    }
    status, body = request_json("PUT", f"{API}/asks/{offer['id']}/", key, payload)
    if not body or not body.get("success"):
        return None
    contract = body.get("new_contract")
    if not contract:
        return None
    return int(contract)


def read_state():
    if not os.path.isfile(STATE_FILE):
        return None
    with open(STATE_FILE, encoding="utf-8") as handle:
        return json.load(handle)


def write_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as handle:
        json.dump(state, handle)


def schedule_cap(hours):
    python = r"C:\Users\<user>\AppData\Local\Programs\Python\Python311\python.exe"
    script = os.path.abspath(__file__)
    command = (
        "$when = (Get-Date).AddHours(" + str(round(hours, 2)) + "); "
        "$action = New-ScheduledTaskAction -Execute '" + python + "' -Argument '" + script + " destroy'; "
        "$trigger = New-ScheduledTaskTrigger -Once -At $when; "
        "Register-ScheduledTask -TaskName 'VastPampasSpendCap' -Action $action -Trigger $trigger -Force | Out-Null; "
        "Write-Output $when.ToString('yyyy-MM-dd HH:mm')"
    )
    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command", command],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        print("Could not register the spend-cap task.", file=sys.stderr)
        return False
    print(f"cap ${CAP_USD:.0f} destroys the rental at {result.stdout.strip()}")
    return True


def instance_status(key, instance_id):
    status, body = request_json("GET", f"{API}/instances/{instance_id}/", key)
    if not isinstance(body, dict):
        return None
    instances = body.get("instances")
    if isinstance(instances, list) and instances:
        return instances[0]
    if body.get("id") or body.get("actual_status") or body.get("ssh_host"):
        return body
    return None


def ensure_ssh_key():
    if os.path.isfile(SSH_KEY) and os.path.isfile(SSH_KEY + ".pub"):
        with open(SSH_KEY + ".pub", encoding="utf-8") as handle:
            return handle.read().strip()
    subprocess.run(
        ["ssh-keygen", "-t", "ed25519", "-f", SSH_KEY, "-N", ""],
        check=True,
        capture_output=True,
        text=True,
    )
    with open(SSH_KEY + ".pub", encoding="utf-8") as handle:
        return handle.read().strip()


def attach_ssh(key, instance_id, public_key):
    status, body = request_json(
        "POST",
        f"{API}/instances/{instance_id}/ssh/",
        key,
        {"ssh_key": public_key},
    )
    return status == 200 and isinstance(body, dict) and body.get("success", True)


def wait_for_ssh(key, instance_id):
    deadline = time.time() + 8 * 60
    while time.time() < deadline:
        row = instance_status(key, instance_id)
        if row:
            host = row.get("ssh_host")
            port = row.get("ssh_port")
            status = row.get("actual_status") or row.get("cur_state") or row.get("status_msg")
            if host and port and status in ("running", "active", None, ""):
                if status in ("running", "active") or row.get("ssh_port"):
                    return str(host), int(port)
        time.sleep(15)
    return None


def ssh_base(host, port):
    return [
        "ssh",
        "-i",
        SSH_KEY,
        "-p",
        str(port),
        "-o",
        "StrictHostKeyChecking=no",
        "-o",
        "UserKnownHostsFile=NUL",
        "-o",
        "ConnectTimeout=20",
        f"root@{host}",
    ]


def rent(key):
    offers = fetch_offers(key, "RTX 4090")
    if offers is None:
        return 1
    choices = eligible_4090s(offers)
    if not choices:
        print("No on-demand 24 GB RTX 4090 passed the price filter.", file=sys.stderr)
        return 1
    public_key = ensure_ssh_key()
    created = None
    chosen = None
    for offer in choices[:4]:
        contract = create_instance(key, offer)
        if contract:
            created = contract
            chosen = offer
            break
        print("Offer was not accepted. Trying the next 4090.", file=sys.stderr)
    if not created or not chosen:
        print("Could not rent an RTX 4090.", file=sys.stderr)
        return 1
    price = float(chosen["dph_total"])
    place = chosen.get("geolocation") or "unknown"
    hours = CAP_USD / price
    state = {
        "instance_id": created,
        "price_per_hour": price,
        "location": place,
        "plate": PLATE,
        "cap_usd": CAP_USD,
        "ram_gb": ram_gb(chosen),
    }
    write_state(state)
    schedule_cap(hours)
    attached = attach_ssh(key, created, public_key)
    if not attached:
        print("The rental exists, but the SSH key was not attached yet.", file=sys.stderr)
    endpoint = wait_for_ssh(key, created)
    print(f"${price:.4f}/hr  {ram_gb(chosen):.1f} GB  {place}")
    print(f"plate {PLATE}")
    if not endpoint:
        print("The instance did not open SSH in time. The plate was not started.", file=sys.stderr)
        return 1
    host, port = endpoint
    if not launch_plate(host, port):
        return 1
    return 0


def launch_plate(host, port):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    archive = r"C:\Users\<user>\AppData\Local\Temp\vast-pampas-src.tgz"
    tar = subprocess.run(
        [
            "tar",
            "-czf",
            archive,
            "-C",
            root,
            "package.json",
            "package-lock.json",
            "renderer/camera-config.ts",
            "renderer/render-tile.ts",
            "renderer/osm-buildings.ts",
            "renderer/test_area",
            "diffusion/run_md_full.py",
        ],
        capture_output=True,
        text=True,
    )
    if tar.returncode != 0:
        print("Could not pack the plate source.", file=sys.stderr)
        return False
    remote_sh = r"""#!/bin/bash
set -eu
mkdir -p /workspace/aikarta
tar -xzf /workspace/vast-pampas-src.tgz -C /workspace/aikarta
exec > /workspace/pampas.log 2>&1
echo plate pampas profile 24gb
cd /workspace/aikarta
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y curl ca-certificates xz-utils libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libasound2 libpango-1.0-0 libcairo2 libgtk-3-0 fonts-liberation
if ! command -v node >/dev/null 2>&1; then
  curl -fsSL https://nodejs.org/dist/v22.21.0/node-v22.21.0-linux-x64.tar.xz | tar -xJ -C /usr/local --strip-components=1
fi
npm install --omit=dev
npx --yes puppeteer browsers install chrome
node --experimental-strip-types --experimental-detect-module renderer/render-tile.ts --district pampas
pip install --no-cache-dir diffusers==0.42.1 transformers==5.22.2 accelerate==1.15.0 peft==0.21.2 safetensors pillow sentencepiece huggingface_hub
export QWEN_MODEL=addlabsviral/Qwen-Image-2.1-Turbo-4bit
python -u diffusion/run_md_full.py --profile 24gb pampas
"""
    script_path = r"C:\Users\<user>\AppData\Local\Temp\vast-pampas-start.sh"
    with open(script_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(remote_sh)
    scp = [
        "scp",
        "-i",
        SSH_KEY,
        "-P",
        str(port),
        "-o",
        "StrictHostKeyChecking=no",
        "-o",
        "UserKnownHostsFile=NUL",
        archive,
        script_path,
        f"root@{host}:/workspace/",
    ]
    prepared = subprocess.run(
        ssh_base(host, port) + ["mkdir -p /workspace"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if prepared.returncode != 0:
        print("Could not reach the instance over SSH.", file=sys.stderr)
        return False
    copied = subprocess.run(scp, capture_output=True, text=True, timeout=180)
    if copied.returncode != 0:
        print("Could not copy the plate job to the instance.", file=sys.stderr)
        return False
    start = ssh_base(host, port) + [
        "mv /workspace/vast-pampas-start.sh /workspace/start.sh && chmod +x /workspace/start.sh && nohup /workspace/start.sh >/workspace/pampas-nohup.log 2>&1 & echo started",
    ]
    launched = subprocess.run(start, capture_output=True, text=True, timeout=60)
    if launched.returncode != 0 or "started" not in (launched.stdout or ""):
        print("The plate command did not start.", file=sys.stderr)
        return False
    print(f"plate {PLATE} started")
    return True


def destroy(key):
    state = read_state()
    if not state or not state.get("instance_id"):
        print("No rental is recorded.", file=sys.stderr)
        return 1
    status, body = request_json("DELETE", f"{API}/instances/{state['instance_id']}/", key, {})
    if status == 200 and isinstance(body, dict) and body.get("success"):
        print("Rental destroyed.")
        return 0
    print("Could not destroy the rental.", file=sys.stderr)
    return 1


def dry_run():
    print("dry-run: no Vast instance will be created")
    print("list would show on-demand single RTX 4090 and RTX 5090 offers")
    print("price per hour, GPU RAM, and disk only")
    return 0


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command not in ("list", "dry-run", "rent", "destroy"):
        print("Commands: list, dry-run, rent, destroy.", file=sys.stderr)
        return 2
    if not load_key():
        return refuse_without_key()
    key = load_key()
    if command == "dry-run":
        return dry_run()
    if command == "list":
        return list_offers(key)
    if command == "destroy":
        return destroy(key)
    return rent(key)


if __name__ == "__main__":
    sys.exit(main())
