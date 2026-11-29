"""Read-only Vast status: running instances and credit. Never prints the API key."""
import json
import urllib.error
import urllib.request

KEY = open(r"C:\Users\<user>\AppData\Local\Temp\vast-sodermalm-api.key", encoding="utf-8").read().strip()


def get(url):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + KEY, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode()
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", "replace").replace(KEY, "[redacted]")
        return err.code, {"error": detail[:300]}


status, body = get("https://console.vast.ai/api/v1/instances/")
print("instances_http", status, "found", body.get("instances_found") if isinstance(body, dict) else None)
rows = body.get("instances") if isinstance(body, dict) else None
if isinstance(rows, dict):
    rows = [rows]
for row in rows or []:
    print(json.dumps({
        "id": row.get("id"),
        "label": row.get("label"),
        "actual_status": row.get("actual_status"),
        "intended_status": row.get("intended_status"),
        "cur_state": row.get("cur_state"),
        "status_msg": (row.get("status_msg") or "")[:160],
        "gpu": row.get("gpu_name"),
        "geo": row.get("geolocation"),
        "dph_total": row.get("dph_total"),
        "start_date": row.get("start_date"),
        "duration": row.get("duration"),
        "ssh_host": row.get("ssh_host"),
        "ssh_port": row.get("ssh_port"),
        "public_ipaddr": row.get("public_ipaddr"),
        "gpu_util": row.get("gpu_util"),
        "disk_space": row.get("disk_space"),
    }))
if not rows:
    print("no instances", json.dumps(body)[:300])

status, user = get("https://console.vast.ai/api/v0/users/current/")
print("user_http", status)
if isinstance(user, dict):
    print(json.dumps({k: user.get(k) for k in ("credit", "balance", "total_spend", "balance_threshold")}))
