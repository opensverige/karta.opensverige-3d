"""Read-only: Vast charges of the last two days per instance, split by item type. Never prints the API key.

usage: vast_charges.py [label text]   only instances whose label contains the text (default: all)
"""
import sys
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

KEY = open(r"C:\Users\<user>\AppData\Local\Temp\vast-sodermalm-api.key", encoding="utf-8").read().strip()


def get(url):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + KEY, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as err:
        return err.code, {"error": err.read().decode("utf-8", "replace").replace(KEY, "[redacted]")[:300]}


end = int(datetime.now(timezone.utc).timestamp()) + 86400
start = end - 3 * 86400
WANT = sys.argv[1] if len(sys.argv) > 1 else ""
total = 0.0
url = "https://console.vast.ai/api/v0/charges/?" + urllib.parse.urlencode(
    {"select_filters": json.dumps({"day": {"gte": start, "lte": end}})}
)
status, body = get(url)
rows = body.get("results") or [] if isinstance(body, dict) else []
print("charges_http", status, "rows", len(rows), "sum", round(sum((r.get("amount") or 0) for r in rows), 4))
for r in rows:
    label = str((r.get("metadata") or {}).get("label") or "")
    src = str(r.get("source") or "")
    if WANT not in label:
        continue
    total += r.get("amount") or 0
    parts = {}
    for item in r.get("items") or []:
        kind = item.get("type")
        parts[kind] = parts.get(kind, 0) + (item.get("amount") or 0)
        if kind in ("bwd", "bwu", "gpu"):
            print("   ", kind, (item.get("description") or "")[:110])
    print(src, label, "total", round(r.get("amount") or 0, 4), {k: round(v, 4) for k, v in parts.items()})
print("total for label", repr(WANT), round(total, 4))
status, user = get("https://console.vast.ai/api/v0/users/current/")
print("credit", round(user.get("credit") or 0, 4))
