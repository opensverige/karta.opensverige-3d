"""Feed the regions of a planned map to rented cards and to the local card until all are drawn.

usage: python scripts/dispatch.py <map dir> <cards file> [--no-local] [--leave-early]

  <map dir>      diffusion/blocks/<name>, with region-*/ from scripts/plan_regions.py
  <cards file>   one card per line: name host port known_hosts_file. The file is read again
                 every minute, so cards can be added while the run is going. A line starting
                 with # is ignored.

Each card takes one region at a time: the colour canvas and the list of missing windows go up,
the card draws them, the windows come back and are decoded here before the region counts as done.
A card that fails three times in a row is dropped; its region goes back to the queue.
Rented cards take the largest regions first, the local card the smallest. When the queue is
empty, idle rented cards take windows from the far end of the region the local card is on.

--leave-early: a rented card ends as soon as the queue is empty (and all regions are planned),
without waiting for the cards that are still drawing. Its state becomes "finished", and it can
be given to the dispatcher of another map. Without it an idle card stays, to take a region that
another card gives back.

Progress: <map dir>/dispatch.log and <map dir>/dispatch-status.json.
Stop: create <map dir>/STOP. Cards finish the region they are on.
The Vast API key is never read here. Renting and destroying instances is done by hand.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PYTHON = sys.executable
LOCAL_MODEL = os.environ.get(
    "SIMCITY_MODEL",
    r"C:\Users\<user>\.cache\huggingface\hub\models--addlabsviral--Qwen-Image-2.1-Turbo-4bit\snapshots\a5ba55677958edac3444ee8633dbfe9b9ffc4b50",
)
KEY = os.path.join(os.path.expanduser("~"), ".ssh", "id_ed25519").replace("\\", "/")


def rel(path):
    """A path as scp and tar get it: relative to the project root, forward slashes."""
    return os.path.relpath(path, ROOT).replace("\\", "/")
SETUP_LIMIT = 40 * 60
STALL_LIMIT = 12 * 60
STEAL = 16

lock = threading.Lock()
queue: list[str] = []
busy: dict[str, str] = {}
status: dict[str, dict] = {}
map_dir = ""


def log(text):
    line = f"{time.strftime('%H:%M:%S')} {text}"
    with lock:
        with open(os.path.join(map_dir, "dispatch.log"), "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    print(line, flush=True)


def region_dir(region):
    return os.path.join(map_dir, region)


def window_path(region, entry):
    return os.path.join(region_dir(region), "windows", f"w_{entry['x']}_{entry['y']}.png")


def missing(region):
    block = json.load(open(os.path.join(region_dir(region), "block.json"), encoding="utf-8"))
    return [entry for entry in block["windows"] if not os.path.exists(window_path(region, entry))], block


def write_status():
    with lock:
        left = {region: len(missing(region)[0]) for region in list(queue) + list(busy.values())}
        snapshot = {
            "time": time.strftime("%H:%M:%S"),
            "queue": len(queue),
            "windowsLeft": sum(left.values()),
            "cards": status,
            "busy": dict(busy),
        }
    with open(os.path.join(map_dir, "dispatch-status.json"), "w", encoding="utf-8") as handle:
        json.dump(snapshot, handle, indent=1)


def take(largest):
    with lock:
        if not queue:
            return None
        sized = sorted(queue, key=lambda region: len(missing(region)[0]), reverse=largest)
        region = sized[0]
        queue.remove(region)
        return region


def give_back(region):
    with lock:
        if region not in queue and missing(region)[0]:
            queue.append(region)


def stop_asked():
    return os.path.exists(os.path.join(map_dir, "STOP"))


def verify(region, entries):
    """Decode the windows; a damaged file is removed so it gets drawn again."""
    good = 0
    for entry in entries:
        path = window_path(region, entry)
        if not os.path.exists(path):
            continue
        try:
            with Image.open(path) as image:
                image.load()
                if image.size != (1024, 1024):
                    raise ValueError(str(image.size))
            good += 1
        except Exception:
            os.remove(path)
    return good


class Card:
    def __init__(self, name, host, port, known_hosts):
        self.name, self.host, self.port = name, host, port
        self.opts = [
            "-i", KEY, "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20",
            "-o", "ServerAliveInterval=15", "-o", "StrictHostKeyChecking=accept-new",
            "-o", f"UserKnownHostsFile={known_hosts}",
        ]

    def ssh(self, command, timeout=120):
        return subprocess.run(
            ["ssh", *self.opts, "-p", str(self.port), f"root@{self.host}", command],
            capture_output=True, text=True, timeout=timeout, cwd=ROOT,
        )

    def put(self, files, dest, timeout=1800):
        return subprocess.run(
            ["scp", *self.opts, "-P", str(self.port), *[rel(name) for name in files], f"root@{self.host}:{dest}"],
            capture_output=True, text=True, timeout=timeout, cwd=ROOT,
        ).returncode == 0

    def pull(self, remote_dir, local_dir, timeout=1800):
        os.makedirs(local_dir, exist_ok=True)
        remote = subprocess.Popen(
            ["ssh", *self.opts, "-p", str(self.port), f"root@{self.host}", f"cd {remote_dir} && tar cf - ."],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=ROOT,
        )
        unpack = subprocess.run(["tar", "xf", "-", "-C", rel(local_dir)], stdin=remote.stdout, capture_output=True, timeout=timeout, cwd=ROOT)
        remote.wait(timeout=60)
        return unpack.returncode == 0 and remote.returncode == 0


def set_status(name, **fields):
    with lock:
        status.setdefault(name, {}).update(fields)


def prepare(card):
    """Upload the scripts and wait for the card's environment and model."""
    scripts = [os.path.join(ROOT, "requirements.txt"), os.path.join(ROOT, "diffusion", "run_block.py"), os.path.join(ROOT, "scripts", "card-setup.sh")]
    for _ in range(20):
        try:
            if card.ssh("mkdir -p /workspace && echo up", timeout=40).stdout.strip().endswith("up"):
                break
        except subprocess.TimeoutExpired:
            pass
        time.sleep(15)
    else:
        return False
    if not card.put(scripts, "/workspace/", timeout=300):
        return False
    card.ssh(
        "cd /workspace && sed -i 's/\\r$//' card-setup.sh && chmod +x card-setup.sh && "
        # a marker file, not pgrep: this command line itself contains the script's name
        "if [ ! -e /workspace/setup.started ]; then touch /workspace/setup.started; "
        "(setsid nohup /workspace/card-setup.sh > /var/log/setup.log 2>&1 < /dev/null &); fi; sleep 1; echo started"
    )
    started = time.time()
    while time.time() - started < SETUP_LIMIT:
        try:
            tail = card.ssh("tail -n 3 /var/log/setup.log 2>/dev/null | grep -E 'READY|FAILED' | tail -n 1", timeout=40).stdout
        except subprocess.TimeoutExpired:
            tail = ""
        if "READY" in tail:
            return True
        if "FAILED" in tail:
            return False
        set_status(card.name, state="setting up", minutes=round((time.time() - started) / 60, 1))
        time.sleep(20)
    return False


def run_remote(card, region, entries, block, tag):
    """Draw the given windows of a region on a card. Returns how many came back good."""
    # the map's name is part of every path on the card, so two maps drawn one after the other on
    # the same card (two viewing directions have regions with the same names) never share files
    map_name = os.path.basename(map_dir)
    remote = f"/workspace/{map_name}-{tag}"
    colour = f"/workspace/color-{map_name}-{region}.png"
    todo = dict(block)
    todo.pop("dir", None)
    todo["windows"] = entries
    todo_path = os.path.join(region_dir(region), f"todo-{card.name}.json")
    with open(todo_path, "w", encoding="utf-8") as handle:
        json.dump(todo, handle)
    card.ssh(f"pkill -f 'run_bloc[k].py /workspace' ; sleep 1; rm -rf {remote} && mkdir -p {remote}/windows")
    have_color = card.ssh(f"test -s {colour} && echo yes").stdout.strip() == "yes"
    if not have_color and not card.put([os.path.join(region_dir(region), "color.png")], colour):
        return 0
    if not card.put([todo_path], f"{remote}/block.json", timeout=120):
        return 0
    # The whole group gets its own input and output, or the job keeps the ssh call open until it ends.
    card.ssh(
        f"(ln -sf {colour} {remote}/color.png && cd /workspace && "
        "export HF_HOME=/workspace/hf PYTHONUNBUFFERED=1 SIMCITY_DOWNLOAD=1 SIMCITY_MODEL=addlabsviral/Qwen-Image-2.1-Turbo-4bit "
        # the card draws as this run was told to. The defaults are those of run_block.py since 11 Nov:
        # the decode in one piece and the KV cache on. SIMCITY_VAE_TILING=1 or SIMCITY_KV_CACHE=0 here change them.
        f"SIMCITY_VAE_TILING={'1' if os.environ.get('SIMCITY_VAE_TILING', '0') == '1' else '0'} "
        f"SIMCITY_KV_CACHE={'0' if os.environ.get('SIMCITY_KV_CACHE', '1') == '0' else '1'} && "
        f"setsid nohup bash -c '/opt/venv/bin/python -u /workspace/run_block.py {remote} 0/1 > {remote}/run.log 2>&1; echo $? > {remote}/exit') "
        "> /dev/null 2>&1 < /dev/null & sleep 1; echo started"
    )
    last_count, last_change = -1, time.time()
    while True:
        time.sleep(20)
        try:
            out = card.ssh(f"ls {remote}/windows | wc -l; cat {remote}/exit 2>/dev/null", timeout=40).stdout.split()
        except subprocess.TimeoutExpired:
            out = []
        if out:
            count = int(out[0]) if out[0].isdigit() else last_count
            if count != last_count:
                last_count, last_change = count, time.time()
            set_status(card.name, state="drawing", region=region, done=count, of=len(entries))
            if len(out) > 1:
                break
        if time.time() - last_change > STALL_LIMIT:
            log(f"{card.name}: no new window in {STALL_LIMIT // 60} min on {region}, stopping that job")
            card.ssh(f"pkill -f 'run_bloc[k].py {remote}' ; echo stopped")
            break
    if not card.pull(f"{remote}/windows", os.path.join(region_dir(region), "windows")):
        log(f"{card.name}: could not fetch windows of {region}")
    good = verify(region, entries)
    card.ssh(f"rm -rf {remote}")
    return good


def remote_worker(card):
    set_status(card.name, state="setting up")
    log(f"{card.name}: preparing")
    if not prepare(card):
        log(f"{card.name}: setup failed, card dropped")
        set_status(card.name, state="dropped: setup failed")
        return
    log(f"{card.name}: ready")
    failures = 0
    while failures < 3 and not stop_asked():
        region = take(largest=True)
        if region is None:
            # nothing queued: help the local card from the far end of its region
            with lock:
                target = busy.get("local")
            entries = missing(target)[0][-STEAL:] if target else []
            if not target or len(entries) < 4:
                with lock:
                    idle = not queue and ("--leave-early" in sys.argv or not any(name != "local" and name != card.name for name in busy))
                # with regions still to come (no PLANNED file yet) an idle card waits for them
                if idle and (not target or len(missing(target)[0]) < 4) and os.path.exists(os.path.join(map_dir, "PLANNED")):
                    break
                time.sleep(30)
                continue
            block = missing(target)[1]
            log(f"{card.name}: taking {len(entries)} windows from the end of {target}")
            run_remote(card, target, list(reversed(entries)), block, f"steal-{target}")
            continue
        entries, block = missing(region)
        if not entries:
            continue
        with lock:
            busy[card.name] = region
        started = time.time()
        log(f"{card.name}: {region}, {len(entries)} windows")
        try:
            good = run_remote(card, region, entries, block, region)
        except Exception as error:  # a lost connection must not end the thread
            log(f"{card.name}: {region} error {type(error).__name__}: {str(error)[:120]}")
            good = 0
        with lock:
            busy.pop(card.name, None)
        left = len(missing(region)[0])
        if left:
            failures += 1
            log(f"{card.name}: {region} came back with {good} of {len(entries)}, {left} left, back in the queue")
            give_back(region)
        else:
            failures = 0
            seconds = time.time() - started
            log(f"{card.name}: {region} done, {len(entries)} windows in {seconds / 60:.1f} min ({seconds / len(entries):.1f} s each)")
            card.ssh(f"rm -f /workspace/color-{os.path.basename(map_dir)}-{region}.png")
    state = "stopped" if stop_asked() else ("dropped: three failures" if failures >= 3 else "finished")
    set_status(card.name, state=state, region=None)
    log(f"{card.name}: {state}")


def local_worker():
    env = dict(os.environ, SIMCITY_MODEL=LOCAL_MODEL, PYTHONUNBUFFERED="1")
    # the local card renders the colour shots first; it starts drawing when LOCAL_OK appears
    while not os.path.exists(os.path.join(map_dir, "LOCAL_OK")) and not stop_asked():
        set_status("local", state="waiting for LOCAL_OK")
        time.sleep(30)
    while not stop_asked():
        region = take(largest=False)
        if region is None:
            break
        entries, _ = missing(region)
        if not entries:
            continue
        with lock:
            busy["local"] = region
        started = time.time()
        log(f"local: {region}, {len(entries)} windows")
        set_status("local", state="drawing", region=region, of=len(entries))
        with open(os.path.join(region_dir(region), "run-local.log"), "w", encoding="utf-8") as out:
            code = subprocess.run([PYTHON, "-u", os.path.join(ROOT, "diffusion", "run_block.py"), region_dir(region), "0/1"], stdout=out, stderr=subprocess.STDOUT, env=env).returncode
        verify(region, entries)
        with lock:
            busy.pop("local", None)
        left = len(missing(region)[0])
        if left:
            log(f"local: {region} exit {code}, {left} windows left, back in the queue")
            give_back(region)
            if code != 0:
                time.sleep(30)
        else:
            log(f"local: {region} done in {(time.time() - started) / 60:.1f} min")
    set_status("local", state="finished", region=None)
    log("local: finished")


def read_cards(path):
    cards = {}
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            parts = line.split()
            if len(parts) >= 4 and not line.startswith("#"):
                cards[parts[0]] = parts[1:4]
    return cards


def main():
    global map_dir
    args = [value for value in sys.argv[1:] if not value.startswith("--")]
    if len(args) < 2:
        raise SystemExit("usage: dispatch.py <map dir> <cards file> [--no-local] [--leave-early]")
    map_dir, cards_file = os.path.abspath(args[0]), args[1]
    regions = sorted(name for name in os.listdir(map_dir) if name.startswith("region-") and os.path.exists(os.path.join(map_dir, name, "block.json")))
    total = 0
    for region in regions:
        left = len(missing(region)[0])
        if left:
            queue.append(region)
            total += left
    log(f"dispatch start: {len(queue)} regions, {total} windows to draw")
    known = set(regions)
    threads: dict[str, threading.Thread] = {}
    if "--no-local" not in sys.argv:
        threads["local"] = threading.Thread(target=local_worker, daemon=True)
        threads["local"].start()
    while True:
        for name, (host, port, known_hosts) in read_cards(cards_file).items():
            if name not in threads:
                threads[name] = threading.Thread(target=remote_worker, args=(Card(name, host, port, known_hosts),), daemon=True)
                threads[name].start()
        for name in sorted(os.listdir(map_dir)):
            if name.startswith("region-") and name not in known and os.path.exists(os.path.join(map_dir, name, "block.json")):
                known.add(name)
                regions.append(name)
                left = len(missing(name)[0])
                if left:
                    with lock:
                        queue.append(name)
                    log(f"new region {name}, {left} windows")
        write_status()
        with lock:
            nothing_left = not queue and not busy
        alive = [name for name, thread in threads.items() if thread.is_alive()]
        complete = os.path.exists(os.path.join(map_dir, "PLANNED"))
        if stop_asked() and not alive:
            break
        if complete and nothing_left and all(len(missing(region)[0]) == 0 for region in regions):
            break
        time.sleep(60)
    write_status()
    left = sum(len(missing(region)[0]) for region in regions)
    log(f"dispatch end: {left} windows left")


if __name__ == "__main__":
    main()
