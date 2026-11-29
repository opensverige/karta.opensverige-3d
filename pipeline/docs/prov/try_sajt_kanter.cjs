// The pixel map in the site, at its hard places, as pictures to look at: the opening as it
// opens, a city's edge deep in, the way out past the edge, the source line, a phone with the message.
// usage (project root): node docs/prov/try_sajt_kanter.cjs <address of the site> <folder for pictures>
const path = require("path");
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const address = process.argv[2], out = process.argv[3];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const open = async (viewport) => {
    const context = await browser.createBrowserContext(), page = await context.newPage();
    await page.setViewport(viewport);
    page.on("pageerror", (e) => console.log("pageerror:", e.message.slice(0, 200)));
    await page.goto(address, { waitUntil: "load" });
    await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
    await sleep(1500);
    const button = await page.$("#fraga-utforska");
    if (button && await button.isIntersectingViewport()) { await (viewport.isMobile ? button.tap() : button.click()); await sleep(1800); }
    return page;
  };
  const go = (page, lng, lat, zoom, wait) => page.evaluate((lng, lat, zoom) => { const k = window.aiKartan.karta; k.jumpTo({ center: [lng, lat] }); k.jumpTo({ zoom }); }, lng, lat, zoom).then(() => sleep(wait || 3500));
  const st = (page) => page.evaluate(() => { const k = window.aiKartan.karta, c = k.getCenter(); return { zoom: +k.getZoom().toFixed(2), pitch: +k.getPitch().toFixed(1), bearing: +k.getBearing().toFixed(1), lat: +c.lat.toFixed(4), lng: +c.lng.toFixed(4), open: window.aiKartan.pixel.tillstand().filter((t) => t.glugg > 0).map((t) => t.stad + " " + t.glugg.toFixed(2)).join() }; });
  const shot = (page, name) => page.screenshot({ path: path.join(out, name + ".jpg"), type: "jpeg", quality: 84 });

  const page = await open({ width: 1440, height: 900 });
  // the opening as it opens: four scales around it
  for (const [i, zoom] of [9.2, 9.45, 9.6, 9.8].entries()) { await go(page, 18.06, 59.33, zoom, i ? 2200 : 4500); console.log("opening", JSON.stringify(await st(page))); await shot(page, "kant-1-glugg-" + (i + 1)); }
  // deep in at the northern edge of Stockholm's picture, then stepping north past it
  const edge = await page.evaluate(() => fetch("https://pixelkarta.gustaf-garnow.workers.dev/v1/karta.json").then((r) => r.json()).then((f) => f.cities[0].map));
  for (const [i, lat] of [59.4155, 59.4185, 59.4215, 59.4260, 59.4400].entries()) { await go(page, 17.93, lat, 15.5, i ? 2500 : 5000); console.log("north edge", JSON.stringify(await st(page))); await shot(page, "kant-2-norr-" + (i + 1)); }
  // a wheel out from deep in the middle of the city, all the way
  await go(page, 18.07, 59.325, 16, 4000);
  const b = await page.evaluate(() => { const r = window.aiKartan.karta.getCanvas().getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; });
  await page.mouse.move(b[0], b[1]);
  for (let i = 0; i < 30; i++) { await page.mouse.wheel({ deltaY: 220 }); await sleep(150); if (i % 6 === 5) { console.log("wheel out", JSON.stringify(await st(page))); await shot(page, "kant-3-ut-" + ((i + 1) / 6)); } }
  // the source line: opened, as a visitor would
  await go(page, 18.07, 59.325, 12.5, 4000);
  console.log("source line:", await page.evaluate(() => { const el = document.querySelector(".maplibregl-ctrl-attrib-inner"); return el ? el.textContent.trim() : null; }));
  // the map cannot be turned by hand while the pixel map is on
  await page.mouse.move(b[0], b[1]);
  await page.mouse.down({ button: "right" });
  await page.mouse.move(b[0] + 160, b[1] + 60, { steps: 6 });
  await page.mouse.up({ button: "right" });
  await sleep(600);
  console.log("after a right-button drag:", JSON.stringify(await st(page)));

  const phone = await open({ width: 390, height: 844, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
  await go(phone, 18.07, 59.325, 12.5, 5000);
  await phone.tap(".pixelbrytare");
  await sleep(900);
  await shot(phone, "kant-4-telefon-besked");
  console.log("phone, off:", JSON.stringify(await st(phone)));
  await browser.close();
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
