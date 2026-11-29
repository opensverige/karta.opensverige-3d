// Do dots blink while the map is moved? (15 Nov 2026, after try_sajt_stilla.cjs found the still
// map still.) Counts how often the organisations' source is given new data, and looks for dots
// that are in one frame, gone the next and back again, while the map is zoomed and dragged.
// usage (project root): node docs/prov/try_sajt_blink2.cjs <address of the site>
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const address = process.argv[2].replace(/\/$/, "");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  await page.goto(address + "/", { waitUntil: "load" });
  await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
  await sleep(1500);
  const button = await page.$("#fraga-utforska");
  if (button && await button.isIntersectingViewport()) { await button.click(); await sleep(1800); }
  await page.evaluate(() => {
    const k = window.aiKartan.karta;
    window.__b = { setData: 0, frames: [] };
    const source = k.getSource("orgs"), original = source.setData.bind(source);
    source.setData = (d) => { window.__b.setData += 1; return original(d); };
    // every frame: which organisations are drawn as dots (by id), and the zoom
    k.on("render", () => {
      if (!window.__b.on) return;
      const b = k.getCanvas().getBoundingClientRect();
      const ids = new Set(k.queryRenderedFeatures([[0, 0], [b.width, b.height]], { layers: ["punkter", "punkter-exakt", "punkter-vatten"].filter((l) => k.getLayer(l)) }).map((f) => f.layer.id + ":" + f.properties.id));
      window.__b.frames.push({ z: k.getZoom(), ids });
    });
  });
  const report = (name) => page.evaluate((name) => {
    const b = window.__b, f = b.frames;
    // a dot that is there, gone for one to five frames, and there again
    const blinks = {};
    const all = new Set();
    for (const x of f) for (const id of x.ids) all.add(id);
    for (const id of all) {
      let gap = 0, seen = false, n = 0;
      for (const x of f) {
        if (x.ids.has(id)) { if (seen && gap > 0 && gap <= 5) n += 1; seen = true; gap = 0; }
        else if (seen) gap += 1;
      }
      if (n) blinks[id] = n;
    }
    const out = { name, frames: f.length, setData: b.setData, dots: all.size, blinking: Object.keys(blinks).length, examples: Object.entries(blinks).slice(0, 8) };
    b.frames = []; b.setData = 0;
    return out;
  }, name);
  const layers = await page.evaluate(() => window.aiKartan.karta.getStyle().layers.filter((l) => l.source === "orgs").map((l) => l.id));
  console.log("layers of the organisations:", layers.join(", "));

  await page.evaluate(() => (window.__b.on = true));
  // wheel in over Stockholm from the whole country, and out again
  await page.evaluate(() => window.aiKartan.karta.jumpTo({ center: [18.07, 59.325], zoom: 9 }));
  await sleep(3000);
  await report("settle");
  await page.mouse.move(936, 480);
  for (let i = 0; i < 26; i += 1) { await page.mouse.wheel({ deltaY: -240 }); await sleep(280); }
  await sleep(2500);
  console.log(JSON.stringify(await report("wheel in over Stockholm")));
  // dragged about inside the city
  for (let lap = 0; lap < 3; lap += 1) {
    await page.mouse.move(1000, 500); await page.mouse.down();
    for (let i = 1; i <= 25; i += 1) { await page.mouse.move(1000 - i * 14, 500 + (lap - 1) * i * 6); await sleep(25); }
    await page.mouse.up(); await sleep(900);
  }
  console.log(JSON.stringify(await report("dragged in the city")));
  for (let i = 0; i < 26; i += 1) { await page.mouse.wheel({ deltaY: 240 }); await sleep(280); }
  await sleep(2500);
  console.log(JSON.stringify(await report("wheel out again")));
  await browser.close();
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
