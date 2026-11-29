// The pixel map in the site: those without an address afloat in the water, and the chosen
// organisation's house drawn out (15 Nov 2026, after Gustaf missed both in the preview).
//   1 in a pixel city those without an exact address stand in the water, not in the municipality's grid
//   2 switched off they stand in the grid again, and on again in the water
//   3 choosing one with an address: the map goes close, the city is toned, the house is in colour with a line round it
//   4 dropping the choice: the city in colour again, nothing left of the house's line
//   5 choosing one without an address: the map goes to its place in the water, and the detail view says so
//   6 the other two cities, and phone width
// usage (project root): node docs/prov/try_sajt_hus.cjs <address of the site> <folder for pictures> [file with a share link]
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const fs = require("fs"), path = require("path");
const address = process.argv[2].replace(/\/$/, ""), out = process.argv[3];
const share = process.argv[4] ? fs.readFileSync(process.argv[4], "utf8").trim() : null;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const results = [];
  const say = (name, ok, more) => { results.push(ok); console.log((ok ? "ok   " : "FAIL ") + name + (more ? "  " + more : "")); };
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message.slice(0, 200)));
  if (share) await page.goto(share, { waitUntil: "load" });
  const open = async (query) => {
    await page.goto(address + "/" + (query || ""), { waitUntil: "load" });
    await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
    await sleep(1500);
    // the first screen's way on to the map; with an organisation chosen the detail view lies over it
    const button = query ? null : await page.$("#fraga-utforska");
    if (button && await button.isIntersectingViewport()) { await button.click(); await sleep(1800); }
  };
  const go = (lng, lat, zoom, wait) => page.evaluate((lng, lat, zoom) => { const k = window.aiKartan.karta; k.jumpTo({ center: [lng, lat], zoom }); }, lng, lat, zoom).then(() => sleep(wait || 4500));
  // the organisations as the map's own source has them, by municipality and kind of place
  const dots = (codes) => page.evaluate((codes) => {
    const k = window.aiKartan.karta, seen = {}, n = { vatten: 0, kommun: 0, exakt: 0 };
    for (const f of k.querySourceFeatures("orgs")) { const p = f.properties; if (seen[p.id] || !codes.includes(p.k)) continue; seen[p.id] = 1; n[p.pt] = (n[p.pt] || 0) + 1; }
    const b = k.getCanvas().getBoundingClientRect();
    return { ...n, ringsDrawn: k.queryRenderedFeatures([[0, 0], [b.width, b.height]], { layers: ["punkter-vatten"] }).length, areaLabels: k.queryRenderedFeatures([[0, 0], [b.width, b.height]], { layers: ["kommun-yta-namn"] }).filter((f) => codes.includes(f.properties.kod)).length };
  }, codes);
  const st = () => page.evaluate(() => { const k = window.aiKartan.karta, c = k.getCenter(); return { zoom: +k.getZoom().toFixed(2), pitch: +k.getPitch().toFixed(1), lng: +c.lng.toFixed(4), lat: +c.lat.toFixed(4), open: window.aiKartan.pixel.tillstand().filter((t) => t.glugg > 0.99).map((t) => t.stad).join(), hus: window.aiKartan.pixel.husprov(), toned: !!document.querySelector(".pixelstad--tonad") }; });
  // what the house canvas holds: how much is drawn in all, and how much of it is the cream of the line
  const drawn = () => page.evaluate(() => { const c = document.querySelector(".pixelhus"), d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data; let all = 0, cream = 0, dark = 0; for (let i = 0; i < d.length; i += 4) { if (d[i + 3] < 128) continue; all += 1; if (d[i] > 245 && d[i + 1] > 243 && d[i + 2] > 238) cream += 1; else if (d[i] < 40 && d[i + 1] < 40 && d[i + 2] < 40) dark += 1; } return { all, cream, dark, w: c.width, h: c.height }; });

  /* 1, 2 */
  await open();
  await go(18.07, 59.325, 12.5, 6000);
  const STHLM = ["0180", "0184", "0183", "0182"];
  let d = await dots(STHLM), s = await st();
  say("1 Stockholm: those without an address stand in the water, none in the grid", s.open === "stockholm" && d.vatten > 50 && d.kommun === 0 && d.exakt > 50 && d.ringsDrawn > 20 && d.areaLabels === 0, JSON.stringify(d));
  const afloat = d.vatten; // as many as the site's data has without an address in Stockholm's municipalities: it changes with the data
  await page.screenshot({ path: path.join(out, "1-stockholm-vatten.png") });
  await go(18.045, 59.322, 14.2, 6000);
  await page.screenshot({ path: path.join(out, "1-stockholm-vatten-nara.png") });
  await go(18.07, 59.325, 12.5, 4000);
  await page.click(".pixelbrytare");
  await sleep(3500);
  d = await dots(STHLM);
  say("2 switched off: in the municipality's grid again, with its area and label", d.vatten === 0 && d.kommun === afloat && d.ringsDrawn === 0 && d.areaLabels > 0, JSON.stringify(d));
  await page.screenshot({ path: path.join(out, "2-av.png") });
  await page.click(".pixelbrytare");
  await sleep(5000);
  d = await dots(STHLM);
  say("2 on again: in the water again", d.vatten === afloat && d.kommun === 0, JSON.stringify(d));

  /* 3, 4 */
  await open("?org=ai-vision-sweden");
  await sleep(9000);
  s = await st();
  let c = await drawn();
  const r = s.hus.ruta;
  say("3 one with an address chosen: close in, the city toned, the house drawn", s.open === "stockholm" && s.zoom > 15 && s.hus.vald === "ai-vision-sweden" && s.hus.tonad && s.toned && s.hus.ritat && !!r && r.x > 0 && r.y > 0 && r.x + r.b < 1440 && r.y + r.h < 900, JSON.stringify(s));
  say("3 the house canvas: the house's own colours, a cream line and a dark line round it", c.all > 4000 && c.cream > 800 && c.dark > 500 && c.all - c.cream - c.dark > 3000, JSON.stringify(c));
  await page.screenshot({ path: path.join(out, "3-valt-hus.png") });
  // pulled out a little: still drawn, in step with the map
  await page.evaluate(() => window.aiKartan.karta.jumpTo({ zoom: 14 }));
  await sleep(4000);
  await page.screenshot({ path: path.join(out, "3-valt-hus-langre-ut.png") });
  const s3 = await st();
  say("3 further out the house is still drawn", s3.hus.ritat && s3.toned, JSON.stringify(s3.hus));
  await page.evaluate(() => { const b = document.querySelector("#detalj-tillbaka, .detalj__tillbaka, [data-stang-detalj]"); if (b) b.click(); else history.back(); });
  await sleep(2500);
  s = await st(); c = await drawn();
  say("4 the choice dropped: the city in colour, the house canvas empty", !s.toned && !s.hus.tonad && s.hus.vald === null && c.all === 0, JSON.stringify(s.hus) + " " + JSON.stringify(c));
  await page.screenshot({ path: path.join(out, "4-slappt.png") });

  /* 5 */
  await open("?org=6g-ai-sweden");
  await sleep(8000);
  s = await st();
  const note = await page.evaluate(() => (document.querySelector("#vy-detalj .rutor__not") || {}).textContent || "");
  const place = await page.evaluate(() => window.aiKartan.pixel.vatten("6g-ai-sweden"));
  say("5 one without an address chosen: the map at its place in the water, and the detail view says so", !!place && Math.abs(s.lng - place.lng) < 0.01 && Math.abs(s.lat - place.lat) < 0.01 && s.zoom > 13.4 && !s.toned && /flyter i vattnet/.test(note), JSON.stringify({ zoom: s.zoom, lng: s.lng, lat: s.lat, place, note }));
  await page.screenshot({ path: path.join(out, "5-vald-i-vattnet.png") });

  /* 6 */
  await open();
  await go(11.94, 57.705, 13, 7000);
  d = await dots(["1480"]);
  say("6 Göteborg: 22 in the water", d.vatten === 22 && d.kommun === 0, JSON.stringify(d));
  await page.screenshot({ path: path.join(out, "6-goteborg.png") });
  await go(12.99, 55.61, 13.5, 7000);
  d = await dots(["1280"]);
  say("6 Malmö: 6 in the water", d.vatten === 6 && d.kommun === 0, JSON.stringify(d));
  await page.screenshot({ path: path.join(out, "6-malmo.png") });
  // outside the pixel cities nothing has moved: Uppsala's stand in their grid
  await go(17.64, 59.86, 12, 4000);
  d = await dots(["0380"]);
  say("6 outside the pixel cities they stand as before", d.vatten === 0 && d.kommun > 0, JSON.stringify(d));

  await page.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true, deviceScaleFactor: 2 });
  await sleep(2500);   // the page loads again when it becomes a phone
  await open("?org=ai-vision-sweden");
  await sleep(9000);
  s = await st();
  say("6 phone width: the chosen house drawn", s.hus.ritat && s.toned, JSON.stringify(s.hus));
  await page.screenshot({ path: path.join(out, "6-telefon-hus.png") });

  say("no page errors", errors.length === 0, JSON.stringify(errors));
  console.log(results.every(Boolean) ? "ALL OK (" + results.length + ")" : "FAILED: " + results.filter((r) => !r).length + " of " + results.length);
  await browser.close();
  process.exit(results.every(Boolean) ? 0 : 1);
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
