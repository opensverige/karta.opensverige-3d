// Does the map stand still when nobody touches it? (15 Nov 2026, with try_sajt_blink.cjs.)
// No screenshots here (a screenshot makes the page resize, which moves the map): the map's own
// picture is read inside its render event, a number of times, and compared in the page.
// usage (project root): node docs/prov/try_sajt_stilla.cjs <address of the site>
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const address = process.argv[2].replace(/\/$/, "");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  await page.goto(address + "/", { waitUntil: "load" });
  await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
  await sleep(1500);
  const button = await page.$("#fraga-utforska");
  if (button && await button.isIntersectingViewport()) { await button.click(); await sleep(1800); }
  const watch = (seconds) => page.evaluate(async (seconds) => {
    const k = window.aiKartan.karta, gl = k.getCanvas().getContext("webgl2") || k.getCanvas().getContext("webgl");
    const n = { render: 0, move: 0, resize: 0, idle: 0 };
    const w = gl.drawingBufferWidth, h = gl.drawingBufferHeight;
    const frames = [];
    let wanted = false;
    const onRender = () => {
      n.render += 1;
      if (!wanted) return;
      wanted = false;
      const px = new Uint8Array(w * h * 4);
      gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, px);
      frames.push(px);
    };
    const onMove = () => (n.move += 1), onResize = () => (n.resize += 1), onIdle = () => (n.idle += 1);
    k.on("render", onRender); k.on("move", onMove); k.on("resize", onResize); k.on("idle", onIdle);
    const until = performance.now() + seconds * 1000;
    while (performance.now() < until) { wanted = true; k.triggerRepaint(); await new Promise((r) => setTimeout(r, 250)); }
    k.off("render", onRender); k.off("move", onMove); k.off("resize", onResize); k.off("idle", onIdle);
    // pixels that differ between any two pictures, and the boxes of 64 px they lie in
    let changed = 0;
    const cells = {};
    for (let i = 0; i < w * h; i += 1) {
      let lo = 255, hi = 0;
      for (const f of frames) { const v = f[i * 4] + f[i * 4 + 1] + f[i * 4 + 2]; if (v < lo * 3) lo = v / 3; if (v > hi * 3) hi = v / 3; }
      if (hi - lo > 24) { changed += 1; const key = Math.floor((i % w) / 64) + "," + Math.floor((h - 1 - Math.floor(i / w)) / 64); cells[key] = (cells[key] || 0) + 1; }
    }
    return { ...n, pictures: frames.length, size: [w, h], changed, cells: Object.entries(cells).sort((a, b) => b[1] - a[1]).slice(0, 12) };
  }, seconds);
  console.log("sverige", JSON.stringify(await watch(5)));
  await page.evaluate(() => window.aiKartan.karta.jumpTo({ center: [18.06, 59.33], zoom: 14.2 }));
  await sleep(9000);
  console.log("stockholm-14", JSON.stringify(await watch(5)));
  await page.evaluate(() => window.aiKartan.karta.jumpTo({ center: [18.063, 59.334], zoom: 16 }));
  await sleep(8000);
  console.log("stockholm-16", JSON.stringify(await watch(5)));
  await browser.close();
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
