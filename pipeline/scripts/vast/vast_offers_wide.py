"""Read-only: what is rentable right now, in Sweden (any 24 GB+ card) and RTX 4090 elsewhere. Never prints the API key."""
import json
import urllib.error
import urllib.request

KEY = open(r"C:\Users\<user>\AppData\Local\Temp\vast-sodermalm-api.key", encoding="utf-8").read().strip()
HOURS, DOWN_GB = 0.3, 14.0


def search(gpu_name):
    query = {
        "limit": 64,
        "type": "ondemand",
        "rentable": {"eq": True},
        "rented": {"eq": False},
        "num_gpus": {"eq": 1},
        "gpu_name": {"eq": gpu_name},
        "allocated_storage": 50,
    }
    req = urllib.request.Request(
        "https://console.vast.ai/api/v0/bundles/",
        data=json.dumps(query).encode(),
        method="POST",
        headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            return json.loads(resp.read().decode()).get("offers") or []
    except urllib.error.HTTPError as err:
        print("http", err.code)
        return []


rows = []
for name in ("RTX 4090", "RTX 5090", "RTX 3090", "RTX 3090 Ti", "RTX 4090 D", "RTX A5000", "RTX 6000Ada"):
    for row in search(name):
        price = row.get("dph_total")
        if not isinstance(price, (int, float)) or price <= 0:
            continue
        if row.get("type") in ("bid", "interruptible"):
            continue
        row["_est"] = price * HOURS + DOWN_GB * (row.get("inet_down_cost") or 0.0)
        rows.append(row)
sweden = sorted((r for r in rows if "Sweden" in (r.get("geolocation") or "")), key=lambda r: r["_est"])
print("Sweden, any card:", len(sweden))
for r in sweden[:8]:
    print("  ", r.get("id"), r.get("gpu_name"), round(r["dph_total"], 3), "$/h down", round(r.get("inet_down_cost") or 0, 4),
          "$/GB est", round(r["_est"], 2), r.get("geolocation"), "rel", round(r.get("reliability2") or 0, 3))
near = ("Norway", "Finland", "Denmark", "Germany", "Netherlands", "Estonia", "Poland", "Iceland", "Latvia", "Lithuania")
europe = sorted((r for r in rows if r.get("gpu_name") == "RTX 4090" and any(c in (r.get("geolocation") or "") for c in near)),
                key=lambda r: r["_est"])
print("RTX 4090 in nearby countries:", len(europe))
for r in europe[:8]:
    print("  ", r.get("id"), round(r["dph_total"], 3), "$/h down", round(r.get("inet_down_cost") or 0, 4), "$/GB est",
          round(r["_est"], 2), r.get("geolocation"), "rel", round(r.get("reliability2") or 0, 3), "mbps", round(r.get("inet_down") or 0))
