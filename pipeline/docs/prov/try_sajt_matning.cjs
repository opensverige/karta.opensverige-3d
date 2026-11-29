// A measurement, not a trial: how long a car is seen before it is gone, and why (16 Nov 2026,
// Gustaf: "de fade:ar iväg för snabbt, man ska nästan följa den"). Needs the temporary counters
// in liv.ts (window.__livstat).
// usage (project root): node docs/prov/try_sajt_matning.cjs <address of the site> [seconds per place]
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const address = process.argv[2].replace(/\/$/, ""), seconds = Number(process.argv[3] || 45);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  page.on("pageerror", (e) => console.log("PAGE ERROR", e.message.slice(0, 200)));
  await page.goto(address + "/", { waitUntil: "load" });
  await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
  await sleep(1500);
  const button = await page.$("#fraga-utforska");
  if (button && await button.isIntersectingViewport()) { await button.click(); await sleep(1800); }
  for (const [name, lng, lat, zoom] of [
    ["norrmalm 16.4", 18.063, 59.334, 16.4],
    ["norrmalm 15.2", 18.063, 59.334, 15.2],
    ["centralbron 17.2", 18.0655, 59.3265, 17.2],
    ["goteborg 16.2", 11.972, 57.707, 16.2],
  ]) {
    await page.evaluate((lng, lat, zoom) => { const k = window.aiKartan.karta; k.jumpTo({ center: [lng, lat], zoom: 13.5 }); k.jumpTo({ center: [lng, lat], zoom }); }, lng, lat, zoom);
    await sleep(12000);
    await page.evaluate(() => { window.__livstat = { lopp: [] }; });
    await sleep(seconds * 1000);
    const r = await page.evaluate(() => {
      const runs = (window.__livstat || { lopp: [] }).lopp;
      const by = {};
      for (const [d, why] of runs) (by[why] ||= []).push(d);
      const q = (a, f) => { const s = [...a].sort((x, y) => x - y); return s.length ? Math.round(s[Math.floor(f * (s.length - 1))] * 10) / 10 : null; };
      const all = runs.map((x) => x[0]);
      const out = { runs: all.length, median: q(all, 0.5), p25: q(all, 0.25), p75: q(all, 0.75), p90: q(all, 0.9) };
      for (const why in by) out[why] = by[why].length + " (median " + q(by[why], 0.5) + " s)";
      const l = window.aiKartan.pixel.livprov();
      return { ...out, mpp: l.mpp, cars: l.bilar, inView: l.bilarIRutan, trains: l.tag };
    });
    console.log(name, JSON.stringify(r));
  }
  await browser.close();
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
