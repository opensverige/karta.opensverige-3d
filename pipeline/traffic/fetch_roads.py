"""Fetch drivable OpenStreetMap roads for a district test bbox.

Reads renderer/test_area/<area>.json (read-only) and writes the Overpass
response to traffic/data/<area>-roads.json. Standard library only.

    python traffic/fetch_roads.py sodermalm
"""

from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
AREA = sys.argv[1] if len(sys.argv) > 1 else "gamla-stan"
if not re.fullmatch(r"[a-z0-9-]{1,40}", AREA):
    raise SystemExit("ogiltigt omrades-id: %s" % AREA)
BBOX_PATH = REPO / "renderer" / "test_area" / ("%s.json" % AREA)
OUT_PATH = ROOT / "data" / ("%s-roads.json" % AREA)

DRIVABLE = (
    "motorway|motorway_link|trunk|trunk_link|primary|primary_link|"
    "secondary|secondary_link|tertiary|tertiary_link|unclassified|"
    "residential|living_street|service"
)

ENDPOINTS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.openstreetmap.fr/api/interpreter",
)

USER_AGENT = "SimCity-AIkarta-traffic/0.1 (local %s traffic layer)" % AREA


def load_bbox() -> dict:
    with BBOX_PATH.open(encoding="utf-8") as handle:
        document = json.load(handle)
    bbox = document["bbox"]
    for key in ("west", "south", "east", "north"):
        if key not in bbox:
            raise SystemExit(f"bbox saknar {key} i {BBOX_PATH}")
    return bbox


def overpass_query(bbox: dict) -> str:
    south = bbox["south"]
    west = bbox["west"]
    north = bbox["north"]
    east = bbox["east"]
    return (
        "[out:json][timeout:90];\n"
        "(\n"
        f"  way[\"highway\"~\"^({DRIVABLE})$\"]"
        f"({south},{west},{north},{east});\n"
        ");\n"
        "out body;\n"
        ">;\n"
        "out skel qt;\n"
    )


def fetch(query: str) -> tuple[dict, str]:
    payload = urllib.parse.urlencode({"data": query}).encode("utf-8")
    errors: list[str] = []
    for url in ENDPOINTS:
        request = urllib.request.Request(
            url,
            data=payload,
            headers={
                "User-Agent": USER_AGENT,
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                body = response.read()
            return json.loads(body.decode("utf-8")), url
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            errors.append(f"{url}: {exc}")
            print(f"overpass misslyckades {url}: {exc}", file=sys.stderr)
    raise SystemExit("Kunde inte hamta vagar fran Overpass:\n" + "\n".join(errors))


def main() -> None:
    bbox = load_bbox()
    query = overpass_query(bbox)
    data, source = fetch(query)
    elements = data.get("elements", [])
    ways = [element for element in elements if element.get("type") == "way"]
    nodes = [element for element in elements if element.get("type") == "node"]
    if not ways or not nodes:
        raise SystemExit(
            f"Overpass svarade utan vagar (ways={len(ways)} nodes={len(nodes)})"
        )

    data["metadata"] = {
        "area_id": AREA,
        "bbox": bbox,
        "bbox_file": str(BBOX_PATH),
        "overpass_url": source,
        "highway_filter": DRIVABLE,
        "way_count": len(ways),
        "node_count": len(nodes),
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    counts = Counter(element.get("tags", {}).get("highway", "?") for element in ways)
    print(f"kalla: {source}")
    print(f"sparade: {OUT_PATH}")
    print(f"ways={len(ways)} nodes={len(nodes)}")
    print("highway:", dict(sorted(counts.items())))


if __name__ == "__main__":
    main()
