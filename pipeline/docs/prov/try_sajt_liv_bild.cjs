// Close pictures of what moves in the city, to show (15 Nov 2026).
// usage (project root): node docs/prov/try_sajt_liv_bild.cjs <address of the site> <folder for pictures>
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
  // the panel folded away, so that the map has the whole width
  const fold = await page.$("#falla");
  if (fold) { await fold.click(); await sleep(800); }
  for (const [name, lng, lat, zoom] of [
    ["nara-centralbron", 18.0655, 59.3265, 17.2],
    ["nara-slussen", 18.0725, 59.3215, 16.8],
    ["nara-strommen", 18.082, 59.325, 16.4],
    ["nara-centralen", 18.0575, 59.3305, 16.6],
  ]) {
    await page.evaluate((lng, lat, zoom) => { const k = window.aiKartan.karta; k.jumpTo({ center: [lng, lat], zoom: 13.5 }); k.jumpTo({ center: [lng, lat], zoom }); }, lng, lat, zoom);
    await sleep(15000);
    await page.screenshot({ path: path.join(out, name + ".png") });
    console.log(name, JSON.stringify(await page.evaluate(() => { const l = window.aiKartan.pixel.livprov(); return { mpp: l.mpp, bilarIRutan: l.bilarIRutan, tag: l.tag, farjor: l.farjor, batar: l.batar, flockar: l.flockar }; })));
  }
  await browser.close();
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
