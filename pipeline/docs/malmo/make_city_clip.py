"""Write the outline of Malmö city as GeoJSON: renderer/boundary/malmo/malmo-stad-klipp.json.

usage: python docs/malmo/make_city_clip.py

The outline was drawn by eye on the overview of the rendered shots (docs/malmo/oversikt-fargbild.jpg, shown
2000 px wide; docs/malmo/stadskontur-forslag-1.jpg has it in red): the city inside Yttre ringvägen with the
harbour, Västra hamnen, Limhamn and Hyllie, and a strip of sea 300 to 600 m wide along the coast. Gustaf on
13 Nov: the city, not all the sea around it. scripts/make_shot_list.py and scripts/make_edge_fade.py cut the
municipality to this outline ("clip" in make_shot_list.CITIES).

The picture's pixels are turned into latitude and longitude on the grid's own plane (heading 0: X is metres
east, Y is (north + height) / sqrt 2, ground taken at 45 m), and checked by projecting them back.
"""
import json
import math
import os
import sys

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import make_shot_list as shots  # noqa: E402

ORIGIN = shots.CITIES["malmo-grid-north"]["origin"]
# the overview: 36 canvas px per picture px of the 2048 px file, shown 2000 px wide; canvas of the first
# shot list (columns -16.., top row 12): top-left corner at X = -16 * 512 m, Y = 13 * 512 m
SHOWN = 2000.0
FILE_WIDTH = 2048.0
CANVAS_PER_PX = 36.0
X_METERS, Y_METERS = -16 * 512.0, 13 * 512.0
OUTLINE = [(95, 1075), (95, 1020), (170, 940), (250, 880), (300, 790), (440, 730), (590, 680), (660, 600), (740, 500), (790, 420), (850, 385),
           (1100, 370), (1340, 375), (1420, 440), (1480, 520), (1500, 600), (1700, 600), (1720, 800), (1700, 960), (1620, 1060), (1500, 1150),
           (1320, 1250), (1120, 1235), (900, 1225), (600, 1175), (300, 1085), (150, 1085)]


def to_lat_lon(px, py):
    canvas_x = px * FILE_WIDTH / SHOWN * CANVAS_PER_PX
    canvas_y = py * FILE_WIDTH / SHOWN * CANVAS_PER_PX
    east = X_METERS + canvas_x * 0.25
    north = (Y_METERS - canvas_y * 0.25) * math.sqrt(2) - shots.GROUND_HEIGHT
    lat0 = math.radians(ORIGIN[0])
    a, e2 = shots.A, shots.E2
    meridian = a * (1 - e2) / (1 - e2 * math.sin(lat0) ** 2) ** 1.5
    normal = a / math.sqrt(1 - e2 * math.sin(lat0) ** 2)
    lat = ORIGIN[0] + math.degrees(north / meridian)
    lon = ORIGIN[1] + math.degrees(east / (normal * math.cos(math.radians(lat))))
    return lat, lon


def main():
    to_plane = shots.projector(0.0, ORIGIN)
    ring, worst = [], 0.0
    for px, py in OUTLINE:
        lat, lon = to_lat_lon(px, py)
        x, y = to_plane(lat, lon)
        back_x = (x - X_METERS) / 0.25 / CANVAS_PER_PX * SHOWN / FILE_WIDTH
        back_y = (Y_METERS - y) / 0.25 / CANVAS_PER_PX * SHOWN / FILE_WIDTH
        worst = max(worst, math.hypot(back_x - px, back_y - py))
        ring.append([round(lon, 6), round(lat, 6)])
    ring.append(ring[0])
    out = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"name": "Malmö stad, klipp", "source": "drawn by eye on the rendered shots, 13 Nov"}, "geometry": {"type": "Polygon", "coordinates": [ring]}}]}
    path = os.path.join(ROOT, "renderer", "boundary", "malmo", "malmo-stad-klipp.json")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(out, handle)
    lons = [p[0] for p in ring]
    lats = [p[1] for p in ring]
    print(f"wrote {path}: {len(ring) - 1} points, lon {min(lons):.4f} to {max(lons):.4f}, lat {min(lats):.4f} to {max(lats):.4f}; projected back, the worst point is {worst:.2f} picture px off (one picture px is 9.2 m)")


if __name__ == "__main__":
    main()
