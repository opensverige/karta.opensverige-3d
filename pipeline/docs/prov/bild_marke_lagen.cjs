// Pictures of the creator's mark in the states a reviewer pointed at (16 Nov 2026): the landing
// screen on a wide screen and on a phone, and a small phone inside a city.
// usage (project root): node docs/prov/bild_marke_lagen.cjs <address> <folder>
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const fs = require("fs"), path = require("path");
const address = process.argv[2].replace(/\/$/, ""), out = process.argv[3];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist"] });
  const mark = (page) => page.evaluate(() => {
    const m = document.querySelector(".skaparmarke"); if (!m) return null;
    const r = m.getBoundingClientRect(), s = getComputedStyle(m);
    const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    const rect = (q) => { const e = document.querySelector(q); if (!e) return null; const b = e.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top), Math.round(b.right), Math.round(b.bottom)]; };
    return { display: s.display, box: [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)], onTop: top ? (top.closest(".skaparmarke") ? "the mark" : (top.className || top.tagName).toString().slice(0, 60)) : null, lage: document.documentElement.dataset.fragelage, buttons: rect(".kartknappar"), sources: rect(".maplibregl-ctrl-bottom-right"), clear: rect(".rensapill"), entrance: rect(".ingang") };
  });
  for (const [name, w, h, phone] of [["hem-bred", 1440, 900, false], ["hem-telefon", 390, 844, true], ["stad-liten-telefon", 360, 640, true]]) {
    const page = await browser.newPage();
    await page.setViewport({ width: w, height: h, isMobile: phone, hasTouch: phone, deviceScaleFactor: phone ? 2 : 1 });
    await page.goto(address + "/", { waitUntil: "load" });
    await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
    await sleep(3500);
    if (name.startsWith("stad")) {
      const button = await page.$("#fraga-utforska");
      if (button && await button.isIntersectingViewport()) { await button.click(); await sleep(1800); }
      await page.evaluate(() => { const k = window.aiKartan.karta; k.jumpTo({ center: [18.066, 59.329], zoom: 13.5 }); k.jumpTo({ center: [18.066, 59.329], zoom: 15.5 }); });
      await sleep(7000);
    }
    console.log(name, JSON.stringify(await mark(page)));
    await page.screenshot({ path: path.join(out, name + ".png") });
    await page.close();
  }
  await browser.close();
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
