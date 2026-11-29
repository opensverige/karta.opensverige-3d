// The switch for the pixel map at phone width: there, on screen, not under another button.
// usage (project root): node docs/prov/try_av_mobil.cjs <address of opensverige.html> <folder for pictures>
const path = require("path");
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const address = process.argv[2], out = process.argv[3];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 390, height: 844, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
  await page.goto(address, { waitUntil: "load" });
  await page.waitForFunction(() => window.kartaDyk && window.kartaDyk.state().loaded, { timeout: 40000 });
  await sleep(2000);
  const where = () => page.evaluate(() => { const b = document.getElementById("pixel-av"), r = b.getBoundingClientRect(); const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return { box: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)], onTop: top === b || b.contains(top), pressed: b.getAttribute("aria-pressed"), mode: window.kartaDyk.mode(), enabled: window.kartaDyk.enabled() }; });
  console.log("flat:", JSON.stringify(await where()));
  await page.screenshot({ path: path.join(out, "av-mobil-pa.jpg"), type: "jpeg", quality: 84 });
  await page.tap("#pixel-av");
  await sleep(1500);
  console.log("after a tap:", JSON.stringify(await where()));
  await page.screenshot({ path: path.join(out, "av-mobil-av.jpg"), type: "jpeg", quality: 84 });
  await browser.close();
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
