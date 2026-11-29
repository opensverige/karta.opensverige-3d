// Do dots blink on a still map? (15 Nov 2026: Gustaf, "några prickar blinkar oavsett".)
// Takes a row of pictures of the map standing still, at several places and depths, with the
// pixel map on and off. docs/prov/blink_diff.py then says where the pictures differ.
// usage (project root): node docs/prov/try_sajt_blink.cjs <address of the site> <folder for pictures>
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const fs = require("fs"), path = require("path");
const address = process.argv[2].replace(/\/$/, ""), out = process.argv[3];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  await page.goto(address + "/", { waitUntil: "load" });
  await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
  await sleep(1500);
  const button = await page.$("#fraga-utforska");
  if (button && await button.isIntersectingViewport()) { await button.click(); await sleep(1800); }
  // what the map itself says it is doing while it stands still
  await page.evaluate(() => {
    const k = window.aiKartan.karta;
    window.__n = { render: 0, data: 0, sourcedata: 0, move: 0 };
    k.on("render", () => (window.__n.render += 1));
    k.on("data", () => (window.__n.data += 1));
    k.on("sourcedata", (e) => { if (e.sourceId === "orgs") window.__n.sourcedata += 1; });
    k.on("move", () => (window.__n.move += 1));
  });
  const places = [
    ["sverige", null],
    ["stockholm-12", [18.07, 59.325, 12.5]],
    ["stockholm-14", [18.06, 59.33, 14.2]],
    ["stockholm-16", [18.063, 59.334, 16]],
    ["goteborg-13", [11.96, 57.705, 13]],
    ["uppsala-12", [17.64, 59.86, 12]],
  ];
  const shoot = async (name) => {
    await page.evaluate(() => (window.__n = { render: 0, data: 0, sourcedata: 0, move: 0 }));
    for (let i = 0; i < 14; i += 1) {
      await page.screenshot({ path: path.join(out, name + "-" + String(i).padStart(2, "0") + ".png"), clip: { x: 432, y: 69, width: 1008, height: 831 } });
      await sleep(170);
    }
    const n = await page.evaluate(() => window.__n);
    console.log(name, JSON.stringify(n));
  };
  for (const [name, at] of places) {
    if (at) await page.evaluate((lng, lat, zoom) => window.aiKartan.karta.jumpTo({ center: [lng, lat], zoom }), ...at);
    await sleep(9000);
    await shoot("pa-" + name);
  }
  await page.click(".pixelbrytare");
  await sleep(4000);
  for (const [name, at] of places.slice(1, 3)) {
    await page.evaluate((lng, lat, zoom) => window.aiKartan.karta.jumpTo({ center: [lng, lat], zoom }), ...at);
    await sleep(7000);
    await shoot("av-" + name);
  }
  await browser.close();
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
