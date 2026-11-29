"""Write the dispatcher's cards file from the running Vast instances. Never prints the API key.

usage: refresh_cards.py <cards file> [exclude ids...]
Prints one line per instance and the prepaid credit.
"""
import json
import sys
import urllib.request

KEY = open(r"C:\Users\<user>\AppData\Local\Temp\vast-sodermalm-api.key", encoding="utf-8").read().strip()
SCRATCH = "C:/Users/<user>/AppData/Local/Temp/claude/476dd3e552dfb045/4f0bfd37-75b1-4164-9f80-926850c5d7b5/scratchpad"


def get(url):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + KEY, "Accept": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read().decode())


out_path = sys.argv[1]
exclude = set(sys.argv[2:])
rows = get("https://console.vast.ai/api/v1/instances/").get("instances") or []
lines = []
for row in rows:
    iid = str(row.get("id"))
    port = None
    for item in ((row.get("ports") or {}).get("22/tcp") or []):
        if item.get("HostIp") == "0.0.0.0":
            port = item.get("HostPort")
    name = "c" + iid[-4:]
    state = row.get("actual_status")
    msg = (row.get("status_msg") or "").replace("\n", " ")[:70]
    print(f"{name} {iid} {row.get('gpu_name')} {row.get('geolocation')} {state} port {port} ${row.get('dph_total'):.3f}/h | {msg}")
    if state == "running" and port and iid not in exclude:
        lines.append(f"{name} {row.get('public_ipaddr')} {port} {SCRATCH}/known_hosts_{iid}")
with open(out_path, "w", encoding="utf-8") as handle:
    handle.write("\n".join(lines) + ("\n" if lines else ""))
user = get("https://console.vast.ai/api/v0/users/current/")
print(f"cards in file {len(lines)} | credit ${user.get('credit'):.3f}")
