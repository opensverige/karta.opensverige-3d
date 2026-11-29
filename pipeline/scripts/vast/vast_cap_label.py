"""Spend cap for a whole run: wait, then destroy every Vast instance with the given label.

usage: vast_cap_label.py <label> <seconds>
Never prints the API key.
"""
import json
import sys
import time
import urllib.error
import urllib.request

LABEL = sys.argv[1]
time.sleep(int(sys.argv[2]))
KEY = open(r"C:\Users\<user>\AppData\Local\Temp\vast-sodermalm-api.key", encoding="utf-8").read().strip()
HEADERS = {"Authorization": "Bearer " + KEY, "Accept": "application/json"}


def call(method, url):
    req = urllib.request.Request(url, method=method, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode()
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        return err.code, {}


status, body = call("GET", "https://console.vast.ai/api/v1/instances/")
rows = [row for row in (body.get("instances") or []) if row.get("label") == LABEL]
print(time.strftime("%H:%M:%S"), "cap reached for label", LABEL, "instances", [row.get("id") for row in rows], flush=True)
for row in rows:
    status, out = call("DELETE", f"https://console.vast.ai/api/v0/instances/{row.get('id')}/")
    print("cap destroy", row.get("id"), status, out.get("success"), flush=True)
