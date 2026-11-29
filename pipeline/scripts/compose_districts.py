"""Place Gamla Stan, Södermalm and Norrmalm on one orthographic canvas.

The camera matches the shared render: heading 45, pitch -45, 0.25 m/pixel,
padding 1.06, volume height 90 m. Color renders are the default. --redraw
uses the full-stitch PNGs instead. This file does not download tiles.
"""

from __future__ import annotations

import argparse
import json
import math
import os
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DISTRICTS = ("gamla-stan", "sodermalm", "norrmalm")
PADDING = 1.06
VOLUME_HEIGHT = 90.0
LOOK_HEIGHT = VOLUME_HEIGHT / 2
RANGE = 4000.0
HEADING = 45.0
PITCH = -45.0


def meters_per_degree(lat_deg: float) -> tuple[float, float]:
    lat = math.radians(lat_deg)
    east = 111412.84 * math.cos(lat) - 93.5 * math.cos(3 * lat)
    north = 111132.95 - 559.82 * math.cos(2 * lat) + 1.175 * math.cos(4 * lat)
    return east, north


def look_offset() -> tuple[float, float, float]:
    heading = math.radians(HEADING)
    pitch = math.radians(PITCH)
    cos_pitch = math.cos(pitch)
    east = math.sin(heading) * cos_pitch
    north = math.cos(heading) * cos_pitch
    up = math.sin(pitch)
    length = math.hypot(east, north, up)
    return -east / length * RANGE, -north / length * RANGE, -up / length * RANGE


def view_basis():
    eye_e, eye_n, eye_u = look_offset()
    z_len = math.hypot(eye_e, eye_u, -eye_n)
    z_e, z_u, z_th = eye_e / z_len, eye_u / z_len, -eye_n / z_len
    c_len = math.hypot(z_th, -z_e)
    x_e, x_u, x_th = z_th / c_len, 0.0, -z_e / c_len
    y_e = z_u * x_th - z_th * x_u
    y_u = z_th * x_e - z_e * x_th
    y_th = z_e * x_u - z_u * x_e
    return (eye_e, eye_n, eye_u), (x_e, x_u, x_th), (y_e, y_u, y_th)


EYE, AXIS_X, AXIS_Y = view_basis()


def view(east: float, north: float, up: float) -> tuple[float, float]:
    de = east - EYE[0]
    du = (up - LOOK_HEIGHT) - EYE[2]
    dth = -north - (-EYE[1])
    vx = AXIS_X[0] * de + AXIS_X[1] * du + AXIS_X[2] * dth
    vy = AXIS_Y[0] * de + AXIS_Y[1] * du + AXIS_Y[2] * dth
    return vx, vy


def iround(value: float) -> int:
    return int(math.floor(value + 0.5))


def load_area(district_id: str) -> dict:
    path = os.path.join(ROOT, "renderer", "test_area", district_id + ".json")
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def frame_for(area: dict, ref_lat: float, ref_lon: float, ref_scale: tuple[float, float]) -> dict:
    bbox = area["bbox"]
    lat = ((bbox["south"] + bbox["north"]) / 2) * math.pi / 180
    east_m = (bbox["east"] - bbox["west"]) * (111412.84 * math.cos(lat) - 93.5 * math.cos(3 * lat))
    north_m = (bbox["north"] - bbox["south"]) * (
        111132.95 - 559.82 * math.cos(2 * lat) + 1.175 * math.cos(4 * lat)
    )
    half_east = east_m / 2
    half_north = north_m / 2
    min_x = min_y = math.inf
    max_x = max_y = -math.inf
    for east in (-half_east, half_east):
        for north in (-half_north, half_north):
            for up in (0.0, VOLUME_HEIGHT):
                vx, vy = view(east, north, up)
                min_x, max_x = min(min_x, vx), max(max_x, vx)
                min_y, max_y = min(min_y, vy), max(max_y, vy)
    center_x = (min_x + max_x) / 2
    center_y = (min_y + max_y) / 2
    half_w = ((max_x - min_x) / 2) * PADDING
    half_h = ((max_y - min_y) / 2) * PADDING
    meters_per_pixel = float(area["screenMetersPerPixel"])
    width = max(2, math.ceil((half_w * 2) / meters_per_pixel))
    height = max(2, math.ceil((half_h * 2) / meters_per_pixel))
    if width % 2:
        width += 1
    if height % 2:
        height += 1
    left = center_x - half_w
    right = center_x + half_w
    top = center_y + half_h
    bottom = center_y - half_h
    center_lat = (bbox["south"] + bbox["north"]) / 2
    center_lon = (bbox["west"] + bbox["east"]) / 2
    center_east = (center_lon - ref_lon) * ref_scale[0]
    center_north = (center_lat - ref_lat) * ref_scale[1]
    shift = view(center_east, center_north, 0.0)
    zero = view(0.0, 0.0, 0.0)
    dx = shift[0] - zero[0]
    dy = shift[1] - zero[1]
    return {
        "id": area["id"],
        "width": width,
        "height": height,
        "left": left + dx,
        "right": right + dx,
        "top": top + dy,
        "bottom": bottom + dy,
        "meters_per_pixel": meters_per_pixel,
    }


def layout(areas: list[dict]) -> tuple[int, int, list[dict]]:
    gamla = next(area for area in areas if area["id"] == "gamla-stan")
    ref_lat = (gamla["bbox"]["south"] + gamla["bbox"]["north"]) / 2
    ref_lon = (gamla["bbox"]["west"] + gamla["bbox"]["east"]) / 2
    frames = [frame_for(area, ref_lat, ref_lon, meters_per_degree(ref_lat)) for area in areas]
    min_left = min(frame["left"] for frame in frames)
    max_top = max(frame["top"] for frame in frames)
    placed = []
    for frame in frames:
        placed.append(
            {
                **frame,
                "x": iround((frame["left"] - min_left) / frame["meters_per_pixel"]),
                "y": iround((max_top - frame["top"]) / frame["meters_per_pixel"]),
            }
        )
    canvas_w = max(item["x"] + item["width"] for item in placed)
    canvas_h = max(item["y"] + item["height"] for item in placed)
    return canvas_w, canvas_h, placed


def input_path(district_id: str, redraw: bool) -> str:
    if redraw:
        return os.path.join(ROOT, "diffusion", "out", district_id + "-full-stitch.png")
    return os.path.join(ROOT, "renderer", "output", district_id + "-color.png")


def compose(redraw: bool, output: str) -> tuple[int, int, list[dict]]:
    areas = [load_area(district_id) for district_id in DISTRICTS]
    canvas_w, canvas_h, placed = layout(areas)
    canvas = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    for item in placed:
        source = input_path(item["id"], redraw)
        image = Image.open(source).convert("RGBA")
        if image.size != (item["width"], item["height"]):
            image = image.resize((item["width"], item["height"]), Image.Resampling.LANCZOS)
        canvas.paste(image, (item["x"], item["y"]), image)
    os.makedirs(os.path.dirname(output), exist_ok=True)
    canvas.save(output)
    return canvas_w, canvas_h, placed


def main() -> None:
    parser = argparse.ArgumentParser(description="Compose the three district renders.")
    parser.add_argument(
        "--redraw",
        action="store_true",
        help="Use diffusion/out/<id>-full-stitch.png instead of the color renders.",
    )
    parser.add_argument(
        "--output",
        default=os.path.join(ROOT, "diffusion", "out", "inner-city.png"),
        help="Output canvas. Default: diffusion/out/inner-city.png",
    )
    args = parser.parse_args()
    canvas_w, canvas_h, placed = compose(args.redraw, args.output)
    print(f"{canvas_w}x{canvas_h} {args.output}")
    for item in placed:
        print(f"{item['id']} {item['x']},{item['y']} {item['width']}x{item['height']}")


if __name__ == "__main__":
    main()
