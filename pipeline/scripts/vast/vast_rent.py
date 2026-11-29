"""List Sweden RTX 4090 offers by estimated crop-test cost, or rent one. Never prints the API key.

usage: vast_rent.py list
       vast_rent.py rent <offer_id> <max_dph> <max_down_cost_per_gb>
       vast_rent.py poll <instance_id>
"""
import json
import sys
import urllib.error
import urllib.request

KEY = open(r"C:\Users\<user>\AppData\Local\Temp\vast-sodermalm-api.key", encoding="utf-8").read().strip()
COUNTRY = "Sweden"  # the last argument of list/rent overrides it, e.g. Germany
if len(sys.argv) > 2 and sys.argv[-1].isalpha():
    COUNTRY = sys.argv.pop()
GPU = __import__("os").environ.get("VAST_GPU", "RTX 4090")
HOURS = 0.2  # rental time the crop test needs
DOWN_GB = 14.0  # model + wheels, from the bills of the earlier crop runs


def call(method, url, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": "Bearer " + KEY,
        "Content-Type": "application/json",
        "Accept": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            raw = resp.read().decode()
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        return err.code, {"error": err.read().decode("utf-8", "replace").replace(KEY, "[redacted]")[:300]}


def running():
    status, body = call("GET", "https://console.vast.ai/api/v1/instances/")
    return body.get("instances") or [] if isinstance(body, dict) else None


def offers():
    query = {
        "limit": 64,
        "type": "ondemand",
        "rentable": {"eq": True},
        "rented": {"eq": False},
        "num_gpus": {"eq": 1},
        "gpu_name": {"eq": GPU},
        "allocated_storage": 50,
    }
    status, body = call("POST", "https://console.vast.ai/api/v0/bundles/", query)
    rows = []
    for row in (body or {}).get("offers") or []:
        if row.get("gpu_name") != GPU or row.get("num_gpus") not in (None, 1):
            continue
        if row.get("type") in ("bid", "interruptible"):
            continue
        if COUNTRY not in (row.get("geolocation") or ""):
            continue
        price = row.get("dph_total")
        if not isinstance(price, (int, float)) or price <= 0 or not row.get("id"):
            continue
        down = row.get("inet_down_cost") or 0.0
        row["_est"] = price * HOURS + DOWN_GB * down
        rows.append(row)
    rows.sort(key=lambda r: r["_est"])
    return rows


def show(row):
    print(json.dumps({
        "offer": row.get("id"),
        "dph_total": round(row.get("dph_total"), 4),
        "down_per_gb": row.get("inet_down_cost"),
        "up_per_gb": row.get("inet_up_cost"),
        "down_mbps": row.get("inet_down"),
        "reliability": row.get("reliability2"),
        "geo": row.get("geolocation"),
        "est_total_usd": round(row["_est"], 3),
    }))


command = sys.argv[1]
if command == "list":
    live = running()
    print("running_instances", None if live is None else len(live))
    for row in offers()[:8]:
        show(row)
elif command == "rent":
    offer_id, max_dph, max_down = int(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
    live = running()
    expected = int(__import__("os").environ.get("VAST_EXPECT_RUNNING", "0"))
    if live is None or len(live) != expected:
        print("refuse: running instances", None if live is None else [r.get("id") for r in live], "expected", expected)
        raise SystemExit(2)
    listed = offers()
    match = [r for r in listed if r.get("id") == offer_id]
    if not match and offer_id == 0:
        # offer ids rotate between searches: take the cheapest listed offer within the limits
        match = [r for r in listed if r["dph_total"] >= float(__import__("os").environ.get("VAST_MIN_DPH", "0")) and r["dph_total"] <= max_dph and (r.get("inet_down_cost") or 0) <= max_down and (r.get("inet_down") or 0) >= float(__import__("os").environ.get("VAST_MIN_MBPS", "500")) and (r.get("reliability2") or 0) >= float(__import__("os").environ.get("VAST_MIN_REL", "0.98"))]
        if match:
            offer_id = match[0]["id"]
    if not match:
        print("refuse: offer no longer listed")
        raise SystemExit(3)
    offer = match[0]
    if offer["dph_total"] > max_dph or (offer.get("inet_down_cost") or 0) > max_down:
        print("refuse: price changed")
        show(offer)
        raise SystemExit(4)
    payload = {
        "client_id": "me",
        "image": "pytorch/pytorch:latest",
        "disk": 50,
        "label": __import__("os").environ.get("VAST_LABEL", "innerstad"),
        "runtype": "ssh_direc ssh_proxy",
        "python_utf8": True,
        "lang_utf8": True,
        "cancel_unavail": True,
        "onstart": "mkdir -p /workspace && touch /workspace/vast-ready\n",
    }
    status, created = call("PUT", "https://console.vast.ai/api/v0/asks/%s/" % offer_id, payload)
    show(offer)
    print("create_http", status, "success", created.get("success") if isinstance(created, dict) else None,
          "instance", created.get("new_contract") if isinstance(created, dict) else None)
    if not (isinstance(created, dict) and created.get("success")):
        print(json.dumps(created)[:300])
elif command == "poll":
    wanted = int(sys.argv[2])
    rows = [r for r in (running() or []) if r.get("id") == wanted]
    if not rows:
        print("absent")
        raise SystemExit(5)
    row = rows[0]
    port = None
    for item in ((row.get("ports") or {}).get("22/tcp") or []):
        if item.get("HostIp") == "0.0.0.0":
            port = item.get("HostPort")
    print(json.dumps({
        "status": row.get("actual_status"),
        "msg": (row.get("status_msg") or "")[:120],
        "ip": row.get("public_ipaddr"),
        "direct_port": port,
        "ssh_host": row.get("ssh_host"),
        "ssh_port": row.get("ssh_port"),
        "dph_total": row.get("dph_total"),
    }))
