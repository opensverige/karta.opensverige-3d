// A film of the map on karta.opensverige.se: a camera that flies in from the whole country, down
// into Stockholm, glides low over the city and rises again. Made for Gustaf to post (15 Nov 2026:
// "en panoramavy, kamera över kartan, så jag kan lägga upp en video på LinkedIn").
//
// usage (project root): node scripts/film_karta.cjs <out.mp4> [--take stockholm|techembassy|bolag|stader] [--stops lovable,spotify,...] [--size 1920x1080] [--fps 30] [--address https://karta.opensverige.se] [--from <seconds>] [--to <seconds>] [--stills <folder>]
//
// Not a screen recording. The page's clock is held: for every picture of the film the clock is
// moved 1/fps of a second, the camera is put where the path says, the page draws, and then the
// script waits until every map tile for that view has come before the picture is taken. So the
// film is even and sharp however slowly the tiles arrive, and the cars, boats and birds move at
// their true speed. The pictures go straight into ffmpeg (H.264, yuv420p, faststart).
//
// What the film shows is the site as it is, with its own controls hidden (panel, search, filter,
// buttons) and the map over the whole picture. The organisations' dots and names, the maker's
// mark and the map's source line stay.
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const { spawn } = require("child_process");
const fs = require("fs"), path = require("path");

const args = process.argv.slice(2);
const flag = (name, fallback) => { const i = args.indexOf("--" + name); return i >= 0 ? args[i + 1] : fallback; };
const out = args[0];
const [W, H] = flag("size", "1920x1080").split("x").map(Number);
const FPS = Number(flag("fps", 30));
const address = flag("address", "https://karta.opensverige.se").replace(/\/$/, "");
const takeName = flag("take", "stockholm");
const stills = flag("stills", null);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/* ---------- the camera's path ---------- */

const smooth = (t) => t * t * t * (t * (t * 6 - 15) + 10);          // eases in and out, no jerk at the ends
const mix = (a, b, t) => a + (b - a) * t;
// For the way down: off at once and fast through the empty middle of the flat map, slowing only
// as the city fills the picture.
const quick = (t) => 1 - (1 - t) ** 3;
// For the glide: up to speed in the first twelfth of the way, then an even speed, and a soft
// stop at the far end.
const brisk = (t) => { const a = 0.08, b = 0.2, v = 1 / (1 - a / 2 - b / 2); return t < a ? (0.5 * v * t * t) / a : t > 1 - b ? 1 - (0.5 * v * (1 - t) ** 2) / b : v * (t - a / 2); };
// a smooth curve through points (Catmull-Rom), t from 0 to 1 over the whole row
function through(points, t) {
  const n = points.length - 1, s = Math.min(n - 1e-9, Math.max(0, t * n)), i = Math.floor(s), u = s - i;
  const p = (k) => points[Math.min(n, Math.max(0, k))];
  const at = (d) => { const a = p(i - 1)[d], b = p(i)[d], c = p(i + 1)[d], e = p(i + 2)[d]; return 0.5 * (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - e) * u * u + (3 * b - a - 3 * c + e) * u * u * u); };
  return [at(0), at(1)];
}
// From far to near: the zoom goes evenly, and the centre closes in on the target as the scale
// grows, so that the target comes towards the viewer in a straight line on the screen.
function dive(from, to, t) {
  const zoom = mix(from.zoom, to.zoom, t);
  const span = 2 ** (to.zoom - from.zoom);
  const left = (2 ** (to.zoom - zoom) - 1) / (span - 1);            // 1 at the start, 0 at the end
  return { lng: mix(to.lng, from.lng, left), lat: mix(to.lat, from.lat, left), zoom };
}

// From one city to another: up until both are in the picture, across, and down. The zoom goes up
// and down as an arc, and the centre moves with the scale: hardly at all near the houses, most of
// the way while the country is in the picture, so that the speed over the screen is even.
function flight(a, b, top) {
  const N = 240, zoomAt = (u) => mix(a.zoom, b.zoom, u) - (mix(a.zoom, b.zoom, 0.5) - top) * Math.sin(Math.PI * u);
  const sums = [0];
  for (let i = 1; i <= N; i += 1) sums.push(sums[i - 1] + 2 ** -zoomAt((i - 0.5) / N));
  return (t) => {
    const u = smooth(t), at = u * N, i = Math.min(N - 1, Math.floor(at));
    const way = (sums[i] + (sums[i + 1] - sums[i]) * (at - i)) / sums[N];
    return { lng: mix(a.lng, b.lng, way), lat: mix(a.lat, b.lat, way), zoom: zoomAt(u) };
  };
}

const TAKES = {
  // The whole country, down to Riddarholmen, a low glide east over Gamla stan and Strömmen to
  // Skeppsholmen, and up again over the whole inner city.
  stockholm: (() => {
    const country = { lng: 16.6, lat: 62.4, zoom: 4.35 };
    const glide = [[18.0575, 59.3266], [18.0640, 59.3258], [18.0712, 59.3254], [18.0790, 59.3261], [18.0868, 59.3258]];
    const low = 16.25;
    const first = { lng: glide[0][0], lat: glide[0][1], zoom: low };
    const last = { lng: glide[4][0], lat: glide[4][1], zoom: low };
    const whole = { lng: 18.071, lat: 59.3245, zoom: 12.7 };
    const parts = [
      // seconds, and where the camera is at a share t of that part
      [3.0, (t) => ({ ...country, zoom: country.zoom + 0.25 * t })],
      [12.5, (t) => dive({ ...country, zoom: country.zoom + 0.25 }, first, smooth(t))],
      [23.0, (t) => { const u = smooth(t), [lng, lat] = through(glide, u); return { lng, lat, zoom: low + 0.3 * Math.sin(Math.PI * u) }; }],
      [7.0, (t) => dive(whole, last, 1 - smooth(t))],
      [1.5, () => whole],
    ];
    return { parts };
  })(),
  // The same city, opened as a visitor would: an address field, "techembassy.se" typed into it
  // (that address leads to the map), and then straight down into Stockholm and along the water.
  techembassy: (() => {
    const country = { lng: 16.6, lat: 62.4, zoom: 4.35 };
    const glide = [[18.0575, 59.3266], [18.0640, 59.3258], [18.0712, 59.3254], [18.0790, 59.3261], [18.0868, 59.3258]];
    const low = 16.25;
    const first = { lng: glide[0][0], lat: glide[0][1], zoom: low };
    const last = { lng: glide[4][0], lat: glide[4][1], zoom: low };
    const whole = { lng: 18.071, lat: 59.3245, zoom: 12.7 };
    return {
      // seconds: the first letter, then one letter each `beat` (a little uneven, as a hand types), a
      // pause on the whole address, and the field fading away over the map
      address: { text: "techembassy.se", begin: 0.3, beat: 0.075, pause: 0.3, fade: 0.35 },
      parts: [
        [1.75, () => country],
        [3.0, (t) => dive(country, first, quick(t))],
        [13.0, (t) => { const u = brisk(t), [lng, lat] = through(glide, u); return { lng, lat, zoom: low + 0.3 * Math.sin(Math.PI * u) }; }],
        [3.5, (t) => dive(whole, last, 1 - smooth(t))],
        [1.0, () => whole],
      ],
    };
  })(),
  // The address typed, straight down to a well-known company's house, and then from house to
  // house: at each the site draws the house out in colour with a line round it and tones the
  // city down (what it does when a visitor chooses that organisation). Gustaf, 15 Nov 2026:
  // "filmen ska hoppa mellan kända techbolag, såsom Lovable, som har adress, så ser vi highlighten".
  bolag: {
    address: { text: "techembassy.se", begin: 0.3, beat: 0.075, pause: 0.3, fade: 0.35 },
    // organisations of the site with an exact address in Stockholm, in the order of the tour
    stops: (flag("stops", "lovable,spotify,truecaller,klarna,mentimeter")).split(","),
    // `at` is one entry per stop, found in the page before the film: { id, lng, lat, zoom } with
    // the house in the middle of the picture and about a third of its height
    build(at) {
      const country = { lng: 16.6, lat: 62.4, zoom: 4.35 };
      const whole = { lng: 18.066, lat: 59.3335, zoom: 13.3 };
      const HOLD = 2.0, HOP = 1.4;
      const parts = [[1.75, () => country], [3.0, (t) => dive(country, at[0], quick(t))]];
      const marks = [];
      let clock = 4.75;
      at.forEach((stop, i) => {
        marks.push({ id: stop.id, name: stop.name, arrive: clock, leave: clock + HOLD });
        // a slow push in while the house is shown
        parts.push([HOLD, (t) => ({ ...stop, zoom: stop.zoom + 0.07 * t })]);
        clock += HOLD;
        const next = at[i + 1];
        if (!next) return;
        // the hop: up a little and down again, further up the longer the way
        const here = { ...stop, zoom: stop.zoom + 0.07 };
        const metres = Math.hypot((next.lng - here.lng) * 56800, (next.lat - here.lat) * 111300);
        const rise = Math.min(1.1, 0.25 + metres / 900);
        parts.push([HOP, (t) => { const u = smooth(t); return { lng: mix(here.lng, next.lng, u), lat: mix(here.lat, next.lat, u), zoom: mix(here.zoom, next.zoom, u) - rise * Math.sin(Math.PI * u) }; }]);
        clock += HOP;
      });
      const last = { ...at[at.length - 1], zoom: at[at.length - 1].zoom + 0.07 };
      parts.push([3.2, (t) => dive(whole, last, 1 - smooth(t))], [1.0, () => whole]);
      return { parts, marks };
    },
  },
  // Quicker and more scattered (Gustaf, 16 Nov 2026: "lite mer sporadisk, lite kända företag i
  // Stockholm, sen hoppar vi till Göteborg och sen Malmö"): the address, down to Stockholm, a
  // few known companies' houses in short stops, a flight to Göteborg, a few there, a flight to
  // Malmö, and up until the whole country is in the picture. It begins with the way in at once;
  // the address comes last, typed over the map of the country ("börja med att man zoomar in,
  // skit i techembassy.se, det tar du på slutet").
  stader: {
    stops: (flag("stops", "lovable,spotify,klarna,truecaller,ai-sweden,zenseact,sleep-cycle,softhouse,trialbee")).split(","),
    build(at) {
      const country = { lng: 16.6, lat: 62.4, zoom: 4.35 };
      const end = { lng: 15.6, lat: 59.6, zoom: 5.0 };
      const HOLD = 1.25, HOP = 0.9, FLIGHT = 2.6;
      const parts = [[0.4, () => country], [2.6, (t) => dive(country, at[0], quick(t))]];
      const marks = [];
      let clock = 3.0;
      at.forEach((stop, i) => {
        marks.push({ id: stop.id, name: stop.name, city: stop.city, arrive: clock, leave: clock + HOLD });
        parts.push([HOLD, (t) => ({ ...stop, zoom: stop.zoom + 0.06 * t })]);
        clock += HOLD;
        const next = at[i + 1];
        if (!next) return;
        const here = { ...stop, zoom: stop.zoom + 0.06 };
        if (next.city !== stop.city) {
          parts.push([FLIGHT, flight(here, next, 6.9)]);
          clock += FLIGHT;
          return;
        }
        const metres = Math.hypot((next.lng - here.lng) * 56800, (next.lat - here.lat) * 111300);
        const rise = Math.min(1.6, 0.25 + metres / 900);
        parts.push([HOP, (t) => { const u = smooth(t); return { lng: mix(here.lng, next.lng, u), lat: mix(here.lat, next.lat, u), zoom: mix(here.zoom, next.zoom, u) - rise * Math.sin(Math.PI * u) }; }]);
        clock += HOP;
      });
      const last = { ...at[at.length - 1], zoom: at[at.length - 1].zoom + 0.06 };
      // up, and then the address over the country, which goes on drifting slowly under it
      parts.push([2.4, (t) => dive(end, last, 1 - smooth(t))], [2.7, (t) => ({ ...end, zoom: end.zoom + 0.06 * t })]);
      return { parts, marks, address: { text: "techembassy.se", appear: clock + 2.2, fade: 0.45, beat: 0.075, veil: 0.9 } };
    },
  },
};
const take = TAKES[takeName];
if (!out || !take) { console.error("usage: node scripts/film_karta.cjs <out.mp4> [--take " + Object.keys(TAKES).join("|") + "]"); process.exit(2); }
// a take with stops gets its path once the houses have been found in the page
let parts = take.parts || null, marks = [];
let length = parts ? parts.reduce((s, p) => s + p[0], 0) : 0;
// Which organisation's house is drawn out at a time, and how much of the tone (0 none, 1 full).
// It comes as the camera arrives and goes as it leaves.
function markAt(seconds) {
  for (const m of marks) {
    if (seconds < m.arrive - 0.4 || seconds > m.leave + 0.35) continue;
    const up = Math.min(1, Math.max(0, (seconds - (m.arrive - 0.35)) / 0.5));
    const down = Math.min(1, Math.max(0, (seconds - (m.leave - 0.1)) / 0.4));
    return { id: m.id, name: m.name, city: m.city || "", tone: smooth(up) * (1 - smooth(down)) };
  }
  return { id: null, name: "", city: "", tone: 0 };
}
function camera(seconds) {
  let t = Math.min(length - 1e-6, Math.max(0, seconds));
  for (const [duration, where] of parts) { if (t < duration) return where(t / duration); t -= duration; }
  return parts[parts.length - 1][1](1);
}
let from = Number(flag("from", 0)), to = Number(flag("to", length));

// The address field at a time of the film: how many letters are typed, whether the caret
// shows, and how much of the field is left (1 whole, 0 gone).
const UNEVEN = [0, 0.02, -0.015, 0.03, -0.01, 0.015, -0.02, 0.035, 0, -0.015, 0.02, 0.05, -0.02, 0.01, 0, 0.02];
function addressAt(seconds) {
  const a = take.address;
  if (!a) return null;
  if (a.appear !== undefined) {
    // at the end: the field comes over the map, the address is typed into it, and it stays
    const shown = Math.min(1, Math.max(0, (seconds - a.appear) / a.fade));
    let when = a.appear + a.fade + 0.1, letters = 0;
    for (let i = 0; i < a.text.length; i += 1) { if (seconds >= when) letters = i + 1; when += a.beat + UNEVEN[i % UNEVEN.length]; }
    const caret = letters < a.text.length || Math.floor(seconds / 0.5) % 2 === 0;
    return { typed: a.text.slice(0, letters), caret, left: smooth(shown), sent: false, veil: a.veil };
  }
  let at = a.begin, typed = 0;
  for (let i = 0; i < a.text.length; i += 1) { if (seconds >= at) typed = i + 1; at += a.beat + UNEVEN[i % UNEVEN.length]; }
  const whole = at - a.beat, gone = whole + a.pause;          // the last letter is down; the field begins to go
  const left = seconds < gone ? 1 : Math.max(0, 1 - (seconds - gone) / a.fade);
  // the caret stands still while letters come, and blinks before and after
  const caret = (seconds > a.begin && seconds < whole + 0.15) || Math.floor(seconds / 0.5) % 2 === 0;
  return { typed: a.text.slice(0, typed), caret, left, sent: seconds >= gone };
}

/* ---------- the page, with its clock held ---------- */

// Runs before anything else in the page. Until start() the page has its own clock. After it,
// time stands still except when tick() moves it, and the page's animation frames run only then.
function holdClock() {
  const real = performance.now.bind(performance);
  const realRAF = window.requestAnimationFrame.bind(window), realCAF = window.cancelAnimationFrame.bind(window);
  const F = (window.__film = { on: false, t: 0, queue: [], id: 1e9 });
  performance.now = () => (F.on ? F.t : real());
  window.requestAnimationFrame = (cb) => { if (!F.on) return realRAF(cb); F.id += 1; F.queue.push([F.id, cb]); return F.id; };
  window.cancelAnimationFrame = (id) => { if (id >= 1e9) F.queue = F.queue.filter((x) => x[0] !== id); else realCAF(id); };
  F.start = () => { F.t = real(); F.on = true; };
  F.tick = (ms) => { F.t += ms; const run = F.queue; F.queue = []; for (const [, cb] of run) { try { cb(F.t); } catch (e) { console.error(e); } } };
}

const HIDE = `
  .kartyta { position: fixed !important; inset: 0 !important; z-index: 2000 !important; width: 100vw !important; height: 100vh !important; }
  .filteryta, .kartknappar, .visa-panel, .karta__not, .knuff, .pixelbesked, .medlemskort, .ingang, .karta__fel, .maplibregl-popup, astro-dev-toolbar { display: none !important; }
  html, body { overflow: hidden !important; }
  /* A chosen house: the site tones the city by a transition on the page's own clock, which the
     film does not follow. Here the tone is set for every picture instead (--film-ton, 0 to 1). */
  .pixelstad .openseadragon-container { transition: none !important; }
  .pixelstad--tonad .openseadragon-container, .pixelstad--tonad ~ .pixelliv {
    filter: grayscale(calc(0.6 * var(--film-ton, 1))) sepia(calc(0.22 * var(--film-ton, 1))) contrast(calc(1 - 0.08 * var(--film-ton, 1))) !important;
    opacity: calc(1 - 0.4 * var(--film-ton, 1)) !important;
  }
  .pixelhus { opacity: var(--film-ton, 1) !important; }
  /* The organisation's name over its house: the map's own names are too small to read in a film. */
  #film-namn { position: fixed; left: 50%; bottom: calc(67% + 28px); z-index: 4000; transform: translateX(-50%); padding: 13px 30px 15px; border-radius: 30px;
    background: #14120c; color: #fdfbf7; font: 600 40px/1 var(--font-sans, system-ui, sans-serif); letter-spacing: -0.01em; white-space: nowrap; text-align: center;
    box-shadow: 0 18px 40px -18px rgba(20, 18, 12, 0.6); opacity: var(--film-ton, 0); }
  #film-namn small { display: block; margin-top: 7px; font: 500 19px/1 var(--font-sans, system-ui, sans-serif); letter-spacing: 0.06em; text-transform: uppercase; color: #c9c2b2; }
`;

// The address field: drawn in the filming browser, over the page. A headless browser has no
// address bar of its own to film.
const FIELD = `
  #film-adress { position: fixed; inset: 0; z-index: 5000; display: flex; align-items: center; justify-content: center; background: #fbf9f4; }
  #film-adress .falt { display: flex; align-items: center; gap: 20px; width: 860px; height: 104px; padding: 0 40px; border: 1.5px solid #e3ddd0; border-radius: 52px;
    background: #fffefb; box-shadow: 0 2px 4px rgba(20, 18, 12, 0.05), 0 30px 70px -30px rgba(20, 18, 12, 0.38);
    font: 600 42px/1 var(--font-sans, system-ui, sans-serif); letter-spacing: -0.01em; color: #14120c; }
  #film-adress svg { flex: none; width: 34px; height: 34px; color: #7b7466; }
  #film-adress .text { white-space: pre; }
  #film-adress .streck { width: 3px; height: 50px; margin-left: -14px; border-radius: 2px; background: #14120c; }
`;
function showAddress(state) {
  let el = document.getElementById("film-adress");
  if (!state || state.left <= 0) { if (el) el.remove(); return; }
  if (!el) {
    el = document.createElement("div");
    el.id = "film-adress";
    el.innerHTML = '<div class="falt"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.6 2.5 4 5.6 4 9s-1.4 6.5-4 9c-2.6-2.5-4-5.6-4-9s1.4-6.5 4-9z"/></svg><span class="text"></span><span class="streck"></span></div>';
    document.body.appendChild(el);
  }
  el.querySelector(".text").textContent = state.typed;
  el.querySelector(".streck").style.visibility = state.caret && !state.sent ? "visible" : "hidden";
  el.style.opacity = String(state.left);
  // over the map at the end of a film the map shows faintly through
  if (state.veil !== undefined) el.style.background = "rgba(251, 249, 244, " + state.veil + ")";
  // sent: the field gives way a little as it goes
  el.querySelector(".falt").style.transform = "scale(" + (0.94 + 0.06 * state.left) + ")";
}

(async () => {
  fs.mkdirSync(path.dirname(path.resolve(out)), { recursive: true });
  if (stills) fs.mkdirSync(stills, { recursive: true });
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", `--window-size=${W},${H}`, "--hide-scrollbars"] });
  const page = await browser.newPage();
  await page.setViewport({ width: W, height: H, deviceScaleFactor: 1 });
  await page.evaluateOnNewDocument(holdClock);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message.slice(0, 200)));
  // what is being fetched for the map right now: tiles of the pixel cities, tiles of the flat map, what moves
  let inFlight = 0, asked = 0;
  const ours = (r) => /pixelkarta\.|openfreemap\.org|\/liv\/|\/oar\//.test(r.url());
  const waiting = new Set();
  page.on("request", (r) => { if (ours(r)) { waiting.add(r); inFlight = waiting.size; asked += 1; } });
  const done = (r) => { waiting.delete(r); inFlight = waiting.size; };
  page.on("requestfinished", done);
  page.on("requestfailed", done);

  await page.goto(address + "/", { waitUntil: "load" });
  await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
  await sleep(1500);
  const button = await page.$("#fraga-utforska");
  if (button && await button.isIntersectingViewport()) { await button.click(); await sleep(1500); }
  await page.addStyleTag({ content: HIDE + FIELD });
  await page.evaluate(() => window.aiKartan.karta.resize());
  await sleep(500);

  const place = (c) => page.evaluate((c) => window.aiKartan.karta.jumpTo({ center: [c.lng, c.lat], zoom: c.zoom }), c);
  // Until everything for the view has come: nothing in flight, the flat map's tiles loaded, and a
  // drawing round that asks for nothing new. The clock does not move here.
  async function settle(limit) {
    const began = Date.now();
    for (let round = 0; round < 40 && Date.now() - began < limit; round += 1) {
      while (inFlight > 0 && Date.now() - began < limit) await sleep(15);
      const before = asked;
      const loaded = await page.evaluate(() => { window.__film.tick(0); return window.aiKartan.karta.areTilesLoaded(); });
      await sleep(12);
      if (loaded && inFlight === 0 && asked === before) return true;
    }
    return false;
  }

  // A take that goes from house to house: where each house is in the picture is asked of the page
  // itself (the organisation is marked, and the site says where it drew the house), and the
  // camera's place for that stop is the house in the middle, a third of the picture high.
  if (take.stops) {
    const found = [];
    for (const id of take.stops) {
      const file = path.join(flag("data", "C:/Users/<user>/Documents/ai-kartan/data/organisationer"), id + ".yaml");
      const where = /^coordinates:\s*\n\s+value:\s*\{\s*lat:\s*([\d.]+),\s*lng:\s*([\d.]+)/m.exec(fs.readFileSync(file, "utf8"));
      if (!where) throw new Error("no exact address in the site's data: " + id);
      const lat = Number(where[1]), lng = Number(where[2]);
      await page.evaluate((lng, lat) => { const k = window.aiKartan.karta; k.jumpTo({ center: [lng, lat], zoom: 13.5 }); k.jumpTo({ center: [lng, lat], zoom: 16.4 }); }, lng, lat);
      await page.waitForFunction(() => window.aiKartan.pixel.tillstand().some((s) => s.glugg > 0.99), { timeout: 60000 });
      await page.evaluate((id) => window.aiKartan.pixel.markera(id), id);
      await page.waitForFunction(() => window.aiKartan.pixel.husprov().ritat, { timeout: 30000 });
      const stop = await page.evaluate((W, H) => {
        const k = window.aiKartan.karta, r = window.aiKartan.pixel.husprov().ruta;
        const middle = k.unproject([r.x + r.b / 2, r.y + r.h / 2]);
        // closer or further so that the house is a third of the picture high, and no wider than two fifths of it
        const grow = Math.min((0.34 * H) / r.h, (0.4 * W) / r.b);
        const open = window.aiKartan.pixel.tillstand().find((s) => s.forberedd);
        return { lng: middle.lng, lat: middle.lat, zoom: Math.min(17.4, Math.max(16.2, k.getZoom() + Math.log2(grow))), box: [Math.round(r.b), Math.round(r.h)], city: open ? open.stad : "" };
      }, W, H);
      await page.evaluate(() => window.aiKartan.pixel.markera(null));
      const name = (/^name:\s*\n\s+value:\s*"?([^"\n]*)/m.exec(fs.readFileSync(file, "utf8")) || [])[1] || id;
      // the city is said on the sign only in a take that goes between cities
      const city = takeName === "stader" ? ({ stockholm: "Stockholm", goteborg: "Göteborg", malmo: "Malmö" })[stop.city] || "" : "";
      found.push({ id, name: name.trim(), city, lng: stop.lng, lat: stop.lat, zoom: stop.zoom });
      console.log(`stop ${id}: the house is ${stop.box[0]} x ${stop.box[1]} at zoom 16.4, filmed at zoom ${stop.zoom.toFixed(2)}`);
    }
    const built = take.build(found);
    ({ parts, marks } = built);
    if (built.address) take.address = built.address;
    length = parts.reduce((s, p) => s + p[0], 0);
    if (!args.includes("--to")) to = length;
    await place(camera(0));
    await sleep(1500);
  }

  // The way to the first picture, in the page's own time: step by step, so that the city is
  // open and what moves in it is already moving when the film begins.
  for (let s = Math.max(0, from - 4); s < from; s += 0.25) { await place(camera(s)); await sleep(350); }
  await place(camera(from));
  await page.evaluate(showAddress, addressAt(from));
  await sleep(from > 0 ? 9000 : 3000);
  await page.evaluate(() => window.__film.start());
  await settle(20000);

  const ffmpeg = spawn("ffmpeg", ["-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", String(FPS), "-c:v", "png", "-i", "-",
    "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-r", String(FPS), out], { stdio: ["pipe", "inherit", "inherit"] });
  const closed = new Promise((resolve) => ffmpeg.on("close", resolve));

  const frames = Math.round((to - from) * FPS);
  const TICKS = Math.max(1, Math.round(60 / FPS));      // the page steps 60 times a second, as on a screen
  let unsettled = 0;
  const began = Date.now();
  for (let i = 0; i < frames; i += 1) {
    const c = camera(from + i / FPS);
    if (take.address) await page.evaluate(showAddress, addressAt(from + i / FPS));
    if (marks.length) {
      const mark = markAt(from + i / FPS);
      await page.evaluate((mark) => {
        if (window.__marked !== mark.id) { window.aiKartan.pixel.markera(mark.id); window.__marked = mark.id; }
        document.documentElement.style.setProperty("--film-ton", String(mark.tone));
        let sign = document.getElementById("film-namn");
        if (!sign) { sign = document.createElement("div"); sign.id = "film-namn"; document.body.appendChild(sign); }
        if (mark.id && sign.dataset.id !== mark.id) {
          sign.dataset.id = mark.id;
          sign.textContent = mark.name;
          if (mark.city) { const city = document.createElement("small"); city.textContent = mark.city; sign.appendChild(city); }
        }
      }, mark);
    }
    await page.evaluate((c, ticks, ms) => {
      window.aiKartan.karta.jumpTo({ center: [c.lng, c.lat], zoom: c.zoom });
      for (let k = 0; k < ticks; k += 1) window.__film.tick(ms);
    }, c, TICKS, 1000 / FPS / TICKS);
    if (!(await settle(8000))) unsettled += 1;
    const shot = await page.screenshot({ type: "png", captureBeyondViewport: false, optimizeForSpeed: true });
    if (!ffmpeg.stdin.write(shot)) await new Promise((r) => ffmpeg.stdin.once("drain", r));
    if (stills && i % (FPS * 3) === 0) fs.writeFileSync(path.join(stills, "bild-" + String(Math.round(from + i / FPS)).padStart(3, "0") + "s.png"), shot);
    if (i % (FPS * 2) === 0) {
      const state = await page.evaluate(() => { const k = window.aiKartan.karta, l = window.aiKartan.pixel.livprov(); return { zoom: +k.getZoom().toFixed(2), pitch: +k.getPitch().toFixed(1), cars: l ? l.bilarIRutan : null, level: l ? l.niva : null }; });
      console.log(`${(from + i / FPS).toFixed(1)} s of ${to} | picture ${i} of ${frames} | ${((Date.now() - began) / 1000).toFixed(0)} s gone | ${JSON.stringify(state)} | waited in vain ${unsettled}`);
    }
  }
  ffmpeg.stdin.end();
  await closed;
  await browser.close();
  console.log(`done: ${out}, ${frames} pictures, ${(frames / FPS).toFixed(1)} s, ${(fs.statSync(out).size / 1e6).toFixed(1)} MB, pictures taken before all tiles had come: ${unsettled}, page errors: ${JSON.stringify(errors)}`);
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
