// The organisations without an address in the water: a picture over each city's centre, and one chosen.
// usage (project root): node docs/prov/try_vatten.cjs <address of opensverige.html> <folder for pictures>
const path = require("path");
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const address = process.argv[2], out = process.argv[3];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const PLACES = [["stockholm", 59.3290, 18.0740, 4], ["goteborg", 57.7100, 11.9640, 3], ["malmo", 55.6105, 13.0000, 2.5]];
(async () => {
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  const errors = [];
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message.slice(0, 200)));
  await page.goto(address, { waitUntil: "load" });
  await page.waitForFunction(() => window.kartaDyk && window.kartaDyk.state().loaded && window.kartaProto.state().ready, { timeout: 40000 });
  await sleep(2000);
  for (const [city, lat, lon, mpp] of PLACES) {
    await page.evaluate((c) => window.kartaDyk.to(c), city);
    const t0 = Date.now();
    while (Date.now() - t0 < 20000 && !(await page.evaluate((c) => window.kartaDyk.mode() === "pixel" && window.kartaDyk.state().city === c, city))) await sleep(80);
    await sleep(1200);
    await page.evaluate((lat, lon, mpp) => {
      window.kartaProto.mpp(mpp);
      const d = window.kartaDyk, v = window.kartaViewer, O = window.OpenSeadragon;
      const h = d.probe(lat, lon).pixel, b = v.element.getBoundingClientRect();
      v.viewport.panBy(v.viewport.deltaPointsFromPixels(new O.Point(h[0] - b.width / 2, h[1] - b.height / 2), true), true);
    }, lat, lon, mpp);
    await sleep(5000);
    const s = await page.evaluate(() => window.kartaProto.state());
    console.log(city, "dots without an address drawn:", s.withoutDrawn, "| note:", await page.evaluate(() => document.querySelector(".karta__not").textContent.trim().slice(0, 90)));
    await page.screenshot({ path: path.join(out, "v-" + city + ".jpg"), type: "jpeg", quality: 88 });
  }
  // one of them chosen in the list
  const text = await page.evaluate(() => { const li = Array.from(document.querySelectorAll("#lista .post")).find((el) => /utan adress/.test(el.querySelector(".post__under").textContent) && /Malmö/.test(el.querySelector(".post__under").textContent)); li.querySelector(".post__lank").click(); return li.dataset.id; });
  await sleep(4000);
  console.log("chosen", text, "|", await page.evaluate(() => document.querySelector(".rutor__not").textContent));
  await page.screenshot({ path: path.join(out, "v-vald.jpg"), type: "jpeg", quality: 88 });
  console.log("errors:", JSON.stringify(errors));
  await browser.close();
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
