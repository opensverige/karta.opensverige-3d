// The pixel map off: by the visitor's switch, and by itself when the pixel map does not load.
//   1 the switch: off inside a city leads out, the islands go, the wheel over Stockholm stays on the flat
//     map, the choice is kept over a reload (and nothing of the pixel map is fetched), on again and in
//   2 the map's description (.dzi) does not answer at all
//   3 the description answers but no tile does, on the way in
//   4 the tiles stop coming inside a city
// usage (project root): node docs/prov/try_av.cjs <address of opensverige.html> <folder for pictures>
const path = require("path");
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const address = process.argv[2], out = process.argv[3];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const isDzi = (u) => /\.dzi(\?|$)/.test(u), isTile = (u) => /_files\/\d+\/\d+_\d+\./.test(u);

(async () => {
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const results = [];
  const say = (name, ok, more) => { results.push(ok); console.log((ok ? "ok   " : "FAIL ") + name + (more ? "  " + more : "")); };

  // one page per case; `block` says which requests to the pixel map are cut, `seen` counts them
  async function open(query, block) {
    const context = await browser.createBrowserContext();
    const page = await context.newPage();
    await page.setViewport({ width: 1440, height: 900 });
    const errors = [], seen = { dzi: 0, tiles: 0 };
    page.on("pageerror", (e) => errors.push(e.message.slice(0, 200)));
    await page.setRequestInterception(true);
    page.on("request", (request) => {
      const u = request.url();
      if (isDzi(u)) seen.dzi += 1;
      if (isTile(u)) seen.tiles += 1;
      if (block.on && block.on(u)) request.abort("failed"); else request.continue();
    });
    await page.goto(address + (query || ""), { waitUntil: "load" });
    await page.waitForFunction(() => window.kartaDyk && window.kartaDyk.state().loaded, { timeout: 40000 });
    await sleep(1500);
    return { page, errors, seen, context };
  }
  const state = (page) => page.evaluate(() => {
    const d = window.kartaDyk, layer = "pixelo-stockholm";
    const b = document.getElementById("pixel-av"), besked = document.querySelector(".pixelbesked--visas");
    return { mode: d.mode(), enabled: d.enabled(), island: d.map.getLayer(layer) ? d.map.getLayoutProperty(layer, "visibility") !== "none" : null,
      pitch: Math.round(d.map.getPitch()), zoom: +d.map.getZoom().toFixed(2), pressed: b && b.getAttribute("aria-pressed"), title: b && b.title,
      message: besked ? besked.textContent.trim() : "", pixelval: getComputedStyle(document.getElementById("pixelval")).display,
      circles: Array.from(document.querySelectorAll(".pixelo")).filter((el) => el.offsetParent !== null).length };
  });
  const until = async (page, test, longest) => { const t0 = Date.now(); while (Date.now() - t0 < longest) { if (await page.evaluate(test)) return Date.now() - t0; await sleep(100); } return -1; };
  const shot = (page, name) => out ? page.screenshot({ path: path.join(out, name + ".jpg"), type: "jpeg", quality: 84 }) : null;
  // the wheel over Stockholm on the flat map, as a visitor zooms in
  async function wheelIn(page, steps) {
    const p = await page.evaluate(() => { const d = window.kartaDyk, q = d.map.project([18.07, 59.325]), b = d.map.getCanvas().getBoundingClientRect(); return [b.left + q.x, b.top + q.y]; });
    await page.mouse.move(p[0], p[1]);
    for (let i = 0; i < steps; i++) { await page.mouse.wheel({ deltaY: -240 }); await sleep(140); }
  }

  /* 1: the switch */
  {
    const block = {}, { page, errors, seen, context } = await open("", block);
    let s = await state(page);
    say("1 start: on, island and button there", s.enabled && s.island === true && s.pressed === "true", JSON.stringify(s));
    await page.evaluate(() => window.kartaDyk.to("stockholm"));
    say("1 into Stockholm", (await until(page, () => window.kartaDyk.mode() === "pixel", 25000)) >= 0);
    await sleep(1200);
    await page.click("#pixel-av");
    const t = await until(page, () => window.kartaDyk.mode() === "platt" && !window.kartaDyk.enabled(), 15000);
    await sleep(600);
    s = await state(page);
    say("1 off inside a city: out to the flat map, lying flat, no island, city buttons gone", t >= 0 && s.island === false && s.pitch === 0 && s.pressed === "false" && s.pixelval === "none" && s.circles === 0, t + " ms " + JSON.stringify(s));
    await shot(page, "av-1-av");
    await wheelIn(page, 14);
    await sleep(2500);
    s = await state(page);
    say("1 off: the wheel over Stockholm stays on the flat map", s.mode === "platt" && s.zoom > 11 && s.pitch === 0, JSON.stringify({ mode: s.mode, zoom: s.zoom }));
    await shot(page, "av-1-inzoomad-platt");
    // a press on an organisation in the list while off: the flat map goes there, no city opens
    const picked = await page.evaluate(() => { const li = Array.from(document.querySelectorAll("#lista .post")).find((el) => /Göteborg/.test(el.querySelector(".post__under").textContent)); if (!li) return null; li.querySelector(".post__lank").click(); return li.querySelector(".post__lank").textContent.trim().slice(0, 40); });
    await sleep(3000);
    s = await state(page);
    const c = await page.evaluate(() => window.kartaDyk.map.getCenter());
    say("1 off: an organisation chosen in the list, the flat map goes to it", s.mode === "platt" && Math.abs(c.lat - 57.7) < 0.4 && Math.abs(c.lng - 11.97) < 0.6, picked + " -> " + c.lat.toFixed(3) + ", " + c.lng.toFixed(3));
    // kept over a reload, and then nothing of the pixel map is asked for
    seen.dzi = 0; seen.tiles = 0;
    await page.reload({ waitUntil: "load" });
    await page.waitForFunction(() => window.kartaDyk && window.kartaDyk.state().loaded, { timeout: 40000 });
    await sleep(2500);
    s = await state(page);
    say("1 kept over a reload, nothing of the pixel map fetched", !s.enabled && s.island === false && s.pressed === "false" && seen.dzi === 0 && seen.tiles === 0, JSON.stringify({ enabled: s.enabled, dzi: seen.dzi, tiles: seen.tiles }));
    await page.click("#pixel-av");
    await sleep(2500);
    s = await state(page);
    say("1 on again: island back, button on", s.enabled && s.island === true && s.pressed === "true" && s.circles === 3, JSON.stringify(s));
    await page.evaluate(() => window.kartaDyk.sverige && window.kartaDyk.sverige());
    await sleep(1500);
    await wheelIn(page, 34);
    say("1 on again: the wheel leads into the city", (await until(page, () => window.kartaDyk.mode() === "pixel", 25000)) >= 0);
    await shot(page, "av-1-pa-igen");
    say("1 no page errors", errors.length === 0, JSON.stringify(errors));
    await context.close();
  }

  /* 2: the description does not answer */
  {
    const block = { on: (u) => isDzi(u) }, { page, errors, context } = await open("", block);
    await sleep(1500);
    let s = await state(page);
    say("2 no .dzi: the page falls back by itself, says so", !s.enabled && s.mode === "platt" && s.island === false && /gick inte att ladda/.test(s.title), JSON.stringify(s));
    await shot(page, "av-2-ingen-dzi");
    await wheelIn(page, 24);
    await sleep(2000);
    s = await state(page);
    say("2 the flat map works: wheel in over Stockholm", s.mode === "platt" && s.zoom > 10, "zoom " + s.zoom);
    // the address answers again: a press tries again
    block.on = null;
    await page.click("#pixel-av");
    await sleep(3000);
    s = await state(page);
    // zoomed in over Stockholm as the flat map is here, on again leads straight into the city
    say("2 a press tries again and the pixel map is back", s.enabled && (s.island === true || s.mode === "pixel"), JSON.stringify({ enabled: s.enabled, island: s.island, mode: s.mode, title: s.title }));
    say("2 no page errors", errors.length === 0, JSON.stringify(errors));
    await context.close();
  }

  /* 3: no tile answers, on the way in */
  {
    const block = { on: (u) => isTile(u) }, { page, errors, context } = await open("", block);
    let s = await state(page);
    await page.evaluate(() => window.kartaDyk.to("stockholm"));
    const t = await until(page, () => !window.kartaDyk.enabled() && window.kartaDyk.mode() === "platt" && window.kartaDyk.map.getPitch() < 0.5, 25000);
    await sleep(400);
    s = await state(page);
    const hidden = await page.evaluate(() => getComputedStyle(document.getElementById("stad")).opacity);
    say("3 no tiles: the way in turns back, the city never shown", t >= 0 && s.island === false && hidden === "0" && /gick inte att ladda/.test(s.message + s.title), t + " ms, #stad opacity " + hidden + " " + JSON.stringify(s));
    await shot(page, "av-3-vande-tillbaka");
    say("3 no page errors", errors.length === 0, JSON.stringify(errors));
    await context.close();
  }

  /* 4: the tiles stop coming inside a city */
  {
    const block = {}, { page, errors, context } = await open("", block);
    await page.evaluate(() => window.kartaDyk.to("stockholm"));
    say("4 into Stockholm", (await until(page, () => window.kartaDyk.mode() === "pixel", 25000)) >= 0);
    await sleep(1500);
    block.on = (u) => isTile(u);
    // zoom in to where new tiles are needed
    const b = await page.evaluate(() => { const r = window.kartaViewer.element.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; });
    await page.mouse.move(b[0], b[1]);
    for (let i = 0; i < 10; i++) { await page.mouse.wheel({ deltaY: -300 }); await sleep(200); }
    const t = await until(page, () => !window.kartaDyk.enabled() && window.kartaDyk.mode() === "platt", 25000);
    await sleep(500);
    const s = await state(page);
    say("4 tiles stop inside a city: out to the flat map, said so", t >= 0 && s.island === false && s.pitch === 0 && /gick inte att ladda/.test(s.message + s.title), t + " ms " + JSON.stringify(s));
    await shot(page, "av-4-ut-ur-staden");
    say("4 no page errors", errors.length === 0, JSON.stringify(errors));
    await context.close();
  }

  console.log(results.every(Boolean) ? "ALL OK (" + results.length + ")" : "FAILED: " + results.filter((r) => !r).length + " of " + results.length);
  await browser.close();
  process.exit(results.every(Boolean) ? 0 : 1);
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
