"""Fetch the place names the viewer's search uses and write viewer/places.json.

usage: python scripts/fetch_places.py              Stockholm, writes viewer/places.json (as before)
       python scripts/fetch_places.py goteborg     Gothenburg, writes viewer/places-goteborg.json
       python scripts/fetch_places.py malmo        Malmö, writes viewer/places-malmo.json

For Gothenburg (added 13 Nov) the districts come from the municipality's area (relation 935611) and
the landmarks are looked up by name in OpenStreetMap's Nominatim, one request a second; a landmark
that is not found inside the municipality's box is left out and printed.

Districts come from OpenStreetMap (place = town, village, suburb, quarter or neighbourhood inside
the mapped municipalities: Stockholm, relation 398021, Solna, 398040, Sundbyberg, 398039, and
Nacka, 398038).
A short list of landmarks is added by hand. Standard library only.
The data is (c) OpenStreetMap contributors, ODbL.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "viewer", "places.json")
QUERY = """
[out:json][timeout:90];
(area(3600398021); area(3600398040); area(3600398039); area(3600398038);)->.a;
node["place"~"^(town|village|suburb|quarter|neighbourhood)$"]["name"](area.a);
out body;
"""
# name, latitude, longitude
LANDMARKS = [
    ("Stadshuset", 59.3275, 18.0543),
    ("Kungliga slottet", 59.3268, 18.0717),
    ("Centralstationen", 59.3300, 18.0582),
    ("Sergels torg", 59.3326, 18.0649),
    ("Slussen", 59.3195, 18.0722),
    ("Vasamuseet", 59.3280, 18.0914),
    ("Skansen", 59.3270, 18.1037),
    ("Gröna Lund", 59.3233, 18.0964),
    ("Kaknästornet", 59.3350, 18.1267),
    ("Stockholms stadion", 59.3453, 18.0789),
    ("KTH", 59.3498, 18.0707),
    ("Stockholms universitet", 59.3650, 18.0580),
    ("Avicii Arena (Globen)", 59.2936, 18.0832),
    ("Tele2 Arena", 59.2908, 18.0850),
    ("Hammarbybacken", 59.3007, 18.1099),
    ("Skogskyrkogården", 59.2756, 18.1010),
    ("Bromma flygplats", 59.3544, 17.9417),
    ("Kista Science Tower", 59.4021, 17.9474),
    ("Västerbron", 59.3243, 18.0270),
    ("Flatenbadet", 59.2527, 18.1605),
]


GOTEBORG_QUERY = QUERY.replace("(area(3600398021); area(3600398040); area(3600398039); area(3600398038);)->.a;", "area(3600935611)->.a;")
GOTEBORG_BOX = (11.70, 57.50, 12.25, 57.87)  # west, south, east, north: the part of the municipality that is drawn
# the name shown, and what is asked of Nominatim
GOTEBORG_LANDMARKS = [
    ("Centralstationen", "Göteborgs centralstation"),
    ("Gustaf Adolfs torg", "Gustaf Adolfs torg, Göteborg"),
    ("Götaplatsen", "Götaplatsen, Göteborg"),
    ("Liseberg", "Liseberg, Göteborg"),
    ("Ullevi", "Ullevi, Göteborg"),
    ("Scandinavium", "Scandinavium, Göteborg"),
    ("Universeum", "Universeum, Göteborg"),
    ("Göteborgsoperan", "Göteborgsoperan"),
    ("Feskekôrka", "Feskekôrka, Göteborg"),
    ("Skansen Kronan", "Skansen Kronan, Göteborg"),
    ("Järntorget", "Järntorget, Göteborg"),
    ("Masthuggskyrkan", "Masthuggskyrkan, Göteborg"),
    ("Slottsskogen", "Slottsskogen, Göteborg"),
    ("Botaniska trädgården", "Göteborgs botaniska trädgård"),
    ("Älvsborgsbron", "Älvsborgsbron, Göteborg"),
    ("Hisingsbron", "Hisingsbron, Göteborg"),
    ("Röda sten", "Röda sten, Göteborg"),
    ("Nya Älvsborg", "Nya Älvsborg, Göteborg"),
    ("Lindholmen Science Park", "Lindholmen Science Park, Göteborg"),
    ("Chalmers", "Chalmers tekniska högskola, Göteborg"),
    ("Sahlgrenska", "Sahlgrenska universitetssjukhuset, Göteborg"),
    ("Saltholmen", "Saltholmen, Göteborg"),
    ("Delsjön", "Stora Delsjön, Göteborg"),
]


# Malmö is asked for by a box, not by the municipality's area: the area query went unanswered by all three
# servers on 13 Nov. The answer is then cut to the city's outline (the map is the city, not the municipality).
MALMO_QUERY = """
[out:json][timeout:60];
nwr["place"~"^(town|village|suburb|quarter|neighbourhood)$"]["name"](55.52,12.88,55.65,13.12);
out center;
"""
MALMO_CLIP = os.path.join(ROOT, "renderer", "boundary", "malmo", "malmo-stad-klipp.json")
MALMO_BOX = (12.88, 55.48, 13.16, 55.68)
MALMO_LANDMARKS = [
    ("Centralstationen", "Malmö centralstation"),
    ("Stortorget", "Stortorget, Malmö"),
    ("Lilla torg", "Lilla torg, Malmö"),
    ("Gustav Adolfs torg", "Gustav Adolfs torg, Malmö"),
    ("Turning Torso", "Turning Torso, Malmö"),
    ("Malmöhus slott", "Malmöhus slott"),
    ("Malmö Live", "Malmö Live"),
    ("Triangeln", "Triangeln station, Malmö"),
    ("Möllevångstorget", "Möllevångstorget, Malmö"),
    ("Folkets park", "Folkets park, Malmö"),
    ("Pildammsparken", "Pildammsparken, Malmö"),
    ("Kungsparken", "Kungsparken, Malmö"),
    ("Ribersborgs kallbadhus", "Ribersborgs kallbadhus"),
    ("Stadion", "Eleda Stadion, Malmö"),
    ("Malmö Arena", "Malmö Arena"),
    ("Emporia", "Emporia, Malmö"),
    ("Hyllie station", "Hyllie station"),
    ("Värnhemstorget", "Värnhemstorget, Malmö"),
    ("Limhamns småbåtshamn", "Limhamns småbåtshamn"),
    ("Öresundsbron", "Lernacken, Malmö"),
    ("Sibbarp", "Sibbarps kallbadhus, Malmö"),
]
# city: (output file, Overpass query, box for Nominatim, landmarks to look up)
OTHER_CITIES = {
    "goteborg": ("places-goteborg.json", None, None, None),
    "malmo": ("places-malmo.json", MALMO_QUERY, MALMO_BOX, MALMO_LANDMARKS),
}


def look_up(name, query, box):
    """A landmark's position from Nominatim, or None when it is not found inside the box."""
    import time

    west, south, east, north = box
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": query, "format": "json", "limit": 1, "viewbox": f"{west},{north},{east},{south}", "bounded": 1}
    )
    time.sleep(1.1)
    request = urllib.request.Request(url, headers={"User-Agent": "pixelmap-viewer/0.1"})
    with urllib.request.urlopen(request, timeout=60) as response:
        found = json.loads(response.read().decode("utf-8"))
    if not found:
        print("not found:", name)
        return None
    return (name, round(float(found[0]["lat"]), 5), round(float(found[0]["lon"]), 5))


def main():
    global OUT
    import sys

    city = sys.argv[1] if len(sys.argv) > 1 else "stockholm"
    query, landmarks = QUERY, LANDMARKS
    if city in OTHER_CITIES:
        file_name, query, box, wanted = OTHER_CITIES[city]
        if city == "goteborg":
            query, box, wanted = GOTEBORG_QUERY, GOTEBORG_BOX, GOTEBORG_LANDMARKS
        OUT = os.path.join(ROOT, "viewer", file_name)
        landmarks = [found for found in (look_up(name, asked, box) for name, asked in wanted) if found]
    elif city != "stockholm":
        raise SystemExit("usage: fetch_places.py [stockholm | goteborg | malmo]")
    document = None
    # the first server sometimes answers 502 or 504; the others hold the same data
    for server in ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter", "https://overpass.private.coffee/api/interpreter"):
        request = urllib.request.Request(
            server,
            data=urllib.parse.urlencode({"data": query}).encode(),
            headers={"User-Agent": "pixelmap-viewer/0.1"},
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                document = json.loads(response.read().decode("utf-8"))
            break
        except Exception as error:  # try the next server
            print(f"{server}: {type(error).__name__} {str(error)[:80]}")
    if document is None:
        raise SystemExit("no Overpass server answered")
    if not document.get("elements"):
        # a server that ran out of time answers with an empty list and a remark; no file is written then
        raise SystemExit(f"the server gave no districts: {document.get('remark', 'no remark')}")
    inside = lambda lon, lat: True
    if city == "malmo":
        ring = json.load(open(MALMO_CLIP, encoding="utf-8"))["features"][0]["geometry"]["coordinates"][0]

        def inside(lon, lat):
            # even-odd rule against the outline
            hit = False
            for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
                if (y0 > lat) != (y1 > lat) and lon < x0 + (lat - y0) * (x1 - x0) / (y1 - y0):
                    hit = not hit
            return hit

        landmarks = [entry for entry in landmarks if inside(entry[2], entry[1])]
    places = {}
    for element in document.get("elements", []):
        # Malmö's districts are mostly drawn as areas: "out center" gives those a middle point
        element.update(element.get("center", {}))
        if "lat" not in element or not inside(element["lon"], element["lat"]):
            continue
        name = (element.get("tags") or {}).get("name")
        if not name or name.startswith("Brf "):  # a housing co-operative is not a district
            continue
        kind = element["tags"]["place"]
        # a suburb wins over a smaller place of the same name
        rank = {"town": -1, "village": 0, "suburb": 0, "quarter": 1, "neighbourhood": 2}[kind]
        key = name.casefold()  # "Gamla staden" and "Gamla Staden" are one place
        if key not in places or rank < places[key][0]:
            places[key] = (rank, {"name": name, "lat": round(element["lat"], 5), "lon": round(element["lon"], 5), "kind": "stadsdel"})
    out = [entry for _, entry in places.values()]
    for name, lat, lon in landmarks:
        out.append({"name": name, "lat": lat, "lon": lon, "kind": "plats"})
    out.sort(key=lambda entry: entry["name"].lower())
    with open(OUT, "w", encoding="utf-8", newline="\n") as handle:
        json.dump({"source": "OpenStreetMap contributors, ODbL", "places": out}, handle, ensure_ascii=False, indent=0)
    print(f"{len(out)} places written to {OUT}")


if __name__ == "__main__":
    main()
