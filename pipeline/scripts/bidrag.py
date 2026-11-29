"""The owner's side of lent GPUs: put windows out to draw, collect and check what comes back.

usage: python scripts/bidrag.py lage
       python scripts/bidrag.py ny-givare <id> "<name as credited>"
       python scripts/bidrag.py stang <id> | oppna <id>
       python scripts/bidrag.py klient
       python scripts/bidrag.py packa <map dir> [--storlek 16] [--max <packets>]
       python scripts/bidrag.py prov <map dir> <windows>
       python scripts/bidrag.py hamta <map dir> [--vanta]

The job service is deploy/bidrag/ (a Worker with an R2 bucket and a D1 database). Its address and
the admin key are in C:/Users/<user>/.pixelkarta-bidrag.json, outside the project; a contributor's
key is written once to C:/Users/<user>/.pixelkarta-bidrag/<id>.txt and never printed.

packa: the windows of the map's regions that are not drawn and not already out, in packets of
  --storlek, each with one window that is already drawn here hidden among them (a check: the
  contributor's drawing of it must match ours). Kept in <map dir>/bidrag.json.
prov: one packet of already drawn windows only, to try a new card or a new contributor; nothing of
  it goes into the map, the results go to <map dir>/bidrag-prov/<packet>/.
hamta: every delivered packet of the map is checked (sizes, likeness to its colour piece, the
  hidden window against ours); a good one is unpacked into the regions' windows/ (a window drawn
  here meanwhile is kept) and accepted, which credits the contributor; a bad one is rejected and
  goes back in the queue.

A contributor's program is bidrag/ (bidrag.py and its texts) with diffusion/run_block.py, so it
draws with exactly the recipe the rented cards use. "klient" zips and uploads that.
"""
from __future__ import annotations

import io
import json
import os
import random
import sys
import tarfile
import time
import zipfile

import numpy as np
import requests
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(os.path.expanduser("~"), ".pixelkarta-bidrag.json")
KEYS = os.path.join(os.path.expanduser("~"), ".pixelkarta-bidrag")
AGENT = "pixelkarta-bidrag-admin/1"

# Checks on what comes back, measured 18 Nov on Malmö (see docs/run-log.md):
# LIKENESS: correlation of the drawn window's coarse edges with its colour piece's
LIKENESS_MIN = 0.35
# MATCH: mean difference (of 255) between the contributor's drawing of the hidden window and ours
#   (a 5070 against rented 4090s: 1.2 to 1.5)
MATCH_MAX = 6.0


def config():
    return json.load(open(CONFIG, encoding="utf-8"))


def admin(method, path, **kwargs):
    c = config()
    headers = {"Authorization": f"Bearer {c['admin']}", "User-Agent": AGENT, **kwargs.pop("headers", {})}
    response = requests.request(method, c["adress"] + path, headers=headers, timeout=kwargs.pop("timeout", 300), **kwargs)
    if response.status_code >= 400:
        raise SystemExit(f"{method} {path}: {response.status_code} {response.text[:300]}")
    return response


def edges(image, size=128):
    """Coarse structure of a picture: the gradient size of its grey image at size x size."""
    grey = np.asarray(image.convert("L").resize((size, size), Image.Resampling.BOX), dtype=np.float32)
    gx = np.abs(np.diff(grey, axis=1))[:-1, :]
    gy = np.abs(np.diff(grey, axis=0))[:, :-1]
    return gx + gy


def likeness(colour, drawn):
    a, b = edges(colour).ravel(), edges(drawn).ravel()
    a, b = a - a.mean(), b - b.mean()
    return float((a @ b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-6))


def difference(ours, theirs):
    a = np.asarray(ours.convert("RGB"), dtype=np.float32)
    b = np.asarray(theirs.convert("RGB"), dtype=np.float32)
    return float(np.abs(a - b).mean())


def regions(map_dir):
    names = sorted(n for n in os.listdir(map_dir) if n.startswith("region-") and os.path.exists(os.path.join(map_dir, n, "block.json")))
    return {n: json.load(open(os.path.join(map_dir, n, "block.json"), encoding="utf-8")) for n in names}


def window_file(map_dir, region, x, y):
    return os.path.join(map_dir, region, "windows", f"w_{x}_{y}.png")


def state_path(map_dir):
    return os.path.join(map_dir, "bidrag.json")


def load_state(map_dir):
    path = state_path(map_dir)
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {"paket": {}}


def save_state(map_dir, state):
    path = state_path(map_dir)
    with open(path + ".tmp", "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=1)
    os.replace(path + ".tmp", path)


class Canvases:
    """The regions' colour canvases, opened one at a time (each is tens of MB)."""

    def __init__(self, map_dir):
        self.map_dir, self.name, self.image = map_dir, None, None

    def piece(self, region, x, y, win):
        if region != self.name:
            self.image = Image.open(os.path.join(self.map_dir, region, "color.png")).convert("RGB")
            self.name = region
        return self.image.crop((x, y, x + win, y + win))


def build_packet(map_dir, packet_id, entries, blocks):
    """entries: [{region, x, y, kontroll}]. The tar holds the colour pieces as in/r<n>.png and
    paket.json with each piece's place in the map (for the start noise). No region names go out."""
    canvases = Canvases(map_dir)
    first = blocks[entries[0]["region"]]
    win = int(first["window"])
    spec = {"id": packet_id, "fonster": win, "markbrus": bool(first.get("groundNoise")), "rutor": []}
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for number, entry in enumerate(sorted(entries, key=lambda e: (e["region"], e["y"], e["x"]))):
            block = blocks[entry["region"]]
            piece = canvases.piece(entry["region"], entry["x"], entry["y"], win)
            data = io.BytesIO()
            piece.save(data, format="PNG")
            name = f"in/r{number}.png"
            entry["fil"] = name
            info = tarfile.TarInfo(name)
            info.size = data.tell()
            data.seek(0)
            archive.addfile(info, data)
            spec["rutor"].append({"fil": name, "x": block["offset"]["x"] + entry["x"], "y": block["offset"]["y"] + entry["y"]})
        raw = json.dumps(spec).encode("utf-8")
        info = tarfile.TarInfo("paket.json")
        info.size = len(raw)
        archive.addfile(info, io.BytesIO(raw))
    return buffer.getvalue()


def upload_packet(map_dir, state, map_name, entries, blocks, prov=False):
    packet_id = f"{map_name}-{time.strftime('%Y%m%d%H%M%S')}-{len(state['paket']):04d}"
    body = build_packet(map_dir, packet_id, entries, blocks)
    admin("PUT", f"/admin/paket/{packet_id}?karta={map_name}&rutor={len(entries)}", data=body, headers={"Content-Type": "application/x-tar"}, timeout=900)
    state["paket"][packet_id] = {"rutor": entries, "prov": prov, "skapad": time.strftime("%Y-%m-%d %H:%M:%S")}
    save_state(map_dir, state)
    print(f"{packet_id}: {len(entries)} rutor, {len(body) / 1048576:.1f} MB", flush=True)
    return packet_id


def out_already(state):
    taken = set()
    for packet in state["paket"].values():
        if packet.get("klart"):
            continue
        for entry in packet["rutor"]:
            if not entry.get("kontroll"):
                taken.add((entry["region"], entry["x"], entry["y"]))
    return taken


def drawn_windows(map_dir, blocks):
    return [(region, e["x"], e["y"]) for region, block in blocks.items() for e in block["windows"]
            if os.path.exists(window_file(map_dir, region, e["x"], e["y"])) and os.path.exists(os.path.join(map_dir, region, "color.png"))]


def packa(map_dir, size, most):
    map_name = os.path.basename(os.path.abspath(map_dir))
    blocks = regions(map_dir)
    state = load_state(map_dir)
    taken = out_already(state)
    todo = [(region, e["x"], e["y"]) for region, block in blocks.items() for e in block["windows"]
            if not os.path.exists(window_file(map_dir, region, e["x"], e["y"])) and (region, e["x"], e["y"]) not in taken]
    controls = drawn_windows(map_dir, blocks)
    if not todo:
        print("Inget kvar att rita i kartan som inte redan är utlämnat.")
        return
    if not controls:
        print("Varning: kartan har ingen ritad ruta att gömma som kontroll; paketen går ut utan.")
    made = 0
    for start in range(0, len(todo), size):
        if most and made >= most:
            break
        chunk = [{"region": r, "x": x, "y": y} for r, x, y in todo[start:start + size]]
        if controls:
            r, x, y = random.choice(controls)
            chunk.append({"region": r, "x": x, "y": y, "kontroll": True})
        upload_packet(map_dir, state, map_name, chunk, blocks)
        made += 1
    print(f"{made} paket ute, {sum(len(p['rutor']) for p in list(state['paket'].values())[-made:])} rutor.")


def prov(map_dir, count):
    map_name = os.path.basename(os.path.abspath(map_dir))
    blocks = regions(map_dir)
    state = load_state(map_dir)
    controls = drawn_windows(map_dir, blocks)
    random.shuffle(controls)
    chunk = [{"region": r, "x": x, "y": y, "kontroll": True} for r, x, y in controls[:count]]
    upload_packet(map_dir, state, map_name, chunk, blocks, prov=True)


def check(map_dir, packet, data, blocks):
    """Returns (good windows {entry index: image}, report lines, verdict)."""
    canvases = Canvases(map_dir)
    win = int(next(iter(blocks.values()))["window"])
    got, report, bad = {}, [], []
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        files = {m.name: m for m in archive.getmembers() if m.isfile()}
        receipt = json.load(archive.extractfile(files["ut/kvitto.json"])) if "ut/kvitto.json" in files else {}
        report.append(f"  kort: {receipt.get('gpu', '?')}, {receipt.get('sekunder', '?')} s")
        for index, entry in enumerate(packet["rutor"]):
            name = "ut/" + os.path.basename(entry["fil"])
            if name not in files:
                bad.append(f"{name} saknas")
                continue
            try:
                image = Image.open(io.BytesIO(archive.extractfile(files[name]).read()))
                image.load()
                image = image.convert("RGB")
            except Exception as error:
                bad.append(f"{name} går inte att läsa ({type(error).__name__})")
                continue
            if image.size != (win, win):
                bad.append(f"{name} är {image.size}")
                continue
            like = likeness(canvases.piece(entry["region"], entry["x"], entry["y"], win), image)
            line = f"  {name}: likhet {like:.2f}"
            if like < LIKENESS_MIN:
                bad.append(f"{name} liknar inte sin färgbild ({like:.2f})")
            if entry.get("kontroll"):
                with Image.open(window_file(map_dir, entry["region"], entry["x"], entry["y"])) as ours:
                    diff = difference(ours, image)
                line += f", skillnad mot vår {diff:.1f}"
                entry["skillnad"] = round(diff, 2)
                if diff > MATCH_MAX:
                    bad.append(f"{name} (kontroll) skiljer {diff:.1f} från vår")
            entry["likhet"] = round(like, 3)
            report.append(line)
            got[index] = image
    return got, report, bad, receipt


def hamta(map_dir, wait):
    map_name = os.path.basename(os.path.abspath(map_dir))
    blocks = regions(map_dir)
    while True:
        state = load_state(map_dir)
        open_ones = {k for k, p in state["paket"].items() if not p.get("klart")}
        delivered = [row for row in admin("GET", f"/admin/paket?tillstand=klart&karta={map_name}").json() if row["id"] in open_ones]
        for row in delivered:
            packet = state["paket"][row["id"]]
            data = admin("GET", f"/admin/paket/{row['id']}/ut", timeout=900).content
            got, report, bad, receipt = check(map_dir, packet, data, blocks)
            print(f"{row['id']} från {row['givare']}:")
            print("\n".join(report))
            if bad:
                admin("POST", f"/admin/paket/{row['id']}/kassera")
                packet.setdefault("kasserat", []).append({"givare": row["givare"], "tid": time.strftime("%Y-%m-%d %H:%M:%S"), "varfor": bad[:5]})
                print("  KASSERAT: " + "; ".join(bad[:5]) + ". Tillbaka i kön.")
            else:
                written = 0
                for index, image in got.items():
                    entry = packet["rutor"][index]
                    if packet.get("prov"):
                        target = os.path.join(map_dir, "bidrag-prov", row["id"], f"{entry['region']}_w_{entry['x']}_{entry['y']}.png")
                    elif entry.get("kontroll"):
                        continue
                    else:
                        target = window_file(map_dir, entry["region"], entry["x"], entry["y"])
                        if os.path.exists(target):
                            continue  # drawn here meanwhile: ours is kept
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    image.save(target + ".tmp", format="PNG")
                    os.replace(target + ".tmp", target)
                    written += 1
                admin("POST", f"/admin/paket/{row['id']}/godkann")
                packet.update(klart=time.strftime("%Y-%m-%d %H:%M:%S"), givare=row["givare"], kvitto=receipt)
                where = "bidrag-prov/" if packet.get("prov") else "kartan"
                print(f"  GODKÄNT: {written} rutor in i {where}.")
            save_state(map_dir, state)
        left = [k for k, p in state["paket"].items() if not p.get("klart")]
        if not wait or not left:
            print(f"{len(left)} paket ute som inte är hämtade.")
            return
        time.sleep(60)


def lage():
    status = admin("GET", "/admin/lage").json()
    for row in status["paket"]:
        print(f"{row['karta']:<22} {row['tillstand']:<9} {row['paket']:>5} paket {row['rutor']:>6} rutor")
    for row in status["givare"]:
        seen = time.strftime("%Y-%m-%d %H:%M", time.localtime(row["senast"] / 1000)) if row["senast"] else "aldrig"
        print(f"givare {row['id']:<16} {row['namn']:<24} {'aktiv' if row['aktiv'] else 'stängd':<7} {row['rutor']:>6} rutor  {row['kasserade']} kasserade  senast {seen}")
    for row in status["utlanade"]:
        print(f"utlånat {row['id']} till {row['givare']}, försök {row['forsok']}")


def new_giver(giver_id, name):
    result = admin("POST", "/admin/givare", json={"id": giver_id, "namn": name}).json()
    os.makedirs(KEYS, exist_ok=True)
    path = os.path.join(KEYS, f"{giver_id}.txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(result["nyckel"] + "\n")
    print(f"Givaren {giver_id} ({name}) finns. Nyckeln står i {path}: skicka den till givaren, den visas inte igen.")


def client():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(os.listdir(os.path.join(ROOT, "bidrag"))):
            path = os.path.join(ROOT, "bidrag", name)
            if os.path.isfile(path) and name not in ("nyckel.txt",) and not name.endswith(".pyc"):
                archive.write(path, f"pixelkarta-bidrag/{name}")
        archive.write(os.path.join(ROOT, "diffusion", "run_block.py"), "pixelkarta-bidrag/run_block.py")
    data = buffer.getvalue()
    local = os.path.join(ROOT, "bidrag-dist", "pixelkarta-bidrag.zip")
    os.makedirs(os.path.dirname(local), exist_ok=True)
    open(local, "wb").write(data)
    admin("PUT", "/admin/klient", data=data, headers={"Content-Type": "application/zip"})
    print(f"Programmet uppladdat ({len(data) / 1024:.0f} kB), och sparat i {local}.")


def main():
    flags = sys.argv[1:]
    with_value = {"--storlek", "--max"}
    args = [a for i, a in enumerate(flags) if not a.startswith("--") and not (i and flags[i - 1] in with_value)]

    def flag(name, default):
        return int(flags[flags.index(name) + 1]) if name in flags else default

    if not args:
        raise SystemExit(__doc__)
    command = args[0]
    if command == "lage":
        lage()
    elif command == "ny-givare" and len(args) == 3:
        new_giver(args[1], args[2])
    elif command in ("stang", "oppna") and len(args) == 2:
        print(admin("POST", f"/admin/givare/{args[1]}/{command}").json())
    elif command == "klient":
        client()
    elif command == "packa" and len(args) == 2:
        packa(args[1], flag("--storlek", 16), flag("--max", 0))
    elif command == "prov" and len(args) == 3:
        prov(args[1], int(args[2]))
    elif command == "hamta" and len(args) == 2:
        hamta(args[1], "--vanta" in flags)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
