"""Intelligent Driver Model on a district drivable road network.

Reads traffic/data/<area>-roads.json, simulates 60 seconds, and writes
traffic/data/<area>-vehicles.json. Standard library only.

    python traffic/simulate.py sodermalm
"""

from __future__ import annotations

import json
import math
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
AREA = sys.argv[1] if len(sys.argv) > 1 else "gamla-stan"
if not re.fullmatch(r"[a-z0-9-]{1,40}", AREA):
    raise SystemExit("ogiltigt omrades-id: %s" % AREA)
BBOX_PATH = REPO / "renderer" / "test_area" / ("%s.json" % AREA)
ROADS_PATH = ROOT / "data" / ("%s-roads.json" % AREA)
OUT_PATH = ROOT / "data" / ("%s-vehicles.json" % AREA)

DRIVABLE = {
    "motorway", "motorway_link", "trunk", "trunk_link",
    "primary", "primary_link", "secondary", "secondary_link",
    "tertiary", "tertiary_link", "unclassified", "residential",
    "living_street", "service",
}
CLASS_SPEED_KMH = {
    "motorway": 70, "motorway_link": 50, "trunk": 50, "trunk_link": 40,
    "primary": 50, "primary_link": 40, "secondary": 40, "secondary_link": 40,
    "tertiary": 30, "tertiary_link": 30, "unclassified": 30, "residential": 30,
    "living_street": 20, "service": 15,
}

# Treiber / Kesting Intelligent Driver Model, urban parameters.
A = 1.4
B = 2.0
TIME_HEADWAY = 1.5
MIN_GAP = 2.0
DELTA = 4
VEHICLE_LENGTH = 4.5
LOOKAHEAD = 90.0
DT = 0.1
SIM_TIME = 60.0
MAX_VEHICLES = 24
MIN_SPAWN_LENGTH = 18.0


@dataclass
class Edge:
    index: int
    id: str
    way_id: int
    name: str
    highway: str
    v0: float
    ax: float
    ay: float
    bx: float
    by: float
    length: float
    start: int
    end: int
    heading: tuple[float, float]


@dataclass
class Vehicle:
    id: int
    edge: int
    s: float
    v: float
    travel: float = 0.0
    start_lat: float = 0.0
    start_lon: float = 0.0
    x0: float = 0.0
    y0: float = 0.0
    max_offset: float = 0.0


def load_bbox() -> dict:
    with BBOX_PATH.open(encoding="utf-8") as handle:
        bbox = json.load(handle)["bbox"]
    return {key: float(bbox[key]) for key in ("west", "south", "east", "north")}


def speed_mps(tags: dict, highway: str) -> float:
    default = CLASS_SPEED_KMH.get(highway, 30)
    raw = str(tags.get("maxspeed", "")).strip().lower()
    if raw in {"", "signals", "none", "variable"}:
        kmh = default
    elif raw.startswith("se:"):
        kmh = {"se:urban": 50, "se:rural": 70, "se:trunk": 90}.get(raw, default)
    elif raw in {"walk", "walking"}:
        kmh = 7
    else:
        number = []
        for char in raw.replace(",", "."):
            if char.isdigit() or (char == "." and number):
                number.append(char)
            elif number:
                break
        try:
            kmh = float("".join(number))
        except ValueError:
            kmh = default
        if "mph" in raw:
            kmh *= 1.609344
    return max(2.0, kmh / 3.6)


def allowed(tags: dict) -> bool:
    highway = tags.get("highway", "")
    if highway not in DRIVABLE or tags.get("area") == "yes":
        return False
    motor = tags.get("motor_vehicle")
    car = tags.get("motorcar")
    if motor in {"no", "private"} or car in {"no", "private"}:
        return False
    if tags.get("vehicle") in {"no", "private"}:
        return False
    access = tags.get("access")
    if access in {"no", "private"}:
        granted = {"yes", "designated", "permissive"}
        if motor not in granted and car not in granted:
            return False
    return True


def directions(tags: dict) -> tuple[str, ...]:
    raw = str(tags.get("oneway", "")).strip().lower()
    if raw in {"yes", "1", "true"}:
        return ("f",)
    if raw in {"-1", "reverse"}:
        return ("b",)
    if tags.get("junction") in {"roundabout", "circular"}:
        return ("f",)
    return ("f", "b")

def _inside(lon, lat, side, box):
    west, south, east, north = box
    if side == "left":
        return lon >= west
    if side == "right":
        return lon <= east
    if side == "bottom":
        return lat >= south
    return lat <= north


def _cross(p, q, side, box):
    west, south, east, north = box
    lon1, lat1, _nid1 = p
    lon2, lat2, _nid2 = q
    if side in {"left", "right"}:
        bound = west if side == "left" else east
        den = lon2 - lon1
        t = 0.0 if abs(den) < 1e-15 else (bound - lon1) / den
        t = min(1.0, max(0.0, t))
        return (bound, lat1 + t * (lat2 - lat1), None)
    bound = south if side == "bottom" else north
    den = lat2 - lat1
    t = 0.0 if abs(den) < 1e-15 else (bound - lat1) / den
    t = min(1.0, max(0.0, t))
    return (lon1 + t * (lon2 - lon1), bound, None)


def _clip_side(points, side, box):
    parts = []
    current = []
    for index, point in enumerate(points):
        now_in = _inside(point[0], point[1], side, box)
        if index == 0:
            if now_in:
                current.append(point)
            continue
        previous = points[index - 1]
        prev_in = _inside(previous[0], previous[1], side, box)
        if prev_in and now_in:
            current.append(point)
        elif prev_in and not now_in:
            current.append(_cross(previous, point, side, box))
            if len(current) >= 2:
                parts.append(current)
            current = []
        elif (not prev_in) and now_in:
            current = [_cross(previous, point, side, box), point]
    if len(current) >= 2:
        parts.append(current)
    return parts


def clip_polyline(points, box):
    parts = [points]
    for side in ("left", "right", "bottom", "top"):
        clipped = []
        for part in parts:
            clipped.extend(_clip_side(part, side, box))
        parts = clipped
    return parts


def build_network(document, bbox):
    box = (bbox["west"], bbox["south"], bbox["east"], bbox["north"])
    lat0 = (bbox["south"] + bbox["north"]) / 2.0
    lon0 = (bbox["west"] + bbox["east"]) / 2.0
    m_per_deg_lat = 111132.92
    m_per_deg_lon = 111412.84 * math.cos(math.radians(lat0))

    def project(lon, lat):
        return ((lon - lon0) * m_per_deg_lon, (lat - lat0) * m_per_deg_lat)

    def unproject(x, y):
        return (lon0 + x / m_per_deg_lon, lat0 + y / m_per_deg_lat)

    nodes = {
        element["id"]: element
        for element in document["elements"]
        if element.get("type") == "node"
    }
    id_map = {}
    xy = []
    edges = []
    raw_segments = []
    kept = 0
    dropped = 0

    def add_node(lon, lat, osm_id):
        if osm_id is not None and osm_id in id_map:
            return id_map[osm_id]
        xy.append(project(lon, lat))
        index = len(xy) - 1
        if osm_id is not None:
            id_map[osm_id] = index
        return index

    for way in document["elements"]:
        if way.get("type") != "way":
            continue
        tags = way.get("tags") or {}
        if not allowed(tags):
            dropped += 1
            continue
        chain = []
        pieces = []
        for node_id in way.get("nodes", []):
            node = nodes.get(node_id)
            if node is None:
                if len(chain) >= 2:
                    pieces.append(chain)
                chain = []
                continue
            chain.append((float(node["lon"]), float(node["lat"]), node_id))
        if len(chain) >= 2:
            pieces.append(chain)
        for piece in pieces:
            for left, right in zip(piece, piece[1:]):
                ax, ay = project(left[0], left[1])
                bx, by = project(right[0], right[1])
                if math.hypot(bx - ax, by - ay) >= 0.05:
                    raw_segments.append((ax, ay, bx, by))
        highway = tags["highway"]
        name = tags.get("name") or tags.get("ref") or ""
        v0 = speed_mps(tags, highway)
        dirs = directions(tags)
        created = False
        for part_index, piece in enumerate(pieces):
            for clipped_index, clipped in enumerate(clip_polyline(piece, box)):
                sequences = []
                if "f" in dirs:
                    sequences.append(("f", clipped))
                if "b" in dirs:
                    sequences.append(("b", list(reversed(clipped))))
                for label, sequence in sequences:
                    ids = [add_node(lon, lat, osm_id) for lon, lat, osm_id in sequence]
                    segment_index = 0
                    for start, end in zip(ids, ids[1:]):
                        if start == end:
                            continue
                        ax, ay = xy[start]
                        bx, by = xy[end]
                        length = math.hypot(bx - ax, by - ay)
                        if length < 0.8:
                            continue
                        edges.append(Edge(
                            index=len(edges),
                            id="%s:%s:%s:%s:%s" % (way["id"], part_index, clipped_index, segment_index, label),
                            way_id=int(way["id"]),
                            name=name,
                            highway=highway,
                            v0=v0,
                            ax=ax,
                            ay=ay,
                            bx=bx,
                            by=by,
                            length=length,
                            start=start,
                            end=end,
                            heading=((bx - ax) / length, (by - ay) / length),
                        ))
                        segment_index += 1
                        created = True
        if created:
            kept += 1
        else:
            dropped += 1

    outgoing = [[] for _ in xy]
    for edge in edges:
        outgoing[edge.start].append(edge.index)
    for options in outgoing:
        options.sort()
    stats = {"ways_kept": kept, "ways_dropped": dropped, "raw_segments": len(raw_segments)}
    return edges, outgoing, unproject, raw_segments, stats

def pick_next(edge, edges, outgoing, vehicle_id):
    options = outgoing[edge.end]

    def is_reverse(index):
        other = edges[index]
        return other.start == edge.end and other.end == edge.start

    forward = [index for index in options if not is_reverse(index)]
    choices = forward or [index for index in options if is_reverse(index)]
    if not choices:
        return None

    def alignment(index):
        other = edges[index]
        return edge.heading[0] * other.heading[0] + edge.heading[1] * other.heading[1]

    choices.sort(key=lambda index: (-alignment(index), index))
    best = alignment(choices[0])
    close = [index for index in choices if best - alignment(index) <= 0.2]
    return close[vehicle_id % len(close)]


def point_on(edge, distance):
    if edge.length <= 0:
        return (edge.ax, edge.ay)
    t = min(1.0, max(0.0, distance / edge.length))
    return (edge.ax + t * (edge.bx - edge.ax), edge.ay + t * (edge.by - edge.ay))


def idm_acceleration(speed, desired, gap, leader_speed, free):
    """IDM acceleration: a * (1 - (v/v0)^delta - (s*/s)^2)."""
    closing = 0.0 if free else speed - leader_speed
    gap = 1000.0 if free else max(gap, 0.1)
    desired = max(desired, 0.5)
    desired_gap = MIN_GAP + max(
        0.0,
        speed * TIME_HEADWAY + speed * closing / (2.0 * math.sqrt(A * B)),
    )
    return A * (1.0 - (speed / desired) ** DELTA - (desired_gap / gap) ** 2)


def look_ahead(vehicle, buckets, edges, outgoing):
    ahead = [other for other in buckets[vehicle.edge] if other.s > vehicle.s + 0.2]
    if ahead:
        leader = min(ahead, key=lambda other: other.s)
        return leader.s - vehicle.s - VEHICLE_LENGTH, leader.v, False
    walked = edges[vehicle.edge].length - vehicle.s
    seen = {vehicle.edge}
    current = vehicle.edge
    while walked < LOOKAHEAD and len(seen) < 48:
        nxt = pick_next(edges[current], edges, outgoing, vehicle.id)
        if nxt is None:
            return walked, 0.0, False
        if nxt in seen:
            return 1000.0, vehicle.v, True
        occupants = buckets[nxt]
        if occupants:
            leader = min(occupants, key=lambda other: other.s)
            return walked + leader.s - VEHICLE_LENGTH, leader.v, False
        seen.add(nxt)
        walked += edges[nxt].length
        current = nxt
    return 1000.0, vehicle.v, True


def advance(vehicle, distance, edges, outgoing):
    remaining = max(0.0, distance)
    for _ in range(24):
        if remaining <= 1e-8:
            return
        edge = edges[vehicle.edge]
        room = max(0.0, edge.length - vehicle.s)
        if remaining <= room:
            vehicle.s += remaining
            vehicle.travel += remaining
            return
        vehicle.travel += room
        remaining -= room
        vehicle.s = edge.length
        nxt = pick_next(edge, edges, outgoing, vehicle.id)
        if nxt is None:
            vehicle.v = 0.0
            return
        vehicle.edge = nxt
        vehicle.s = 0.0


def separate(vehicles, edges):
    buckets = [[] for _ in edges]
    for vehicle in vehicles:
        vehicle.s = min(max(vehicle.s, 0.0), edges[vehicle.edge].length)
        buckets[vehicle.edge].append(vehicle)
    for group in buckets:
        group.sort(key=lambda vehicle: vehicle.s, reverse=True)
        for leader, follower in zip(group, group[1:]):
            limit = leader.s - VEHICLE_LENGTH - 0.5
            if follower.s > limit:
                follower.s = max(0.0, limit)
                follower.v = min(follower.v, leader.v)


def spawn(edges):
    pool = [edge for edge in edges if edge.length >= MIN_SPAWN_LENGTH and edge.highway != "service"]
    if len(pool) < 8:
        pool = [edge for edge in edges if edge.length >= 10.0 and edge.highway != "service"]
    pool.sort(key=lambda edge: (-edge.length, edge.id))
    vehicles = []
    for edge in pool:
        if len(vehicles) >= MAX_VEHICLES:
            break
        distance = min(max(edge.length * 0.22, 3.0), edge.length - 3.0)
        vehicles.append(Vehicle(
            id=len(vehicles),
            edge=edge.index,
            s=distance,
            v=min(4.0, edge.v0 * 0.5),
        ))
    return vehicles


def locate(vehicle, edges, unproject):
    x, y = point_on(edges[vehicle.edge], vehicle.s)
    lon, lat = unproject(x, y)
    return x, y, lon, lat


def segment_distance(px, py, ax, ay, bx, by):
    dx = bx - ax
    dy = by - ay
    length2 = dx * dx + dy * dy
    if length2 <= 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def distance_to_network(x, y, segments):
    best = 1e9
    for ax, ay, bx, by in segments:
        dist = segment_distance(x, y, ax, ay, bx, by)
        if dist < best:
            best = dist
    return best

def simulate(edges, outgoing, unproject):
    vehicles = spawn(edges)
    if not vehicles:
        raise SystemExit("Inga fordon kunde placeras pa vagnatet")
    tracks = {vehicle.id: [] for vehicle in vehicles}

    def remember(t_s):
        for vehicle in vehicles:
            x, y, lon, lat = locate(vehicle, edges, unproject)
            offset = math.hypot(x - vehicle.x0, y - vehicle.y0)
            if t_s == 0.0:
                vehicle.x0 = x
                vehicle.y0 = y
                vehicle.start_lon = lon
                vehicle.start_lat = lat
                offset = 0.0
            vehicle.max_offset = max(vehicle.max_offset, offset)
            tracks[vehicle.id].append({
                "t_s": t_s,
                "lat": round(lat, 7),
                "lon": round(lon, 7),
                "east_m": round(x, 2),
                "north_m": round(y, 2),
                "speed_mps": round(vehicle.v, 3),
                "edge_id": edges[vehicle.edge].id,
            })

    remember(0.0)
    steps = int(round(SIM_TIME / DT))
    sample_every = int(round(15.0 / DT))
    for step in range(1, steps + 1):
        buckets = [[] for _ in edges]
        for vehicle in vehicles:
            buckets[vehicle.edge].append(vehicle)
        accels = []
        for vehicle in vehicles:
            gap, leader_speed, free = look_ahead(vehicle, buckets, edges, outgoing)
            accels.append(idm_acceleration(
                vehicle.v, edges[vehicle.edge].v0, gap, leader_speed, free
            ))
        for vehicle, accel in zip(vehicles, accels):
            desired = edges[vehicle.edge].v0
            vehicle.v = min(desired, max(0.0, vehicle.v + accel * DT))
            advance(vehicle, vehicle.v * DT, edges, outgoing)
        separate(vehicles, edges)
        if step % sample_every == 0:
            remember(round(step * DT, 1))
    return vehicles, tracks


def median(values):
    ordered = sorted(values)
    if not ordered:
        return 0.0
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def main():
    started = time.perf_counter()
    bbox = load_bbox()
    with ROADS_PATH.open(encoding="utf-8") as handle:
        document = json.load(handle)
    meta_bbox = (document.get("metadata") or {}).get("bbox") or {}
    for key in ("west", "south", "east", "north"):
        if key in meta_bbox and abs(float(meta_bbox[key]) - bbox[key]) > 1e-9:
            raise SystemExit("bbox i vagfilen skiljer sig fran testytan (%s)" % key)

    edges, outgoing, unproject, raw_segments, stats = build_network(document, bbox)
    if not edges or not raw_segments:
        raise SystemExit("Vagnatet ar tomt efter filtrering")
    vehicles, tracks = simulate(edges, outgoing, unproject)

    lat0 = (bbox["south"] + bbox["north"]) / 2.0
    lon0 = (bbox["west"] + bbox["east"]) / 2.0
    m_lat = 111132.92
    m_lon = 111412.84 * math.cos(math.radians(lat0))

    records = []
    road_errors = []
    for vehicle in vehicles:
        x, y, lon, lat = locate(vehicle, edges, unproject)
        offset = math.hypot(x - vehicle.x0, y - vehicle.y0)
        vehicle.max_offset = max(vehicle.max_offset, offset)
        road_errors.append(distance_to_network(x, y, raw_segments))
        own = edges[vehicle.edge]
        road_errors.append(segment_distance(x, y, own.ax, own.ay, own.bx, own.by))
        outside = (
            lon < bbox["west"] - 1e-6 or lon > bbox["east"] + 1e-6
            or lat < bbox["south"] - 1e-6 or lat > bbox["north"] + 1e-6
        )
        records.append({
            "id": vehicle.id,
            "lat": round(lat, 7),
            "lon": round(lon, 7),
            "east_m": round(x, 2),
            "north_m": round(y, 2),
            "start_lat": round(vehicle.start_lat, 7),
            "start_lon": round(vehicle.start_lon, 7),
            "displacement_m": round(offset, 2),
            "max_offset_m": round(vehicle.max_offset, 2),
            "travel_m": round(vehicle.travel, 2),
            "speed_mps": round(vehicle.v, 3),
            "s_m": round(vehicle.s, 2),
            "edge_id": own.id,
            "edge_length_m": round(own.length, 2),
            "way_id": own.way_id,
            "highway": own.highway,
            "name": own.name,
            "outside_bbox": outside,
        })

    for vehicle in vehicles:
        for sample in tracks[vehicle.id]:
            sx = (sample["lon"] - lon0) * m_lon
            sy = (sample["lat"] - lat0) * m_lat
            road_errors.append(distance_to_network(sx, sy, raw_segments))

    travels = [vehicle.travel for vehicle in vehicles]
    offsets = [vehicle.max_offset for vehicle in vehicles]
    moved = sum(1 for value in offsets if value >= 5.0)
    max_road = max(road_errors) if road_errors else 1e9
    finite = all(
        math.isfinite(vehicle.s) and math.isfinite(vehicle.v) and math.isfinite(vehicle.travel)
        for vehicle in vehicles
    )
    problems = []
    if not records:
        problems.append("snapshot saknar fordon")
    if not finite:
        problems.append("icke-finita fordonsvarden")
    if moved < max(1, math.ceil(0.6 * len(records))):
        problems.append("for fa fordon flyttade sig minst 5 m (%s/%s)" % (moved, len(records)))
    if median(travels) < 10.0:
        problems.append("median korsstracka ar bara %.1f m" % median(travels))
    if max_road > 0.05:
        problems.append("fordon utanfor hamtade vagar, max %.4f m" % max_road)
    if any(record["outside_bbox"] for record in records):
        problems.append("minst ett fordon hamnade utanfor bbox")

    snapshot = {
        "area_id": AREA,
        "bbox": bbox,
        "frame": {
            "origin": "bbox-center",
            "east_axis": "east_m",
            "north_axis": "north_m",
            "note": "Meters from the bbox center, same local frame as the isometric camera.",
        },
        "roads_file": str(ROADS_PATH),
        "model": {
            "name": "idm",
            "a_mps2": A,
            "b_mps2": B,
            "time_headway_s": TIME_HEADWAY,
            "min_gap_m": MIN_GAP,
            "delta": DELTA,
            "vehicle_length_m": VEHICLE_LENGTH,
            "dt_s": DT,
            "sim_time_s": SIM_TIME,
        },
        "network": {
            "ways_kept": stats["ways_kept"],
            "ways_dropped": stats["ways_dropped"],
            "directed_edges": len(edges),
            "raw_segments": stats["raw_segments"],
        },
        "vehicle_count": len(records),
        "vehicles": records,
        "tracks": [
            {"id": vehicle_id, "points": points}
            for vehicle_id, points in sorted(tracks.items())
        ],
        "verification": {
            "moved_at_least_5m": moved,
            "median_travel_m": round(median(travels), 2),
            "median_max_offset_m": round(median(offsets), 2),
            "max_travel_m": round(max(travels), 2) if travels else 0,
            "max_distance_to_road_m": max_road,
            "non_empty": bool(records),
            "passed": not problems,
            "problems": problems,
        },
    }
    OUT_PATH.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")

    elapsed = time.perf_counter() - started
    print("python: %s" % sys.executable)
    print(
        "vagar kvar: %s  bortsorterade: %s  kanter: %s  osm-segment: %s"
        % (stats["ways_kept"], stats["ways_dropped"], len(edges), stats["raw_segments"])
    )
    print("fordon: %s" % len(records))
    print("simulerad tid: %.0f s  dt: %s s  vaggtid: %.2f s" % (SIM_TIME, DT, elapsed))
    print("median korsstracka: %.1f m" % median(travels))
    print("median storsta avstand fran start: %.1f m" % median(offsets))
    print("fordon som flyttade sig >= 5 m: %s/%s" % (moved, len(records)))
    print("max avstand till hamtad vag: %.6f m" % max_road)
    print("snapshot: %s" % OUT_PATH)
    for record in records[:6]:
        label = record["name"] or record["highway"]
        print(
            "  bil %s: %s (%.5f,%.5f) -> (%.5f,%.5f) flytt %s m, kord %s m, fart %s m/s"
            % (
                record["id"], label,
                record["start_lat"], record["start_lon"],
                record["lat"], record["lon"],
                record["displacement_m"], record["travel_m"], record["speed_mps"],
            )
        )
    if problems:
        for problem in problems:
            print("FEL: %s" % problem)
        raise SystemExit(1)
    print("OK")


if __name__ == "__main__":
    main()