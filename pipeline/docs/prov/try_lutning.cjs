// The way into a city by the wheel, step by step: the flat map leans a little for each step, lies
// at the pixel map's angle before the pixel map takes over, and the take-over is a fade in place.
// Then on in the pixel map at once, out again, and the flat map lies down as it is zoomed out.
// usage (project root): node docs/prov/try_lutning.cjs <address of opensverige.html> <folder for pictures>
const path = require("path");
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const address = process.argv[2], out = process.argv[3];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message.slice(0, 200)));
  await page.goto(address, { waitUntil: "load" });
  await page.waitForFunction(() => window.kartaDyk && window.kartaDyk.state().loaded && window.kartaProto.state().ready, { timeout: 40000 });
  await sleep(2000);
  const results = [];
  const say = (name, ok, more) => { results.push(ok); console.log((ok ? "ok   " : "FAIL ") + name + (more ? "  " + more : "")); };
  // every frame of the page: mode, pitch, zoom of the flat map, and the pixel map's scale
  await page.evaluate(() => {
    window.__log = [];
    (function look() {
      const d = window.kartaDyk, v = window.kartaViewer;
      window.__log.push({ t: Math.round(performance.now()), mode: d.mode(), pitch: +d.map.getPitch().toFixed(2), zoom: +d.map.getZoom().toFixed(3), osd: v.world.getItemCount() ? +v.viewport.getZoom(true).toFixed(4) : 0,
        shown: +getComputedStyle(document.getElementById("stad")).opacity });
      requestAnimationFrame(look);
    })();
  });
  const at = await page.evaluate(() => { const d = window.kartaDyk, q = d.map.project([18.07, 59.325]), b = d.map.getCanvas().getBoundingClientRect(); return [b.left + q.x, b.top + q.y]; });
  await page.mouse.move(at[0], at[1]);
  let n = 0, shots = 0;
  const mode = () => page.evaluate(() => window.kartaDyk.mode());
  while (n < 60 && (await mode()) === "platt") {
    await page.mouse.wheel({ deltaY: -200 });
    await sleep(170);
    n += 1;
    if (out && n % 3 === 0) await page.screenshot({ path: path.join(out, "lut-in-" + String(++shots).padStart(2, "0") + ".jpg"), type: "jpeg", quality: 80 });
  }
  // on, at once, in whatever map has the wheel
  for (let i = 0; i < 5; i++) { await page.mouse.wheel({ deltaY: -200 }); await sleep(170); }
  await sleep(1200);
  if (out) await page.screenshot({ path: path.join(out, "lut-inne.jpg"), type: "jpeg", quality: 80 });
  const log = await page.evaluate(() => window.__log);
  const flat = log.filter((f) => f.mode === "platt"), first = log.findIndex((f) => f.mode !== "platt"), pix = log.findIndex((f) => f.mode === "pixel");
  // the lean while the visitor zooms: never back, never a jump
  let back = 0, jump = 0;
  for (let i = 1; i < flat.length; i++) { back = Math.max(back, flat[i - 1].pitch - flat[i].pitch); jump = Math.max(jump, Math.abs(flat[i].pitch - flat[i - 1].pitch)); }
  const last = flat[flat.length - 1];
  say("wheel in: " + n + " steps to the city", pix > 0, "flat frames " + flat.length);
  say("the lean only grows, and no frame tips more than 2.5 degrees", back < 0.05 && jump < 2.5, "largest step back " + back.toFixed(2) + ", largest in one frame " + jump.toFixed(2));
  say("at the pixel map's angle before it takes over", last && Math.abs(last.pitch - 45) < 0.1, "pitch " + (last && last.pitch) + " at zoom " + (last && last.zoom));
  const begins = flat.find((f) => f.pitch > 0.5), full = flat.find((f) => f.pitch > 44.9);
  console.log("     lean from zoom " + (begins && begins.zoom) + " to full at zoom " + (full && full.zoom) + "; the pixel map takes over at zoom " + last.zoom);
  const between = pix >= 0 && first >= 0 ? log[pix].t - log[first].t : -1;
  say("the take-over holds the map for at most 250 ms", between >= 0 && between <= 250, between + " ms between the flat map and the pixel map");
  // the pixel map answers the wheel while it fades in
  const after = log.slice(pix), moved = after.find((f) => Math.abs(f.osd - after[0].osd) > after[0].osd * 0.02);
  say("the wheel goes on in the pixel map within 400 ms", !!moved && moved.t - after[0].t <= 400, moved ? (moved.t - after[0].t) + " ms" : "never");
  const fade = after.find((f) => f.shown > 0.98);
  console.log("     the pixel map is fully shown " + (fade ? fade.t - after[0].t : "?") + " ms after it took over");
  // the two maps on top of each other where the take-over happened
  const off = await page.evaluate(() => { const d = window.kartaDyk; let worst = 0; [[59.3293, 18.0686], [59.3600, 18.0000], [59.3000, 18.1200]].forEach((p) => { const q = d.probe(p[0], p[1]); worst = Math.max(worst, Math.hypot(q.flat[0] - q.pixel[0], q.flat[1] - q.pixel[1])); }); return worst; });
  say("the flat map lies under the pixel map", off < 4, off.toFixed(1) + " px at most");

  // out: the wheel back, past the pixel map's furthest, and on out on the flat map
  await page.evaluate(() => { window.__log = []; });
  for (let i = 0; i < 40; i++) { await page.mouse.wheel({ deltaY: 200 }); await sleep(170); }
  await sleep(1500);
  const back2 = await page.evaluate(() => window.__log), flat2 = back2.filter((f) => f.mode === "platt");
  let up = 0, jump2 = 0;
  for (let i = 1; i < flat2.length; i++) { up = Math.max(up, flat2[i].pitch - flat2[i - 1].pitch); jump2 = Math.max(jump2, Math.abs(flat2[i].pitch - flat2[i - 1].pitch)); }
  const end = back2[back2.length - 1];
  say("out: the flat map lies down as it is zoomed out, to flat", flat2.length > 0 && end.mode === "platt" && end.pitch < 0.1 && up < 0.05 && jump2 < 2.5, "ends at pitch " + end.pitch + ", zoom " + end.zoom + ", largest in one frame " + jump2.toFixed(2));
  if (out) await page.screenshot({ path: path.join(out, "lut-ute.jpg"), type: "jpeg", quality: 80 });

  // a press on an island from far out: one flight, then the fade
  await page.evaluate(() => { window.kartaDyk.sverige(); });
  await sleep(2500);
  await page.evaluate(() => { window.__log = []; window.kartaDyk.to("goteborg"); });
  const t0 = Date.now();
  while (Date.now() - t0 < 25000 && (await mode()) !== "pixel") await sleep(60);
  await sleep(900);
  const fly = (await page.evaluate(() => window.__log)).filter((f) => f.mode === "dyker");
  let jump3 = 0;
  for (let i = 1; i < fly.length; i++) jump3 = Math.max(jump3, Math.abs(fly[i].pitch - fly[i - 1].pitch));
  say("a press on Gothenburg from far out: in, the pitch never jumps", (await mode()) === "pixel" && jump3 < 4 && fly.length > 0, (fly.length ? fly[fly.length - 1].t - fly[0].t : 0) + " ms of flight, largest in one frame " + jump3.toFixed(2) + ", arrives at pitch " + (fly.length ? fly[fly.length - 1].pitch : "?"));
  say("no page errors", errors.length === 0, JSON.stringify(errors));
  console.log(results.every(Boolean) ? "ALL OK (" + results.length + ")" : "FAILED: " + results.filter((r) => !r).length + " of " + results.length);
  await browser.close();
  process.exit(results.every(Boolean) ? 0 : 1);
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
