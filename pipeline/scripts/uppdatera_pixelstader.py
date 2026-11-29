"""Bring the pixel cities up to date with karta.opensverige.se, all the way, and check the result.

usage: python scripts/uppdatera_pixelstader.py [--om-andrad] [--vanta [<id>,<id>...]] [--minuter N]
                                               [--utan-uppladdning] [--key <R2 key file>]

Gustaf, 18 Nov 2026: when a contribution has gone through the method, it is to be updated all the
way, and the building is to be lit when the organisation is in a pixel city and its exact address
is known. A lit house and a place in the water are decided by the picture service, not by the
site's repository (make_site_files.py), so after every published change to an organisation in a
pixel city these steps must run on this PC (they need the height pictures of the maps):

  1. make_opensverige_layer.py --refresh   the site's data from production, its buildings from
                                           OpenStreetMap, each building's pixels in each map
  2. make_opensverige_utan_vatten.py       places in the water for those without an address
  3. make_site_files.py --upload <key>     karta.json and the house pictures, to the R2 bucket

and then this script checks, for every organisation the site has in a pixel city's
municipalities (sole traders are never on the pixel map): one with an exact address has its house
in the uploaded karta.json, one without has a place in the water. A house taken more than
UNSURE metres from the point (the point is not inside any building, for instance when the house
number is missing in OpenStreetMap) is lit but listed as unsure. It reads the uploaded karta.json
back from the bucket, and waits until the Worker hands out the new one (its cache is 300 s).

  --om-andrad   do nothing when the organisations in the pixel cities are as at the last run
                (a cheap check, for a scheduled run: one request to the site)
  --vanta       wait first until production has new data for the pixel cities (after a merge,
                Vercel builds for a minute or two), and with ids until each of them is in it
  --minuter     how long --vanta waits, default 20

State of the last good run: deploy/site/senast.json (what was checked, and what changed).
Exit codes: 0 done (or nothing to do), 1 a step failed or an organisation lacks its house or its
place, 2 --vanta ran out of time.

Standard library only (the steps it runs need numpy and Pillow, as before).
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

SITE = "https://karta.opensverige.se"
WORKER = "https://pixelkarta.gustaf-garnow.workers.dev/v1"
KEY = os.path.join(os.path.expanduser("~"), ".r2-pixelkarta.json")
STATE = os.path.join(ROOT, "deploy", "site", "senast.json")
UPLOADED = os.path.join(ROOT, "deploy", "site", "v1", "karta.json")
UNSURE = 10  # metres between the point and the house taken, above which the house is listed as unsure
AGENT = {"User-Agent": "pixelkarta-uppdatering/1.0"}
# the same as make_opensverige_layer.py (not imported: that pulls in numpy for a cheap --om-andrad)
CITY_OF = {"0180": "stockholm", "0184": "stockholm", "0183": "stockholm", "0182": "stockholm", "1480": "goteborg", "1280": "malmo"}


def say(text):
    print(text, flush=True)


def fetch(url, headers=None, tries=4):
    for attempt in range(tries):
        try:
            request = urllib.request.Request(url, headers=dict(AGENT, **(headers or {})))
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read()
        except Exception as error:  # noqa: BLE001 - the site or the Worker busy for a moment
            if attempt == tries - 1:
                raise
            say(f"  {url}: {type(error).__name__} {error}, trying again")
            time.sleep(5 * (attempt + 1))


def production():
    # a query part of its own, so that no cache between here and Vercel answers with an old file
    return json.loads(fetch(f"{SITE}/api/karta.json?t={int(time.time())}").decode("utf-8"))


def in_pixel_cities(data):
    """The site's organisations that the pixel map is about: those in its municipalities, not sole traders."""
    return sorted((o for o in data["organisationer"] if o.get("k") in CITY_OF and o.get("t") != "enskild_firma"), key=lambda o: o["id"])


def fingerprint(orgs):
    rows = [[o["id"], o.get("k"), o.get("t"), o.get("pt"), o.get("lat"), o.get("lng"), o.get("n")] for o in orgs]
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False).encode("utf-8")).hexdigest()


def last_state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def run(step, *args):
    say(f"-- {step} {' '.join(args)}")
    started = time.time()
    done = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", step), *args], cwd=ROOT,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    lines = done.stdout.splitlines()
    # the steps say a lot about each organisation; the counts at the end are what matter here
    for line in lines[-8:]:
        say("   " + line)
    if done.returncode != 0:
        say(f"   FAILED ({done.returncode}) after {time.time() - started:.0f} s; the whole output:")
        for line in lines:
            say("   | " + line)
        raise SystemExit(1)
    say(f"   {time.time() - started:.0f} s")
    return lines


def check(orgs, manifest, layer):
    """What the pixel map will show for each organisation, against what the site says. Returns (faults, unsure, table)."""
    cities = {c["id"]: c for c in manifest["cities"]}
    placed = {o["id"]: o for o in layer["orgs"]}
    faults, unsure, table = [], [], {}
    for o in orgs:
        city = cities.get(CITY_OF[o["k"]])
        if city is None:
            faults.append(f"{o['id']}: the city {CITY_OF[o['k']]} is not in karta.json")
            continue
        mine = placed.get(o["id"], {})
        if o.get("pt") == "exakt":
            key = city["addresses"].get(o["id"])
            if key and key in city["houses"]:
                table[o["id"]] = ("hus", city["id"], key)
                far = mine.get("husavstand")
                if far is not None and far > UNSURE:
                    unsure.append(f"{o['id']} ({city['label']}): the house taken is {far} m from the point, nearest building")
            elif not mine.get("at"):
                # outside what is drawn (Malmö's map is the city inside the ring road): a dot on the flat map
                table[o["id"]] = ("utanfor", city["id"], None)
            else:
                faults.append(f"{o['id']} ({city['label']}): exact address but no house (no building within 40 m, or none found in the map)")
                table[o["id"]] = ("utan-hus", city["id"], None)
        else:
            if o["id"] in city["water"]:
                table[o["id"]] = ("vatten", city["id"], None)
            else:
                faults.append(f"{o['id']} ({city['label']}): no exact address and no place in the water")
                table[o["id"]] = ("saknas", city["id"], None)
    return faults, unsure, table


def main():
    args = sys.argv[1:]
    only_if_changed = "--om-andrad" in args
    upload = "--utan-uppladdning" not in args
    key_file = args[args.index("--key") + 1] if "--key" in args else KEY
    minutes = float(args[args.index("--minuter") + 1]) if "--minuter" in args else 20
    wait_ids = []
    if "--vanta" in args:
        following = args[args.index("--vanta") + 1] if args.index("--vanta") + 1 < len(args) else ""
        wait_ids = [x for x in following.split(",") if x and not following.startswith("--")]
    before = last_state()

    data = production()
    orgs = in_pixel_cities(data)
    mark = fingerprint(orgs)
    if "--vanta" in args:
        deadline = time.time() + minutes * 60
        while True:
            have = {o["id"] for o in data["organisationer"]}
            missing = [i for i in wait_ids if i not in have]
            if not missing and (wait_ids or mark != before.get("fingerprint")):
                break
            if time.time() > deadline:
                say(f"production has not changed in {minutes:g} min" + (f"; not there yet: {', '.join(missing)}" if missing else ""))
                return 2
            say("waiting for production" + (f" ({', '.join(missing)} not there yet)" if missing else " (no new data for the pixel cities yet)"))
            time.sleep(30)
            data = production()
            orgs = in_pixel_cities(data)
            mark = fingerprint(orgs)
    if only_if_changed and mark == before.get("fingerprint"):
        say(f"nothing new: {len(orgs)} organisations in the pixel cities, as at {before.get('when')}")
        return 0

    say(f"production {data.get('generated_at')}: {len(data['organisationer'])} organisations, {len(orgs)} in the pixel cities' municipalities "
        f"({sum(o.get('pt') == 'exakt' for o in orgs)} with an exact address)")
    run("make_opensverige_layer.py", "--refresh")
    run("make_opensverige_utan_vatten.py")
    if upload:
        if not os.path.exists(key_file):
            say(f"no R2 key at {key_file}: run with --key, or --utan-uppladdning")
            return 1
        run("make_site_files.py", "--upload", key_file)
    else:
        run("make_site_files.py")

    manifest = json.load(open(UPLOADED, encoding="utf-8"))
    layer = json.load(open(os.path.join(ROOT, "viewer", "opensverige", "orgs.json"), encoding="utf-8"))
    # the layer step read production again; check against what it read, which is at least as new
    checked = in_pixel_cities(json.load(open(os.path.join(ROOT, "traffic", "data", "opensverige-karta.json"), encoding="utf-8")))
    faults, unsure, table = check(checked, manifest, layer)
    mark = fingerprint(checked)

    if upload:
        from upload_r2 import Bucket  # noqa: PLC0415 - only needed with an upload
        status, body = Bucket(json.load(open(key_file, encoding="utf-8-sig"))).request("GET", "v1/karta.json")
        local = open(UPLOADED, "rb").read()
        if status != 200 or body != local:
            faults.append(f"the bucket's v1/karta.json is not the one just made (HTTP {status})")
        else:
            say("the bucket holds the new karta.json")
        # the Worker as the site's pages ask it; it may answer from its cache for up to 300 s
        deadline, served = time.time() + 420, False
        while time.time() < deadline:
            try:
                if fetch(f"{WORKER}/karta.json", {"Origin": SITE, "Referer": SITE + "/"}, tries=2) == local:
                    served = True
                    break
            except Exception as error:  # noqa: BLE001
                say(f"  the Worker: {type(error).__name__} {error}")
            time.sleep(30)
        say("the Worker hands out the new karta.json: the site shows it at the next page load" if served
            else "the Worker still hands out an older karta.json after 7 min (its cache); the bucket is right")

    old = before.get("table", {})
    changes = []
    for oid, (what, city, house) in sorted(table.items()):
        was = old.get(oid)
        if was is None:
            changes.append(f"{oid}: new, {what} in {city}")
        elif was[0] != what or was[2] != house:
            changes.append(f"{oid}: {was[0]} -> {what} in {city}")
    for oid in sorted(set(old) - set(table)):
        changes.append(f"{oid}: no longer in the pixel cities")
    counts = {}
    for what, city, _ in table.values():
        counts.setdefault(city, {}).setdefault(what, 0)
        counts[city][what] += 1

    say("")
    for city, c in sorted(counts.items()):
        say(f"{city}: " + ", ".join(f"{n} {what}" for what, n in sorted(c.items())))
    say("changed since the last run: " + ("; ".join(changes) if changes else "nothing"))
    for line in unsure:
        say("unsure: " + line)
    for line in faults:
        say("FAULT: " + line)
    if faults:
        return 1
    if upload:
        state = {"when": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "fingerprint": mark,
                 "production": data.get("generated_at"), "counts": counts, "changes": changes, "unsure": unsure, "table": table}
        with open(STATE, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(state, handle, ensure_ascii=False, indent=1)
    say("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
