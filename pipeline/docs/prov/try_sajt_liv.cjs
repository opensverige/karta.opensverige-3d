// The pixel map in the site: what moves in the city (15 Nov 2026, Gustaf: "Nu vill vi ha trafik
// och fåglar, allt det där").
//   1 close in Stockholm: the roads have come, cars drive, birds fly, trains, ferries and boats are there,
//     and the trees and the water move
//   2 the canvas holds drawn things, and they are elsewhere a second later
//   3 it follows the map: drawn again in the map's own frame while the map is dragged
//   4 far out, in another town, with the pixel map off: nothing drawn, nothing running
//   5 a chosen house: the traffic is toned with the city
//   6 Göteborg and Malmö; phone width; a visitor who asked for less motion gets none
// usage (project root): node docs/prov/try_sajt_liv.cjs <address of the site> <folder for pictures> [file with a share link]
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
  let page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  const errors = [], asked = [];
  const listen = (p) => {
    p.on("pageerror", (e) => errors.push(e.message.slice(0, 200)));
    p.on("request", (r) => { if (/\/liv\//.test(r.url())) asked.push(r.url().replace(/^.*\/liv\//, "")); });
  };
  listen(page);
  if (share) await page.goto(share, { waitUntil: "load" });
  const open = async (query) => {
    await page.goto(address + "/" + (query || ""), { waitUntil: "load" });
    await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
    await sleep(1500);
    const button = query ? null : await page.$("#fraga-utforska");
    if (button && await button.isIntersectingViewport()) { await button.click(); await sleep(1800); }
  };
  // in two jumps: one jump from the whole country to deep in a city stops at the map's usual depth
  const go = (lng, lat, zoom, wait) => page.evaluate((lng, lat, zoom) => { const k = window.aiKartan.karta; k.jumpTo({ center: [lng, lat], zoom: Math.min(zoom, 13.5) }); k.jumpTo({ center: [lng, lat], zoom }); }, lng, lat, zoom).then(() => sleep(wait || 5000));
  const life = () => page.evaluate(() => window.aiKartan.pixel.livprov());
  // what the canvas with the cars holds: how many pixels are drawn, and a fingerprint of where
  const canvas = () => page.evaluate(() => {
    const c = document.querySelector("canvas.pixelliv:not(.pixelliv--punkter)");
    if (!c) return null;
    const d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data;
    let n = 0, sum = 0;
    for (let i = 3; i < d.length; i += 4) if (d[i] > 40) { n += 1; sum = (sum + (i >> 2) * 31) % 1000000007; }
    const s = getComputedStyle(c);
    return { drawn: n, print: sum, w: c.width, h: c.height, filter: s.filter, opacity: s.opacity };
  });

  /* 1 */
  await open();
  await go(18.063, 59.334, 15.6, 14000);
  let l = await life();
  say("1 close in Stockholm: on, the roads have come, cars drive", !!l && l.pa && l.stad === "stockholm" && l.vagar > 20000 && l.bilar > 40 && l.bilarIRutan > 10, JSON.stringify(l));
  say("1 birds, and the trees and the water move", !!l && l.flockar >= 1 && l.punkter === true && l.punktritningar > 30);
  say("1 the networks came packed, from the picture service", ["norr-roads.bin.gz", "norr-rails.bin.gz", "norr-ferries.bin.gz", "norr-water.png"].every((f) => asked.includes(f)), JSON.stringify(asked));
  await page.screenshot({ path: path.join(out, "1-stockholm-nara.png") });
  // over the water by the quays: boats, ferries
  await go(18.09, 59.322, 15.2, 12000);
  l = await life();
  say("1 over the water: boats or ferries", !!l && l.vatten === true && l.batar + l.farjor > 0, JSON.stringify({ batar: l.batar, batmal: l.batmal, farjor: l.farjor, farjemal: l.farjemal, tag: l.tag }));
  await page.screenshot({ path: path.join(out, "1-stockholm-vatten.png") });
  // by the central station: trains
  await go(18.057, 59.331, 15.2, 12000);
  l = await life();
  say("1 by the central station: trains", !!l && l.spar > 500 && l.tag > 0, JSON.stringify({ tag: l.tag, tagmal: l.tagmal, spar: l.spar }));
  await page.screenshot({ path: path.join(out, "1-stockholm-centralen.png") });

  /* 2 */
  const a = await canvas();
  await sleep(1200);
  const b = await canvas();
  say("2 the canvas holds drawn things, and they have moved a second later", !!a && !!b && a.drawn > 300 && b.drawn > 300 && a.print !== b.print, JSON.stringify([a, b]));
  say("2 the pace: frames come at least 40 a second", l.rutaMs < 25, "frame " + l.rutaMs + " ms, own work " + l.arbeteMs + " ms, level " + l.niva);

  /* 3 */
  const before = (await life()).ritat;
  await page.mouse.move(900, 500);
  await page.mouse.down();
  for (let i = 1; i <= 20; i += 1) { await page.mouse.move(900 - i * 12, 500 + i * 5); await sleep(30); }
  await page.mouse.up();
  await sleep(600);
  const after = (await life()).ritat;
  say("3 dragged: drawn again in the map's own frame", after.medKartan - before.medKartan >= 10, JSON.stringify({ before, after }));

  /* 4 */
  await go(18.07, 59.325, 11.3, 6000);
  l = await life();
  let c = await canvas();
  say("4 the whole city in the picture: no cars drawn", !!l && l.pa && l.bilar === 0 && c.drawn === 0, JSON.stringify({ mpp: l.mpp, bilar: l.bilar, drawn: c.drawn }));
  await go(17.64, 59.86, 12, 6000);
  l = await life();
  c = await canvas();
  say("4 in Uppsala: nothing runs, nothing drawn", !!l && !l.pa && c.drawn === 0, JSON.stringify({ pa: l.pa, drawn: c.drawn }));
  await go(18.063, 59.334, 15.6, 9000);
  await page.click(".pixelbrytare");
  await sleep(3500);
  l = await life();
  c = await canvas();
  say("4 the pixel map off: nothing runs, nothing drawn", !!l && !l.pa && c.drawn === 0, JSON.stringify({ pa: l.pa, drawn: c.drawn }));
  await page.click(".pixelbrytare");
  await sleep(1500);
  await go(18.063, 59.334, 15.6, 9000);
  l = await life();
  say("4 on again: cars again", !!l && l.pa && l.bilar > 40, JSON.stringify({ pa: l.pa, bilar: l.bilar }));

  /* 5 */
  await open("?org=ai-vision-sweden");
  await sleep(14000);
  l = await life();
  c = await canvas();
  const under = await page.evaluate(() => getComputedStyle(document.querySelector(".pixelliv--punkter")).display);
  say("5 a chosen house: the traffic is toned with the city, the trees stand still", !!l && l.pa && /grayscale/.test(c.filter) && Number(c.opacity) < 1 && under === "none", JSON.stringify({ filter: c.filter, opacity: c.opacity, under, bilar: l.bilar }));
  await page.screenshot({ path: path.join(out, "5-valt-hus.png") });

  /* 6 */
  await open();
  await go(11.967, 57.707, 15.4, 14000);
  l = await life();
  say("6 Göteborg: cars", !!l && l.pa && l.stad === "goteborg" && l.vagar > 20000 && l.bilar > 30, JSON.stringify({ stad: l.stad, vagar: l.vagar, bilar: l.bilar, tag: l.tag, batar: l.batar }));
  await page.screenshot({ path: path.join(out, "6-goteborg.png") });
  await go(13.0, 55.605, 15.4, 14000);
  l = await life();
  say("6 Malmö: cars", !!l && l.pa && l.stad === "malmo" && l.vagar > 8000 && l.bilar > 20, JSON.stringify({ stad: l.stad, vagar: l.vagar, bilar: l.bilar, tag: l.tag, batar: l.batar }));
  await page.screenshot({ path: path.join(out, "6-malmo.png") });

  await page.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true, deviceScaleFactor: 2 });
  await sleep(2500);
  await open();
  await go(18.063, 59.334, 15.6, 14000);
  l = await life();
  c = await canvas();
  say("6 phone width: cars, drawn", !!l && l.pa && l.bilar > 10 && c.drawn > 100, JSON.stringify({ niva: l.niva, bilar: l.bilar, rutaMs: l.rutaMs, drawn: c.drawn }));
  await page.screenshot({ path: path.join(out, "6-telefon.png") });

  // a visitor who has asked for less motion
  await page.close();
  page = await browser.newPage();
  listen(page);
  asked.length = 0;
  await page.setViewport({ width: 1440, height: 900 });
  await page.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: "reduce" }]);
  if (share) await page.goto(share, { waitUntil: "load" });
  await open();
  await go(18.063, 59.334, 15.6, 10000);
  l = await life();
  const canvases = await page.evaluate(() => document.querySelectorAll(".pixelliv").length);
  say("6 less motion asked for: nothing moves, nothing fetched for it", l === null && canvases === 0 && asked.length === 0, JSON.stringify({ l, canvases, asked }));

  say("no page errors", errors.length === 0, JSON.stringify(errors));
  console.log(results.every(Boolean) ? "ALL OK (" + results.length + ")" : "FAILED: " + results.filter((r) => !r).length + " of " + results.length);
  await browser.close();
  process.exit(results.every(Boolean) ? 0 : 1);
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
