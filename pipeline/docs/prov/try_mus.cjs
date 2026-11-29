// The mouse on the maps, as a visitor uses it: wheel and drag on the flat map, the way in by wheel, wheel and drag in the pixel map, the way out.
// usage (project root): node <this file> <address>
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const address = process.argv[2];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  const errors = [];
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message.slice(0, 200)));
  await page.goto(address, { waitUntil: "load" });
  await page.waitForFunction(() => window.kartaDyk && window.kartaDyk.state().loaded && window.kartaProto.state().ready, { timeout: 40000 });
  await sleep(2500);
  const flat = () => page.evaluate(() => { const s = window.kartaDyk.state(); return { mode: s.mode, zoom: Math.round(s.zoom * 100) / 100, lat: Math.round(s.lat * 1000) / 1000, lon: Math.round(s.lon * 1000) / 1000 }; });
  const pixel = () => page.evaluate(() => { const s = window.kartaProto.state(); const c = window.kartaViewer.viewport.getCenter(true); return { view: s.view, mpp: s.mpp, cx: Math.round(c.x * 1000) / 1000, cy: Math.round(c.y * 1000) / 1000 }; });
  const mid = await page.evaluate(() => { const b = document.getElementById("karta").getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; });
  const top = await page.evaluate((x, y) => { const e = document.elementFromPoint(x, y); return e ? (e.id || e.className || e.tagName) + " in " + (e.closest("#stad") ? "#stad" : e.closest("#flat") ? "#flat" : "?") : null; }, mid[0], mid[1]);
  console.log("under the pointer on the flat map:", top);

  const a = await flat();
  await page.mouse.move(mid[0], mid[1]);
  for (let i = 0; i < 4; i += 1) { await page.mouse.wheel({ deltaY: -120 }); await sleep(150); }
  await sleep(900);
  const b = await flat();
  console.log("flat, wheel in 4 steps: zoom", a.zoom, "->", b.zoom, b.zoom > a.zoom + 0.2 ? "OK" : "NOTHING HAPPENED");
  await page.mouse.down(); await page.mouse.move(mid[0] + 150, mid[1] + 80, { steps: 8 }); await page.mouse.up();
  await sleep(900);
  const c = await flat();
  console.log("flat, drag: centre", b.lat, b.lon, "->", c.lat, c.lon, (c.lat !== b.lat || c.lon !== b.lon) ? "OK" : "NOTHING HAPPENED");

  // in over Stockholm by wheel
  await page.evaluate(() => window.kartaDyk.map.jumpTo({ center: [17.9, 59.4], zoom: 7 }));
  await sleep(1200);
  const where = await page.evaluate(() => { const b = document.getElementById("karta").getBoundingClientRect(); const p = window.kartaDyk.map.project([18.06, 59.33]); return [b.left + p.x, b.top + p.y]; });
  await page.mouse.move(where[0], where[1]);
  let ticks = 0;
  while (ticks < 60 && (await page.evaluate(() => window.kartaDyk.mode())) === "platt") { await page.mouse.wheel({ deltaY: -120 }); ticks += 1; await sleep(120); }
  const t0 = Date.now();
  while (Date.now() - t0 < 8000 && (await page.evaluate(() => window.kartaDyk.mode())) !== "pixel") await sleep(50);
  await sleep(1500);
  console.log("way in by wheel:", ticks, "steps, mode", await page.evaluate(() => window.kartaDyk.mode()));

  const d = await pixel();
  await page.mouse.move(mid[0], mid[1]);
  for (let i = 0; i < 5; i += 1) { await page.mouse.wheel({ deltaY: -120 }); await sleep(150); }
  await sleep(1200);
  const e = await pixel();
  console.log("pixel, wheel in 5 steps: m per pixel", d.mpp, "->", e.mpp, e.mpp < d.mpp * 0.8 ? "OK" : "NOTHING HAPPENED");
  await page.mouse.down(); await page.mouse.move(mid[0] - 160, mid[1] - 90, { steps: 8 }); await page.mouse.up();
  await sleep(1200);
  const f = await pixel();
  console.log("pixel, drag: centre", e.cx, e.cy, "->", f.cx, f.cy, (f.cx !== e.cx || f.cy !== e.cy) ? "OK" : "NOTHING HAPPENED");
  ticks = 0;
  while (ticks < 40 && (await page.evaluate(() => window.kartaDyk.mode())) === "pixel") { await page.mouse.wheel({ deltaY: 120 }); ticks += 1; await sleep(160); }
  const t1 = Date.now();
  while (Date.now() - t1 < 9000 && (await page.evaluate(() => window.kartaDyk.mode())) !== "platt") await sleep(50);
  await sleep(800);
  const g = await flat();
  for (let i = 0; i < 3; i += 1) { await page.mouse.wheel({ deltaY: 120 }); await sleep(150); }
  await sleep(900);
  const h = await flat();
  console.log("way out by wheel:", ticks, "steps, mode", g.mode, "| flat again, wheel out: zoom", g.zoom, "->", h.zoom, h.zoom < g.zoom - 0.2 ? "OK" : "NOTHING HAPPENED");
  console.log("errors:", JSON.stringify(errors.slice(0, 6)));
  await browser.close();
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
