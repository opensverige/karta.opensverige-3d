// An evaluation of the pixel map in the site as a whole (16 Nov 2026, Gustaf: "kan du göra en
// eval och leta buggar i kartan"): a long, seeded walk of jumps, drags, wheel zooms, city changes,
// the pixel map off and on, organisations chosen and let go. After every step the page must be
// whole: no page error, the viewer where the map is, one of each canvas, nothing moving where
// nothing shows. At the end: the memory the page holds has not grown without bound.
// usage (project root): node docs/prov/try_sajt_eval.cjs <address of the site> <folder for pictures> [steps] [seed]
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const fs = require("fs"), path = require("path");
const address = process.argv[2].replace(/\/$/, ""), out = process.argv[3];
const STEPS = Number(process.argv[4] || 60);
let seed = Number(process.argv[5] || 20261116);
const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const CITIES = [
  { id: "stockholm", lng: 18.066, lat: 59.329, spread: 0.035 },
  { id: "goteborg", lng: 11.97, lat: 57.705, spread: 0.025 },
  { id: "malmo", lng: 13.0, lat: 55.603, spread: 0.02 },
];
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900", "--enable-precise-memory-info", "--js-flags=--expose-gc"] });
  const results = [];
  const say = (name, ok, more) => { results.push(ok); console.log((ok ? "ok   " : "FAIL ") + name + (more ? "  " + more : "")); };
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  const errors = [], failed = [];
  page.on("pageerror", (e) => errors.push(e.message.slice(0, 240)));
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errors.push("console: " + m.text().slice(0, 200)); });
  page.on("requestfailed", (r) => { if (!/ERR_ABORTED/.test(r.failure()?.errorText || "")) failed.push(r.url().slice(-60) + " " + (r.failure()?.errorText || "")); });
  // the organisations that have a house in a pixel city, from the picture service's own file
  let orgs = [];
  page.on("response", async (r) => { if (/karta\.json$/.test(r.url()) && r.ok()) { try { const k = await r.json(); orgs = k.cities.flatMap((c) => Object.keys(c.addresses || {})); } catch { /* not this one */ } } });
  await page.goto(address + "/", { waitUntil: "load" });
  await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
  await sleep(1500);
  const button = await page.$("#fraga-utforska");
  if (button && await button.isIntersectingViewport()) { await button.click(); await sleep(1800); }
  const state = () => page.evaluate(() => {
    const p = window.aiKartan.pixel, k = window.aiKartan.karta;
    return {
      on: p.pa(), zoom: Math.round(k.getZoom() * 100) / 100, pitch: Math.round(k.getPitch() * 10) / 10, bearing: Math.round(k.getBearing() * 10) / 10, moving: k.isMoving(),
      cities: p.tillstand(), life: p.livprov(), house: p.husprov(),
      canvases: { stad: document.querySelectorAll(".pixelstad").length, liv: document.querySelectorAll("canvas.pixelliv").length, hus: document.querySelectorAll("canvas.pixelhus").length, marke: document.querySelectorAll(".skaparmarke").length },
      message: (document.querySelector(".pixelbesked") || {}).textContent || "",
      heap: performance.memory ? Math.round(performance.memory.usedJSHeapSize / 1048576) : null,
    };
  });
  const heapNow = async () => { await page.evaluate(() => { if (window.gc) { window.gc(); window.gc(); } }); await sleep(300); return (await state()).heap; };
  const settle = async () => { for (let i = 0; i < 40; i += 1) { if (!(await page.evaluate(() => window.aiKartan.karta.isMoving()))) break; await sleep(150); } await sleep(700); };
  let problems = [], steps = [], worstOff = 0, slowest = 0, chosen = 0;
  const heapStart = await heapNow();
  for (let step = 0; step < STEPS; step += 1) {
    const pick = rnd();
    const city = CITIES[Math.floor(rnd() * CITIES.length)];
    let what;
    if (pick < 0.3) {
      const zoom = 13.2 + rnd() * 4.3;
      what = `jump ${city.id} z${zoom.toFixed(1)}`;
      await page.evaluate((lng, lat, zoom) => { const k = window.aiKartan.karta; k.jumpTo({ center: [lng, lat], zoom: Math.min(zoom, 13.5) }); k.jumpTo({ center: [lng, lat], zoom }); }, city.lng + (rnd() - 0.5) * city.spread, city.lat + (rnd() - 0.5) * city.spread * 0.5, zoom);
    } else if (pick < 0.5) {
      what = "drag";
      const x = 500 + rnd() * 500, y = 300 + rnd() * 300;
      await page.mouse.move(x, y); await page.mouse.down();
      for (let i = 1; i <= 8; i += 1) { await page.mouse.move(x + (rnd() - 0.5) * 60 * i, y + (rnd() - 0.5) * 40 * i); await sleep(16); }
      await page.mouse.up();
    } else if (pick < 0.7) {
      const dir = rnd() < 0.5 ? -1 : 1;
      what = "wheel " + (dir < 0 ? "in" : "out");
      await page.mouse.move(600 + rnd() * 400, 350 + rnd() * 250);
      for (let i = 0; i < 6; i += 1) { await page.mouse.wheel({ deltaY: dir * 240 }); await sleep(60); }
    } else if (pick < 0.8) {
      what = "fly to " + city.id;
      await page.evaluate((lng, lat) => window.aiKartan.karta.flyTo({ center: [lng, lat], zoom: 15.5, duration: 1400 }), city.lng, city.lat);
      await sleep(1500);
    } else if (pick < 0.88) {
      what = "pixel map off and on";
      await page.evaluate(() => window.aiKartan.pixel.satt(false)); await sleep(500 + rnd() * 900);
      await page.evaluate(() => window.aiKartan.pixel.satt(true));
    } else if (pick < 0.96) {
      const id = orgs.length && rnd() < 0.75 ? orgs[Math.floor(rnd() * orgs.length)] : null;
      what = id ? "choose " + id : "let go";
      await page.evaluate((id) => window.aiKartan.pixel.markera(id), id);
      if (id) chosen += 1;
    } else {
      what = "the whole country";
      await page.evaluate(() => window.aiKartan.karta.jumpTo({ center: [16.6, 62.4], zoom: 4.4 }));
    }
    await settle();
    if (rnd() < 0.5) await sleep(1500);
    const s = await state();
    steps.push(what);
    const open = s.cities.filter((c) => c.glugg > 0);
    const off = Math.max(0, ...s.cities.map((c) => (c.glugg > 0.5 && c.avvikelse !== null ? c.avvikelse : 0)));
    worstOff = Math.max(worstOff, off);
    if (s.life && s.life.pa) slowest = Math.max(slowest, s.life.rutaMs);
    const bad = [];
    if (off > 3) bad.push(`the viewer is ${off.toFixed(1)} px from the map`);
    if (open.length > 1) bad.push("two cities open at once");
    if (s.canvases.stad !== 1 || s.canvases.hus !== 1 || s.canvases.marke !== 1 || (s.canvases.liv !== 0 && s.canvases.liv !== 2)) bad.push("canvases " + JSON.stringify(s.canvases));
    if (s.life && s.life.pa && !open.length) bad.push("the moving layer runs with no city showing");
    if (s.life && !s.life.pa && (s.life.bilar || s.life.tag || s.life.farjor || s.life.batar)) bad.push("things left in a layer that is off");
    if (s.on && open.length && Math.abs(s.pitch - 45) > 0.6) bad.push(`a city shows at pitch ${s.pitch}`);
    if (s.on && Math.abs(s.bearing) > 0.6 && !s.moving) bad.push(`bearing ${s.bearing} with the pixel map on`);
    if (/gick inte att ladda/.test(s.message)) bad.push("the pixel map said it could not load");
    if (s.life && s.life.pa && s.life.korsningar > s.life.bilar) bad.push(`junctions held ${s.life.korsningar} by ${s.life.bilar} cars`);
    if (bad.length) { problems.push(`step ${step} (${what}): ${bad.join("; ")}`); await page.screenshot({ path: path.join(out, `problem-${step}.png`) }); }
  }
  // back to a quiet state, and the memory once more
  await page.evaluate(() => { window.aiKartan.pixel.markera(null); window.aiKartan.karta.jumpTo({ center: [16.6, 62.4], zoom: 4.4 }); });
  await sleep(3000);
  const heapEnd = await heapNow();
  const last = await state();
  console.log("steps:", steps.join(" · "));
  say(`${STEPS} steps without a page error`, errors.length === 0, [...new Set(errors)].slice(0, 6).join(" | "));
  say("after every step the page was whole", problems.length === 0, problems.slice(0, 8).join("\n      "));
  say("the viewer stayed with the map (within 3 px: the perspective that is left gives 2 at the quarters of the picture)", worstOff <= 3, `worst ${worstOff.toFixed(2)} px`);
  say("no request failed", failed.length === 0, [...new Set(failed)].slice(0, 5).join(" | "));
  say("the frames kept coming", slowest > 0 && slowest < 40, `slowest average ${slowest} ms between frames`);
  say("far out at the end nothing runs", !!last.life ? !last.life.pa && last.life.bilar === 0 : true, last.life ? JSON.stringify({ pa: last.life.pa, bilar: last.life.bilar }) : "no layer");
  say("the memory has not grown without bound", heapStart !== null && heapEnd - heapStart < 250, `${heapStart} MiB at the start, ${heapEnd} MiB at the end, organisations chosen ${chosen}`);
  await browser.close();
  const bad = results.filter((r) => !r).length;
  console.log(`\n${results.length - bad} of ${results.length} passed`);
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
