// The maker's balloon over each city (seen, and a press opens his site), the credit line, and the
// example of a lit house in the panel of one without an address.
// usage (project root): node docs/prov/try_ballong.cjs <address of opensverige.html> <folder for pictures>
const path = require("path");
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const address = process.argv[2], out = process.argv[3];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  const errors = [];
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message.slice(0, 200)));
  await page.goto(address, { waitUntil: "load" });
  await page.waitForFunction(() => window.kartaDyk && window.kartaDyk.state().loaded && window.kartaProto.state().ready, { timeout: 40000 });
  await sleep(2000);
  console.log("credit mark:", await page.evaluate(() => document.querySelector(".skaparmarke") && document.querySelector(".skaparmarke").textContent.trim()));
  const PLACES = { stockholm: [59.3245, 18.0700], goteborg: [57.7060, 11.9670], malmo: [55.6070, 13.0010] };
  for (const city of ["stockholm", "goteborg", "malmo"]) {
    await page.evaluate((c) => window.kartaDyk.to(c), city);
    const t0 = Date.now();
    while (Date.now() - t0 < 20000 && !(await page.evaluate((c) => window.kartaDyk.mode() === "pixel" && window.kartaDyk.state().city === c, city))) await sleep(80);
    await sleep(2500);
    await page.screenshot({ path: path.join(out, "b-" + city + "-hela.jpg"), type: "jpeg", quality: 86 });
    const [lat, lon] = PLACES[city];
    await page.evaluate((lat, lon) => {
      window.kartaProto.mpp(3);
      const d = window.kartaDyk, v = window.kartaViewer, O = window.OpenSeadragon;
      const h = d.probe(lat, lon).pixel, b = v.element.getBoundingClientRect();
      v.viewport.panBy(v.viewport.deltaPointsFromPixels(new O.Point(h[0] - b.width / 2, h[1] - b.height / 2 + 60), true), true);
    }, lat, lon);
    await sleep(4000);
    await page.screenshot({ path: path.join(out, "b-" + city + "-nara.jpg"), type: "jpeg", quality: 86 });
    await page.evaluate(() => window.kartaViewer.viewport.goHome(true));
    await sleep(800);
  }
  // a press on the balloon, where the page says it is drawn
  const hit = await page.evaluate(() => { const b = window.kartaProto.state().balloon, box = window.kartaViewer.element.getBoundingClientRect(); return b ? [box.left + b[0], box.top + b[1]] : null; });
  let opened = null;
  if (hit) {
    const before = (await browser.pages()).length;
    await page.mouse.click(hit[0], hit[1]);
    await sleep(2500);
    const pages = await browser.pages();
    opened = pages.length > before ? pages[pages.length - 1].url() : "no new tab";
  }
  console.log("balloon pointed at:", JSON.stringify(hit), "| a press opened:", opened);
  // the panel of one without an address
  await page.evaluate(() => { const li = Array.from(document.querySelectorAll("#lista .post")).find((el) => /utan adress/.test(el.querySelector(".post__under").textContent) && /Malmö/.test(el.querySelector(".post__under").textContent)); li.querySelector(".post__lank").click(); });
  await sleep(4500);
  console.log("example in the panel:", await page.evaluate(() => { const f = document.querySelector(".tandhus"); return f ? { img: f.querySelector("img").naturalWidth, height: Math.round(f.getBoundingClientRect().height), text: f.textContent.trim().slice(0, 80), href: f.href.slice(0, 90) } : null; }));
  await page.screenshot({ path: path.join(out, "b-panel.jpg"), type: "jpeg", quality: 86 });
  console.log("errors:", JSON.stringify(errors));
  await browser.close();
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
