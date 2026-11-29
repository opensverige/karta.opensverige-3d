// Pictures of the figures that are pictures (16 Nov 2026): the Vasa as she sails, heels and sinks,
// and a balloon near, at rest and burning. To look at how his renderings sit in the map.
// usage (project root): node docs/prov/bild_figurer.cjs <address of the site> <folder for pictures> [zoom for the ship]
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const fs = require("fs"), path = require("path");
const address = process.argv[2].replace(/\/$/, ""), out = process.argv[3], shipZoom = Number(process.argv[4] || 16.6);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900, deviceScaleFactor: 2 });
  page.on("pageerror", (e) => console.log("PAGE ERROR", e.message.slice(0, 300)));
  await page.goto(address + "/", { waitUntil: "load" });
  await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
  await sleep(1500);
  const button = await page.$("#fraga-utforska");
  if (button && await button.isIntersectingViewport()) { await button.click(); await sleep(1800); }
  const fold = await page.$("#falla");
  if (fold) { await fold.click(); await sleep(800); }
  const go = (lng, lat, zoom, wait) => page.evaluate((lng, lat, zoom) => { const k = window.aiKartan.karta; k.jumpTo({ center: [lng, lat], zoom: 13.5 }); k.jumpTo({ center: [lng, lat], zoom }); }, lng, lat, zoom).then(() => sleep(wait));
  const life = () => page.evaluate(() => window.aiKartan.pixel.livprov());
  const shot = (name) => page.screenshot({ path: path.join(out, name + ".png") });

  /* the ship */
  await go(18.0935, 59.3203, shipZoom, 9000);
  let l = await life();
  console.log("ship: pictures", JSON.stringify({ ballongbilder: l.ballongbilder, skeppsbild: l.skeppsbild, vasa: l.vasa, mpp: l.mpp }));
  for (let i = 0; i < 15 && (await life()).vasa !== "seglar"; i += 1) await sleep(1000);
  l = await life();
  console.log("ship: set out by herself", l.vasa, "with her picture", l.skeppsbild);
  await sleep(14000);
  await shot("vasa-1-seglar");
  await sleep(18000);
  await shot("vasa-2-seglar");
  for (let i = 0; i < 60 && (await life()).vasa !== "sjunker"; i += 1) await sleep(500);
  await sleep(3500);
  await shot("vasa-3-kranger");
  await sleep(4000);
  await shot("vasa-4-sjunker");
  await sleep(4000);
  await shot("vasa-5-sjunker");
  await sleep(3500);
  await shot("vasa-6-borta");

  /* a balloon */
  await go(18.07, 59.33, 13.9, 8000);
  await shot("ballonger-langt-ute");
  l = await life();
  if (l.ballongIRutan) {
    const at = await page.evaluate((p) => { const m = window.aiKartan.karta.unproject([p.x, p.y]); return { lng: m.lng, lat: m.lat }; }, l.ballongIRutan);
    for (const zoom of [15.2, 17]) {
      await go(at.lng, at.lat, zoom, 6000);
      l = await life();
      await shot("ballong-zoom-" + zoom);
      console.log("balloon at zoom", zoom, JSON.stringify(l.ballongIRutan), "mpp", l.mpp);
    }
    if (l.ballongIRutan) {
      const box = await page.evaluate(() => { const r = window.aiKartan.karta.getContainer().getBoundingClientRect(); return { left: r.left, top: r.top }; });
      await page.mouse.click(box.left + l.ballongIRutan.x, box.top + l.ballongIRutan.y);
      await sleep(900);
      await shot("ballong-eldar");
      console.log("balloon pressed: burning", (await life()).eldar);
    }
  }
  await browser.close();
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
