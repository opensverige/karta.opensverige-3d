// The moving layer in each city: cars, trains and trams, ferries and boats, close in at a busy place.
// usage (project root): node docs/prov/try_trafik.cjs <address of opensverige.html> <folder for pictures>
const path = require("path");
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const address = process.argv[2], out = process.argv[3];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const PLACES = [
  ["goteborg", "lilla-bommen", 57.7110, 11.9690],
  ["goteborg", "brunnsparken", 57.7065, 11.9680],
  ["malmo", "centralen", 55.6085, 13.0010],
  ["stockholm", "slussen", 59.3195, 18.0720],
];

(async () => {
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  const errors = [], missing = [];
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message.slice(0, 200)));
  page.on("response", (r) => { if (/\/life\//.test(r.url()) && r.status() >= 400) missing.push(r.status() + " " + r.url().split("/life/")[1]); });
  await page.goto(address, { waitUntil: "load" });
  await page.waitForFunction(() => window.kartaDyk && window.kartaDyk.state().loaded && window.kartaProto.state().ready, { timeout: 40000 });
  await sleep(2000);
  for (const [city, name, lat, lon] of PLACES) {
    await page.evaluate((c) => window.kartaDyk.to(c), city);
    const t0 = Date.now();
    while (Date.now() - t0 < 20000 && !(await page.evaluate((c) => window.kartaDyk.mode() === "pixel" && window.kartaDyk.state().city === c, city))) await sleep(80);
    await sleep(1500);
    await page.evaluate((lat, lon) => {
      window.kartaProto.mpp(1.2);
      const d = window.kartaDyk, v = window.kartaViewer, OSD = window.OpenSeadragon;
      const here = d.probe(lat, lon).pixel, box = v.element.getBoundingClientRect();
      v.viewport.panBy(v.viewport.deltaPointsFromPixels(new OSD.Point(here[0] - box.width / 2, here[1] - box.height / 2), true), true);
    }, lat, lon);
    await sleep(9000);   // the networks load on zooming in, and the traffic fills the picture
    const s = await page.evaluate(() => { const s = window.kartaLiv.state(); return { on: s.on, quality: s.quality, frameMs: s.frameMs, cars: s.cars, carsInPicture: s.carsInPicture, roads: s.roads, more: s.more }; });
    console.log(city, name, JSON.stringify(s));
    await page.screenshot({ path: path.join(out, "t-" + city + "-" + name + ".jpg"), type: "jpeg", quality: 88 });
  }
  console.log("missing life files:", JSON.stringify(missing.slice(0, 10)));
  console.log("errors:", JSON.stringify(errors.slice(0, 10)));
  await browser.close();
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
