// The pixel map in the site's preview at Vercel (the build of a pull request), as a visitor meets it.
// The preview is behind Vercel's login, so the first address is a share link (it sets a cookie);
// after that the plain address is used, as the page's own requests to the picture service must
// come from the preview's host.
//   1 the build has the pixel map in it, and the picture service lets the preview in
//   2 each city: an island far out, the pixel city close in, the map leaning at 45
//   3 a sweep of the wheel goes deep over a city
//   4 the off button lays the map flat, and on again brings the city back
//   5 phone width
// usage (project root): node docs/prov/try_forhandsvisning.cjs <file with the share link> <folder for pictures>
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const fs = require("fs"), path = require("path");
const share = fs.readFileSync(process.argv[2], "utf8").trim(), out = process.argv[3];
const address = share.split("?")[0];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const results = [];
  const say = (name, ok, more) => { results.push(ok); console.log((ok ? "ok   " : "FAIL ") + name + (more ? "  " + more : "")); };
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  const errors = [], service = [];
  page.on("pageerror", (e) => errors.push(e.message.slice(0, 200)));
  page.on("response", (r) => { if (/workers\.dev/.test(r.url())) service.push(r.status()); });
  await page.goto(share, { waitUntil: "load" });
  await page.goto(address, { waitUntil: "load" });
  const host = await page.evaluate(() => location.host);
  say("0 the preview opens (not the login page)", host === new URL(address).host, host);
  const there = await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 }).then(() => true, () => false);
  say("1 the build has the pixel map in it", there);
  if (!there) { await page.screenshot({ path: path.join(out, "utan-pixelkarta.png") }); console.log("FAILED"); await browser.close(); process.exit(1); }
  await sleep(1500);
  const button = await page.$("#fraga-utforska");
  if (button && await button.isIntersectingViewport()) { await button.click(); await sleep(1800); }
  const go = (lng, lat, zoom, wait) => page.evaluate((lng, lat, zoom) => { const k = window.aiKartan.karta; k.jumpTo({ center: [lng, lat] }); k.jumpTo({ zoom }); }, lng, lat, zoom).then(() => sleep(wait || 4000));
  const st = () => page.evaluate(() => { const k = window.aiKartan.karta, b = document.querySelector(".pixelbrytare"); return { zoom: +k.getZoom().toFixed(2), pitch: +k.getPitch().toFixed(1), on: window.aiKartan.pixel.pa(), open: window.aiKartan.pixel.tillstand().filter((t) => t.glugg > 0.99).map((t) => t.stad).join(), button: !!b, islands: ["stockholm", "goteborg", "malmo"].filter((s) => { try { return !!k.getLayer("pixelo-" + s); } catch (e) { return false; } }).join() }; });
  // how much of the map's own canvas is rubbed clear in the middle: that is where the pixel city shows through
  const clear = () => page.evaluate(() => new Promise((resolve) => { const k = window.aiKartan.karta, src = k.getCanvas(), c = document.createElement("canvas"); c.width = 64; c.height = 64; k.once("render", () => { const g = c.getContext("2d"); g.drawImage(src, src.width / 2 - 200, src.height / 2 - 200, 400, 400, 0, 0, 64, 64); const d = g.getImageData(0, 0, 64, 64).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] < 20) n += 1; resolve(n / (64 * 64)); }); k.triggerRepaint(); }));

  await go(15.5, 60.5, 5, 3000);
  const far = await st();
  say("1 far out: three islands, the map flat, the off button there", far.islands === "stockholm,goteborg,malmo" && far.pitch === 0 && far.button && far.on, JSON.stringify(far));
  await page.screenshot({ path: path.join(out, "1-langt-ute.png") });

  const cities = [["stockholm", 18.07, 59.325], ["goteborg", 11.967, 57.707], ["malmo", 13.0, 55.605]];
  for (const [name, lng, lat] of cities) {
    await go(lng, lat, 12.5, 6000);
    const s = await st(), share = await clear();
    say("2 " + name + ": the pixel city, the map leaning at 45", s.pitch === 45 && s.open === name && share > 0.5, JSON.stringify(s) + ", rubbed clear in the middle: " + share.toFixed(2));
    await page.screenshot({ path: path.join(out, "2-" + name + ".png") });
  }
  say("1 the picture service lets the preview in", service.length > 20 && service.every((c) => c === 200 || c === 304), service.length + " answers, not 200: " + service.filter((c) => c !== 200 && c !== 304).length);

  // 3 the wheel, from outside Stockholm
  await go(18.07, 59.325, 8.5, 2500);
  const at = await page.evaluate(() => { const r = window.aiKartan.karta.getCanvas().getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; });
  await page.mouse.move(at[0], at[1]);
  const t0 = Date.now();
  while (Date.now() - t0 < 9000) { await page.mouse.wheel({ deltaY: -80 }); await sleep(25); }
  await sleep(4000);
  const deep = await st();
  say("3 a sweep of the wheel over Stockholm goes deep", deep.zoom > 18.5 && deep.pitch === 45 && deep.open === "stockholm", JSON.stringify(deep));
  await page.screenshot({ path: path.join(out, "3-djupt.png") });

  // 4 off and on
  await go(18.07, 59.325, 12.5, 4000);
  await page.click(".pixelbrytare");
  await sleep(3000);
  const off = await st();
  say("4 the off button: flat, the pixel map off", !off.on && off.pitch === 0, JSON.stringify(off));
  await page.screenshot({ path: path.join(out, "4-av.png") });
  await page.click(".pixelbrytare");
  await sleep(5000);
  const on = await st();
  say("4 on again: the pixel city back", on.on && on.pitch === 45 && on.open === "stockholm", JSON.stringify(on));

  // 5 phone width
  await page.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true, deviceScaleFactor: 2 });
  await page.goto(address, { waitUntil: "load" });
  await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
  await sleep(1500);
  const b2 = await page.$("#fraga-utforska");
  if (b2 && await b2.isIntersectingViewport()) { await b2.tap(); await sleep(1800); }
  await go(18.07, 59.325, 12.5, 7000);
  const phone = await st();
  say("5 phone width: the pixel city", phone.pitch === 45 && phone.open === "stockholm" && phone.button, JSON.stringify(phone));
  await page.screenshot({ path: path.join(out, "5-telefon.png") });

  say("no page errors", errors.length === 0, JSON.stringify(errors));
  console.log(results.every(Boolean) ? "ALL OK (" + results.length + ")" : "FAILED: " + results.filter((r) => !r).length + " of " + results.length);
  await browser.close();
  process.exit(results.every(Boolean) ? 0 : 1);
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
