// The prototype with three cities: islands, the way into each city, an organisation in another
// city chosen from the list, the wheel into Göteborg, and how well the flat map and the pixel map
// agree in each city.
// usage (project root): node docs/prov/try_stader.cjs <address of opensverige.html> <folder for pictures>
const path = require("path");
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const address = process.argv[2], out = process.argv[3];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  const errors = [];
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message.slice(0, 200)));
  page.on("console", (m) => { if (m.type() === "error" && !/404|Failed to load resource/.test(m.text())) errors.push(m.text().slice(0, 160)); });
  const shot = (name) => page.screenshot({ path: path.join(out, name + ".jpg"), type: "jpeg", quality: 86 });
  const state = () => page.evaluate(() => { const d = window.kartaDyk.state(), p = window.kartaProto.state(); return { mode: d.mode, city: d.city, map: p.map, mpp: p.mpp, drawn: p.drawn, chosen: p.chosen, rubrik: document.getElementById("rubrik").textContent }; });
  const waitPixel = async (city, ms) => {
    const t0 = Date.now();
    while (Date.now() - t0 < ms) {
      const s = await page.evaluate(() => ({ mode: window.kartaDyk.mode(), city: window.kartaDyk.state().city }));
      if (s.mode === "pixel" && (!city || s.city === city)) return Date.now() - t0;
      await sleep(60);
    }
    return -1;
  };
  const offsets = () => page.evaluate(() => {
    const box = document.getElementById("karta").getBoundingClientRect();
    return [[0.5, 0.5], [0.15, 0.15], [0.85, 0.15], [0.15, 0.85], [0.85, 0.85]].map(([fx, fy]) => {
      const ll = window.kartaDyk.map.unproject([box.width * fx, box.height * fy]);
      const p = window.kartaDyk.probe(ll.lat, ll.lng);
      return Math.round(Math.hypot(p.pixel[0] - p.flat[0], p.pixel[1] - p.flat[1]) * 10) / 10;
    });
  });
  const pick = (city, withAddress) => page.evaluate((city, withAddress) => {
    const ids = new Set(window.__orgs.filter((o) => o.stad === city && (o.pt === "exakt") === withAddress).map((o) => o.id));
    const li = Array.from(document.querySelectorAll("#lista .post")).find((el) => ids.has(el.dataset.id));
    li.querySelector(".post__lank").click();
    return li.dataset.id;
  }, city, withAddress);

  await page.goto(address, { waitUntil: "load" });
  await page.waitForFunction(() => window.kartaDyk && window.kartaDyk.state().loaded && window.kartaProto.state().ready, { timeout: 40000 });
  await page.evaluate(async () => { window.__orgs = (await (await fetch("opensverige/orgs.json")).json()).orgs; });
  await sleep(2500);
  const d0 = await page.evaluate(() => window.kartaDyk.state());
  console.log("flat map: islands", JSON.stringify(d0.islands), "counts", JSON.stringify(d0.counts), "| rubrik:", (await state()).rubrik);
  await shot("s1-sverige");

  for (const city of ["goteborg", "malmo", "stockholm"]) {
    await page.evaluate((c) => { if (window.kartaDyk.mode() === "pixel") window.kartaDyk.sverige(); }, city);
    const t = Date.now();
    while (Date.now() - t < 6000 && (await page.evaluate(() => window.kartaDyk.mode())) !== "platt") await sleep(60);
    await sleep(1600);
    await page.evaluate((c) => window.kartaDyk.in(null, null, c), city);
    const ms = await waitPixel(city, 14000);
    await sleep(2500);
    const s = await state();
    console.log(city + ": pixel after", ms, "ms", JSON.stringify(s), "| flat vs pixel, px:", JSON.stringify(await offsets()));
    await shot("s2-" + city);
  }

  // in Stockholm: a Göteborg organisation with an address, chosen in the list
  const g = await pick("goteborg", true);
  let ms = await (async () => { const t0 = Date.now(); while (Date.now() - t0 < 4000 && (await page.evaluate(() => window.kartaDyk.mode())) === "pixel") await sleep(50); return waitPixel("goteborg", 16000); })();
  await sleep(3500);
  console.log("Göteborg org from Stockholm:", g, "pixel after", ms, "ms", JSON.stringify(await state()));
  await shot("s3-goteborg-org");
  await page.evaluate(() => document.querySelector("[data-tillbaka]").click());

  // in Göteborg: a Malmö organisation without an address
  const m = await pick("malmo", false);
  ms = await (async () => { const t0 = Date.now(); while (Date.now() - t0 < 4000 && (await page.evaluate(() => window.kartaDyk.mode())) === "pixel") await sleep(50); return waitPixel("malmo", 16000); })();
  await sleep(3500);
  console.log("Malmö org without address from Göteborg:", m, "pixel after", ms, "ms", JSON.stringify(await state()), "|", await page.evaluate(() => (document.querySelector(".rutor__not") || {}).textContent));
  await shot("s4-malmo-kontur");
  await page.evaluate(() => document.querySelector("[data-tillbaka]").click());

  // out, and into Göteborg with the wheel
  await page.evaluate(() => window.kartaDyk.sverige());
  { const t = Date.now(); while (Date.now() - t < 6000 && (await page.evaluate(() => window.kartaDyk.mode())) !== "platt") await sleep(60); }
  await sleep(1800);
  await page.evaluate(() => window.kartaDyk.map.jumpTo({ center: [11.95, 57.72], zoom: 7.5 }));
  await sleep(1200);
  const where = await page.evaluate(() => { const b = document.getElementById("karta").getBoundingClientRect(); const p = window.kartaDyk.map.project([11.97, 57.71]); return [b.left + p.x, b.top + p.y]; });
  await page.mouse.move(where[0], where[1]);
  let ticks = 0;
  while (ticks < 60 && (await page.evaluate(() => window.kartaDyk.mode())) === "platt") { await page.mouse.wheel({ deltaY: -120 }); ticks += 1; await sleep(120); }
  ms = await waitPixel("goteborg", 9000);
  await sleep(2000);
  console.log("wheel into Göteborg:", ticks, "steps, pixel after", ms, "ms", JSON.stringify(await state()));
  await shot("s5-goteborg-hjul");
  console.log("errors:", JSON.stringify(errors.slice(0, 10)));
  await browser.close();
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
