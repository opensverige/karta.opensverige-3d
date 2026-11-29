"""The edit that gave viewer/index.html its city switch on 13 Nov (run once; kept as the record of what changed).

usage: python docs/goteborg/edit_viewer_cities.py
The page as it was is docs/goteborg/before-13nov/index.html. Every replacement must match exactly once.
"""
import os

ROOT = r"C:\Users\<user>\Documents\SimCIty-AIkarta"
p = os.path.join(ROOT, "viewer", "index.html")
s = open(p, encoding="utf-8").read()


def sub(old, new):
    global s
    if s.count(old) != 1:
        raise SystemExit(f"matches {s.count(old)} times: {old[:70]!r}")
    s = s.replace(old, new)


# --- styles: the two switches share one corner
sub(
    """    /* viewing direction, top right */
    .angle {
      position: fixed;
      z-index: 30;
      top: calc(var(--gap) + env(safe-area-inset-top));
      right: calc(var(--gap) + env(safe-area-inset-right));
      display: none;
      align-items: center;
      gap: 4px;
      padding: 4px;
    }
""",
    """    /* city and viewing direction, top right: two cards under each other */
    .switches {
      position: fixed;
      z-index: 30;
      top: calc(var(--gap) + env(safe-area-inset-top));
      right: calc(var(--gap) + env(safe-area-inset-right));
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      gap: 8px;
      pointer-events: none;
    }

    .switches > * { pointer-events: auto; }

    .angle {
      display: none;
      align-items: center;
      gap: 4px;
      padding: 4px;
    }
""",
)
sub(
    """      .angle {
        top: auto;
        right: auto;
        left: calc(var(--gap) + env(safe-area-inset-left));
        bottom: calc(var(--gap) + 62px + env(safe-area-inset-bottom));
      }
      .angle span { display: none; }""",
    """      .switches {
        top: auto;
        right: auto;
        left: calc(var(--gap) + env(safe-area-inset-left));
        bottom: calc(var(--gap) + 62px + env(safe-area-inset-bottom));
        flex-direction: column-reverse;
        align-items: flex-start;
      }
      .angle span { display: none; }""",
)

# --- markup
sub(
    """  <div class="card angle" id="angle" role="group" aria-label="Vinkel">
    <span>Vinkel</span>
  </div>
""",
    """  <div class="switches">
    <div class="card angle" id="town" role="group" aria-label="Stad">
      <span>Stad</span>
    </div>
    <div class="card angle" id="angle" role="group" aria-label="Vinkel">
      <span>Vinkel</span>
    </div>
  </div>
""",
)
sub("""      <h1>Stockholm</h1>""", """      <h1 id="city-name">Stockholm</h1>""")
sub(
    """    <p>Hela Stockholms kommun som en enda isometrisk pixelkarta, ungefär 300 km² i skalan <b>25 cm per pixel</b>.""",
    """    <p id="about">Hela Stockholms kommun som en enda isometrisk pixelkarta, ungefär 300 km² i skalan <b>25 cm per pixel</b>.""",
)

# --- script
sub(
    """      var GROUND_HEIGHT = 45; // metres above the ellipsoid, a usual street level in Stockholm
""",
    """      var GROUND_HEIGHT = 45; // metres above the ellipsoid, a usual street level in Stockholm
      // Several cities (since 13 Nov): maps.json may list "cities" ({id, label, places, quick, about}) and
      // give a map its "city", its own "origin" (a grid is flat around its origin, so every city has its
      // own) and "groundHeight". A map without them belongs to Stockholm and uses the file's origin.
      var DEFAULT_CITY = "stockholm";
      var cityNow = null;     // id of the city whose map is open
      var lastView = {};      // where each city was left, to come back to
      var aboutStockholm = "";
      function cityOf(map) { return map.city || DEFAULT_CITY; }
      function groundHeight() { return current && current.groundHeight != null ? current.groundHeight : GROUND_HEIGHT; }
      function cities() { return config.cities && config.cities.length ? config.cities : [{ id: DEFAULT_CITY, label: "Stockholm" }]; }
      function cityEntry(id) { return cities().filter(function (entry) { return entry.id === id; })[0] || { id: id, label: id }; }
      function mapsOf(id) { return config.maps.filter(function (entry) { return cityOf(entry) === id; }); }
""",
)
sub(
    """        var la = rad(config.origin.lat), lo = rad(config.origin.lon);""",
    """        var start = map.origin || config.origin;
        var la = rad(start.lat), lo = rad(start.lon);""",
)
sub(
    """        var origin = toEcef(config.origin.lat, config.origin.lon, 0);""",
    """        var origin = toEcef(start.lat, start.lon, 0);""",
)
sub(
    """        var ground = project.toGround(centre.x, centre.y, GROUND_HEIGHT);""",
    """        var ground = project.toGround(centre.x, centre.y, groundHeight());""",
)
sub(
    """        var pixel = project.toPixel(view.lat, view.lon, GROUND_HEIGHT);""",
    """        var pixel = project.toPixel(view.lat, view.lon, groundHeight());""",
)
sub(
    """        current = map;
        project = makeProjector(map);
        pending = view || null;
        removePin();
        places.forEach(function (place) {
          place.pixel = project.toPixel(place.lat, place.lon, GROUND_HEIGHT);
        });
        Array.prototype.forEach.call(document.querySelectorAll("#angle button"), function (button) {
          button.setAttribute("aria-pressed", String(button.dataset.map === map.id));
        });
""",
    """        // leaving a city: remember where it was looked at
        var before = current && viewer.world.getItemCount() ? getView() : null;
        if (before && cityNow) lastView[cityNow] = before;
        current = map;
        project = makeProjector(map);
        pending = view || null;
        removePin();
        var city = cityOf(map);
        places.forEach(function (place) {
          // a place of another city gets no position in this picture, so no name and no hit
          place.pixel = place.city === city ? project.toPixel(place.lat, place.lon, groundHeight()) : { x: -1, y: -1 };
        });
        if (city !== cityNow) showCity(city);
        var shown = 0;
        Array.prototype.forEach.call(document.querySelectorAll("#angle button"), function (button) {
          var mine = cityOf(config.maps.filter(function (entry) { return entry.id === button.dataset.map; })[0]) === city;
          button.style.display = mine ? "" : "none";
          shown += mine ? 1 : 0;
          button.setAttribute("aria-pressed", String(button.dataset.map === map.id));
        });
        $("angle").classList.toggle("shown", shown > 1);
""",
)
sub(
    """      viewer.addHandler("open-failed", function () {""",
    """      // Name, quick choices and the text about the map follow the city.
      function showCity(id) {
        cityNow = id;
        var entry = cityEntry(id);
        $("city-name").textContent = entry.label;
        document.title = entry.label + " – pixelkarta";
        $("map").setAttribute("aria-label", "Karta över " + entry.label);
        $("about").innerHTML = entry.about || aboutStockholm;
        Array.prototype.forEach.call(document.querySelectorAll("#town button"), function (button) {
          button.setAttribute("aria-pressed", String(button.dataset.city === id));
        });
        $("chips").textContent = "";
        (entry.quick || (id === DEFAULT_CITY ? QUICK : [])).forEach(function (name) {
          var place = places.filter(function (candidate) { return candidate.name === name && candidate.city === id; })[0];
          if (!place) return;
          var chip = document.createElement("button");
          chip.type = "button";
          chip.className = "chip";
          chip.textContent = name.replace(" (Globen)", "");
          chip.addEventListener("click", function () { goTo(place); });
          $("chips").appendChild(chip);
        });
        closeResults();
        searchEl.value = "";
      }

      viewer.addHandler("open-failed", function () {""",
)
sub(
    """        places.forEach(function (place) {
          var at = place.plain.indexOf(query);""",
    """        places.forEach(function (place) {
          if (place.city !== cityNow) return;
          var at = place.plain.indexOf(query);""",
)
# start-up
sub(
    """      Promise.all([json("maps.json"), json("places.json").catch(function () { return { places: [] }; })]).then(function (files) {
        config = files[0];
        // landmarks first, so they win the room when names collide
        places = files[1].places.slice().sort(function (a, b) {
          return (a.kind === "plats" ? 0 : 1) - (b.kind === "plats" ? 0 : 1);
        });
""",
    """      json("maps.json").then(function (loaded) {
        config = loaded;
        aboutStockholm = $("about").innerHTML;
        // places.json is Stockholm's; a city that names its own file in maps.json gets that one
        var sources = [{ city: DEFAULT_CITY, file: "places.json" }];
        cities().forEach(function (entry) {
          if (entry.places && mapsOf(entry.id).length) sources.push({ city: entry.id, file: entry.places });
        });
        return Promise.all(sources.map(function (source) {
          return json(source.file).catch(function () { return { places: [] }; }).then(function (file) {
            return file.places.map(function (place) { place.city = source.city; return place; });
          });
        }));
      }).then(function (lists) {
        // landmarks first, so they win the room when names collide
        places = [].concat.apply([], lists).sort(function (a, b) {
          return (a.kind === "plats" ? 0 : 1) - (b.kind === "plats" ? 0 : 1);
        });
""",
)
sub(
    """        QUICK.forEach(function (name) {
          var place = places.filter(function (entry) { return entry.name === name; })[0];
          if (!place) return;
          var chip = document.createElement("button");
          chip.type = "button";
          chip.className = "chip";
          chip.textContent = name.replace(" (Globen)", "");
          chip.addEventListener("click", function () { goTo(place); });
          $("chips").appendChild(chip);
        });

        if (config.maps.length > 1) {""",
    """        var towns = cities().filter(function (entry) { return mapsOf(entry.id).length; });
        if (towns.length > 1) {
          towns.forEach(function (entry) {
            var button = document.createElement("button");
            button.type = "button";
            button.dataset.city = entry.id;
            button.setAttribute("aria-pressed", "false");
            button.appendChild(document.createTextNode(entry.label));
            button.addEventListener("click", function () {
              if (cityNow === entry.id) return;
              openMap(mapsOf(entry.id)[0].id, lastView[entry.id] || null);
            });
            $("town").appendChild(button);
          });
          $("town").classList.add("shown");
        }

        if (config.maps.length > 1) {""",
)
sub(
    """          $("angle").classList.add("shown");
        }
""",
    """        }
""",
)
open(p, "w", encoding="utf-8", newline="\n").write(s)
print("viewer/index.html edited")
