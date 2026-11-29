// The prototype on a phone-sized touch screen: what is seen at each step, and whether the steps work by touch.
// usage (project root): node docs/prov/try_mobil.cjs <address of opensverige.html> <folder for pictures>
const path = require("path");
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const address = process.argv[2], out = process.argv[3];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist"] });
  const page = await browser.newPage();
  await page.emulate({ viewport: { width: 390, height: 844, deviceScaleFactor: 2, isMobile: true, hasTouch: true },
    userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1" });
  const errors = [];
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message.slice(0, 200)));
  const shot = (name) => page.screenshot({ path: path.join(out, name + ".jpg"), type: "jpeg", quality: 82 });
  const box = (sel) => page.evaluate((sel) => { const e = document.querySelector(sel); if (!e) return null; const b = e.getBoundingClientRect(), c = getComputedStyle(e); return { x: Math.round(b.x), y: Math.round(b.y), w: Math.round(b.width), h: Math.round(b.height), display: c.display, vis: c.visibility }; }, sel);
  await page.goto(address, { waitUntil: "load" });
  await page.waitForFunction(() => window.kartaDyk && window.kartaDyk.state().loaded && window.kartaProto.state().ready, { timeout: 40000 });
  await sleep(2500);
  await shot("m1-start");
  console.log("start: map", JSON.stringify(await box("#karta")), "panel", JSON.stringify(await box("#panel")), "blad", await page.evaluate(() => document.getElementById("panel").dataset.blad), "mark", JSON.stringify(await box(".skaparmarke")));
  // tap Stockholm's circle on the flat map
  const circle = await page.evaluate(() => { const els = Array.from(document.querySelectorAll(".pixelo")); const e = els.find((el) => /Stockholm/.test(el.getAttribute("aria-label") || "")); if (!e) return null; const b = e.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2, getComputedStyle(e).opacity]; });
  console.log("Stockholm's circle:", JSON.stringify(circle));
  if (circle) await page.touchscreen.tap(circle[0], circle[1]);
  let t0 = Date.now();
  while (Date.now() - t0 < 12000 && (await page.evaluate(() => window.kartaDyk.mode())) !== "pixel") await sleep(80);
  await sleep(3000);
  console.log("after the tap: mode", await page.evaluate(() => window.kartaDyk.mode()), JSON.stringify(await page.evaluate(() => { const s = window.kartaLiv.state(); return { frameMs: s.frameMs, quality: s.quality }; })));
  await shot("m2-stockholm");
  // closer, by code (a pinch is tried further down), and a tap on a dot in the water
  await page.evaluate(() => window.kartaProto.mpp(5));
  await sleep(3500);
  await shot("m3-nara");
  const dot = await page.evaluate(() => { window.__d = null; const st = window.kartaProto.state(); return st.withoutDrawn; });
  const tapAt = await page.evaluate(async () => {
    const orgs = (await (await fetch("opensverige/orgs.json")).json()).orgs, utan = await (await fetch("opensverige/utan-adress.json")).json();
    const v = window.kartaViewer, O = window.OpenSeadragon, b = v.element.getBoundingClientRect();
    for (const o of orgs) { const p = utan.norr[o.id]; if (!p) continue; const s = v.viewport.imageToViewerElementCoordinates(new O.Point(p.plats[0], p.plats[1])); if (s.x > 30 && s.x < b.width - 30 && s.y > 120 && s.y < b.height - 200) return [b.left + s.x, b.top + s.y, o.id]; }
    return null;
  });
  console.log("dots without an address drawn:", dot, "| tapping", JSON.stringify(tapAt));
  if (tapAt) await page.touchscreen.tap(tapAt[0], tapAt[1]);
  await sleep(3500);
  console.log("chosen after the tap:", await page.evaluate(() => window.kartaProto.state().chosen), "| panel", JSON.stringify(await box("#panel")), "| nudge", JSON.stringify(await box(".tandhus")), "| detail", JSON.stringify(await box("#vy-detalj")));
  await shot("m4-vald");
  // a pinch out at the furthest zoom should lead out to the flat map
  await page.evaluate(() => { const t = document.querySelector("[data-tillbaka]"); if (t) t.click(); window.kartaViewer.viewport.goHome(true); });
  await sleep(1500);
  const mid = await page.evaluate(() => { const b = window.kartaViewer.element.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height * 0.4]; });
  const client = await page.createCDPSession();
  const touch = (type, pts) => client.send("Input.dispatchTouchEvent", { type, touchPoints: pts.map(([x, y], id) => ({ x, y, id })) });
  for (let round = 0; round < 3 && (await page.evaluate(() => window.kartaDyk.mode())) === "pixel"; round += 1) {
    await touch("touchStart", [[mid[0] - 120, mid[1]], [mid[0] + 120, mid[1]]]);
    for (let d = 120; d >= 30; d -= 10) { await touch("touchMove", [[mid[0] - d, mid[1]], [mid[0] + d, mid[1]]]); await sleep(30); }
    await touch("touchEnd", []);
    await sleep(900);
  }
  t0 = Date.now();
  while (Date.now() - t0 < 8000 && (await page.evaluate(() => window.kartaDyk.mode())) !== "platt") await sleep(80);
  await sleep(1200);
  console.log("after pinching out: mode", await page.evaluate(() => window.kartaDyk.mode()));
  await shot("m5-efter-nyp");
  console.log("errors:", JSON.stringify(errors.slice(0, 8)));
  await browser.close();
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
