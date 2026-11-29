// Frames of the way in, as a visitor sees it: an organisation chosen in the list while the flat
// map of Sweden is shown, then a picture every 150 ms until the pixel map has taken over.
// usage (project root): node docs/prov/try_dyk_film.cjs <address of opensverige.html> <folder> <organisation id>
const path = require("path");
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const address = process.argv[2], out = process.argv[3], id = process.argv[4] || "clasp-centrum-for-sprakteori-och-sannolikhetsstudier-goteborgs-universitet";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  await page.goto(address, { waitUntil: "load" });
  await page.waitForFunction(() => window.kartaDyk && window.kartaDyk.state().loaded && window.kartaProto.state().ready, { timeout: 40000 });
  await sleep(2500);
  const found = await page.evaluate((id) => { const li = document.querySelector('#lista .post[data-id="' + id + '"]'); if (!li) return false; li.querySelector(".post__lank").click(); return true; }, id);
  if (!found) { console.log("no such organisation in the list:", id); await browser.close(); return; }
  const t0 = Date.now();
  let k = 0, pixelAt = null;
  while (Date.now() - t0 < 9000) {
    const mode = await page.evaluate(() => window.kartaDyk.mode());
    if (mode === "pixel" && pixelAt === null) pixelAt = Date.now() - t0;
    await page.screenshot({ path: path.join(out, "f" + String(k).padStart(3, "0") + ".jpg"), type: "jpeg", quality: 70, clip: { x: 432, y: 69, width: 1008, height: 831 } });
    k += 1;
    if (pixelAt !== null && Date.now() - t0 > pixelAt + 2500) break;
    await sleep(150);
  }
  console.log("frames", k, "pixel map took over after", pixelAt, "ms");
  await browser.close();
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
