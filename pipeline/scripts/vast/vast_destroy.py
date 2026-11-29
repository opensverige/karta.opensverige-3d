"""Destroy one named Vast instance, then list what is left. Never prints the API key."""
import json
import sys
import urllib.error
import urllib.request

KEY = open(r"C:\Users\<user>\AppData\Local\Temp\vast-sodermalm-api.key", encoding="utf-8").read().strip()
INSTANCE = int(sys.argv[1])


def call(method, url):
    req = urllib.request.Request(url, method=method, headers={"Authorization": "Bearer " + KEY, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode()
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", "replace").replace(KEY, "[redacted]")
        return err.code, {"error": detail[:300]}


status, body = call("DELETE", f"https://console.vast.ai/api/v0/instances/{INSTANCE}/")
print("destroy", INSTANCE, "http", status, "success", body.get("success") if isinstance(body, dict) else None)
if status != 200:
    print(json.dumps(body)[:300])
status, body = call("GET", "https://console.vast.ai/api/v1/instances/")
print("after_http", status, "found", body.get("instances_found") if isinstance(body, dict) else None)
for row in (body.get("instances") or []) if isinstance(body, dict) else []:
    print("still", row.get("id"), row.get("label"), row.get("actual_status"), row.get("dph_total"))
status, user = call("GET", "https://console.vast.ai/api/v0/users/current/")
if isinstance(user, dict):
    print(json.dumps({k: user.get(k) for k in ("credit", "total_spend")}))
