"""Build the prototype page viewer/opensverige.html: the pixel map inside the interface of karta.opensverige.se.

usage: python scripts/make_opensverige_page.py

The page is not drawn by hand. The site's own front page is fetched and its parts are kept as
they are: the header, the left panel, the filter row and the map buttons, with the site's own
stylesheets and fonts beside them (viewer/opensverige/site/). Only the map itself is swapped: where
the site has its MapLibre map, this page has the pixel map (OpenSeaDragon and the moving layer),
driven by viewer/opensverige/proto.js. Since 14 Nov 2026 the site's flat map is there too, under
the pixel map (MapLibre 5.24.1 in viewer/opensverige/maplibre/, viewer/opensverige/dyk.js), and
the page opens on it: the pixel city is entered from the flat map. So the prototype wears the site's real design system, and
follows it when the site changes: run this again.

Left out, because they need the site's own server or are not about the map: the "Fråga kartan"
entrance and its dialog, the share dialog, the members' view (the crayfish button), the weekly
pulse line, visitor counting, and the phone layout's peek strip.

Reads   https://karta.opensverige.se/ and what its page links to (stylesheets, fonts, images)
Writes  viewer/opensverige.html, viewer/opensverige/site/*

Standard library only. The site's code is AGPL-3.0 (github.com/opensverige/ai-kartan); the copies
are for looking at the design. Since 12 Nov 2026 the page is also published behind a password, in
the Vercel team that runs the site itself (scripts/make_vercel_site.py, deploy/vercel/).
"""
from __future__ import annotations

import os
import re
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://karta.opensverige.se"
OUT = os.path.join(ROOT, "viewer", "opensverige", "site")
AGENT = {"User-Agent": "pixelmap-viewer/0.1"}


def fetch(path):
    request = urllib.request.Request(SITE + path, headers=AGENT)
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def keep(path):
    """Fetch a file of the site into viewer/opensverige/site/ and give its address from viewer/."""
    local = path.lstrip("/").split("?")[0]
    target = os.path.join(OUT, *local.split("/"))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as handle:
        handle.write(fetch(path))
    return "opensverige/site/" + local


def cut(text, start, end, keep_end=True):
    """The text without the part from `start` up to `end` (and `end` itself unless keep_end)."""
    i = text.find(start)
    if i < 0:
        return text
    j = text.find(end, i)
    assert j > i, (start, end)
    return text[:i] + text[j if keep_end else j + len(end):]


def icon(paths):
    return ('<svg class="ik" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">{paths}</svg>')


# The three buttons the pixel map adds, drawn like the site's own map buttons (Lucide paths, as the site uses).
EXTRA = (
    '<div class="kartknappar__grupp" id="pixelval">'
    '<button type="button" class="kartknapp" id="byt-vinkel" aria-label="Byt vinkel" title="Vinkel: norr upp">'
    + icon('<circle cx="12" cy="12" r="10"/><path d="m16.24 7.76-1.804 5.411a2 2 0 0 1-1.265 1.265L7.76 16.24l1.804-5.411a2 2 0 0 1 1.265-1.265z"/>')
    + '</button>'
    '<button type="button" class="kartknapp" id="byt-stil" aria-label="Byt kartstil" title="Kartstil: full färg">'
    + icon('<circle cx="12" cy="12" r="10"/><path d="M12 18a6 6 0 0 0 0-12v12z"/>')
    + '</button>'
    '<button type="button" class="kartknapp" id="byt-rorelse" aria-pressed="true" aria-label="Rörelse i staden" title="Rörelse i staden">'
    + icon('<path d="M19 17h2c.6 0 1-.4 1-1v-3c0-.9-.7-1.7-1.5-1.9C18.7 10.6 16 10 16 10s-1.3-1.4-2.2-2.3c-.5-.4-1.1-.7-1.8-.7H5c-.6 0-1.1.4-1.4.9l-1.4 2.9A3.7 3.7 0 0 0 2 12v4c0 .6.4 1 1 1h2"/><circle cx="7" cy="17" r="2"/><path d="M9 17h6"/><circle cx="17" cy="17" r="2"/>')
    + '</button></div>'
)


def main():
    page = fetch("/").decode("utf-8")
    os.makedirs(OUT, exist_ok=True)

    # the site's stylesheets, with the files they point at (fonts) beside them
    sheets = []
    for href in re.findall(r'<link rel="stylesheet" href="([^"]+)"', page):
        css = fetch(href).decode("utf-8")
        for inner in sorted(set(re.findall(r'url\((/[^)"\']+)\)', css))):
            keep(inner)
            css = css.replace(f"url({inner})", "url(../" + inner.lstrip("/") + ")")
        name = href.rsplit("/", 1)[1]
        os.makedirs(os.path.join(OUT, "_astro"), exist_ok=True)
        with open(os.path.join(OUT, "_astro", name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(css)
        sheets.append("opensverige/site/_astro/" + name)

    html_tag = re.search(r"<html[^>]*>", page).group(0)
    body_tag = re.search(r"<body[^>]*>", page).group(0)
    main_tag = re.search(r"<main[^>]*>", page).group(0)
    start = page.index('<header class="sidhuvud"')
    header = page[start:page.index("</header>", start) + len("</header>")]
    start = page.index('<div class="app"')
    app = page[start:page.index('<section class="ingang"', start)]

    app = cut(app, "<noscript>", "</noscript>", keep_end=False)
    app = cut(app, '<div class="titt">', '<div class="panel__vy" id="vy-lista">')
    app = cut(app, '<aside class="medlemskort"', "</aside>", keep_end=False)
    app = cut(app, '<button type="button" class="kartknapp kartknapp--vi"', "</button>", keep_end=False)
    app = re.sub(r'<a class="veckopuls[^>]*>.*?</a>', "", app, flags=re.S)
    app = re.sub(r'<div class="veckopuls[^>]*>.*?</div>', "", app, flags=re.S)
    # the map: the pixel map's own elements go where MapLibre would have drawn
    app, swapped = re.subn(r'(<div id="karta" class="karta"[^>]*>)</div>', r'\1<div id="city"><div id="map"></div></div></div>', app)
    assert swapped == 1, "the map element was not found"
    app, added = re.subn(r'(<div class="kartknappar">)', r"\1" + EXTRA.replace("\\", "\\\\"), app)
    assert added == 1, "the map buttons were not found"
    app += ('<p class="pixelkalla meta">Prototyp · Google 3D Tiles · '
            '<a href="https://www.openstreetmap.org/copyright" rel="noopener">© OpenStreetMap</a></p></div></div>')

    def local(match):
        return f'{match.group(1)}="{keep(match.group(2))}"'

    body = header + main_tag + app + "</main>"
    body = re.sub(r'\b(src)="(/[^"]+)"', local, body)
    body = re.sub(r'\b(href|action)="/', lambda m: f'{m.group(1)}="{SITE}/', body)

    fonts = "".join(f'<link rel="preload" href="{keep(path)}" as="font" type="font/woff2" crossorigin>'
                    for path in re.findall(r'<link rel="preload" href="(/fonts/[^"]+)"', page))
    out = (
        "<!DOCTYPE html>" + html_tag + "<head><meta charset=\"utf-8\">"
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>Prototyp – pixelkartan i OpenSverige AI-kartan</title>"
        '<meta name="robots" content="noindex">'
        f'<link rel="icon" href="{keep("/favicon.svg")}" type="image/svg+xml">'
        + fonts
        + "".join(f'<link rel="stylesheet" href="{sheet}">' for sheet in sheets)
        + '<link rel="stylesheet" href="opensverige/maplibre/maplibre-gl.css">'
        '<link rel="stylesheet" href="opensverige/proto.css">'
        "</head>" + body_tag + body
        + '<script src="osd/openseadragon.js"></script><script src="life.js"></script><script src="life-more.js"></script>'
        '<script src="life-pixels.js"></script>'
        # the flat map of Sweden under the pixel map, and the way between them
        '<script src="opensverige/maplibre/maplibre-gl.js"></script><script src="opensverige/dyk.js"></script>'
        '<script src="opensverige/proto.js"></script>'
        "</body></html>\n"
    )
    with open(os.path.join(ROOT, "viewer", "opensverige.html"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(out)
    print(f"wrote viewer/opensverige.html ({len(out)} characters), {len(sheets)} stylesheets")


if __name__ == "__main__":
    main()
