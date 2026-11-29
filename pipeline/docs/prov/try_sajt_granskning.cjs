// The pixel map in the site: the cases a second reader of the code found on 15 Nov 2026, each as a
// trial, so they cannot come back unseen.
//   1 the flight into the members' view from inside a city: the pitch only falls, all the way
//   2 one unbroken sweep of the wheel from far out goes deep, past the site's own limit of 14
//   3 switched off, moving about a city asks the picture service for nothing
//   4 the viewer library does not load: said, and a new try works
//   5 a city's edge picture does not load: said, flat, and a new try works
//   6 the map's drawing context is lost and comes back: the pixel city is shown again
//   7 the message is emptied when it has gone
// usage (project root): node docs/prov/try_sajt_granskning.cjs <address of the site>
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const address = process.argv[2];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const results = [];
  const say = (name, ok, more) => { results.push(ok); console.log((ok ? "ok   " : "FAIL ") + name + (more ? "  " + more : "")); };
  // a page of its own for each case; `block(url)` cuts requests, `seen` lists the picture service's
  const open = async (block) => {
    const context = await browser.createBrowserContext(), page = await context.newPage();
    await page.setViewport({ width: 1440, height: 900 });
    const errors = [], seen = [];
    page.on("pageerror", (e) => errors.push(e.message.slice(0, 200)));
    await page.setRequestInterception(true);
    page.on("request", (r) => { const u = r.url(); if (/workers\.dev/.test(u)) seen.push(u); if (block && block.on && block.on(u)) r.abort("failed"); else r.continue(); });
    await page.goto(address, { waitUntil: "load" });
    await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
    await sleep(1500);
    const button = await page.$("#fraga-utforska");
    if (button && await button.isIntersectingViewport()) { await button.click(); await sleep(1800); }
    return { page, errors, seen, context };
  };
  const go = (page, lng, lat, zoom, wait) => page.evaluate((lng, lat, zoom) => { const k = window.aiKartan.karta; k.jumpTo({ center: [lng, lat] }); k.jumpTo({ zoom }); }, lng, lat, zoom).then(() => sleep(wait || 3500));
  const st = (page) => page.evaluate(() => { const k = window.aiKartan.karta, b = document.querySelector(".pixelbrytare"); return { zoom: +k.getZoom().toFixed(2), pitch: +k.getPitch().toFixed(1), on: window.aiKartan.pixel.pa(), open: window.aiKartan.pixel.tillstand().filter((t) => t.glugg > 0.99).map((t) => t.stad).join(), title: b ? b.title : "", message: (document.querySelector(".pixelbesked--visas") || {}).textContent || "" }; });
  const log = (page) => page.evaluate(() => { window.__log = []; (function look() { const k = window.aiKartan.karta; window.__log.push({ t: Math.round(performance.now()), pitch: +k.getPitch().toFixed(2), zoom: +k.getZoom().toFixed(2) }); window.__raf = requestAnimationFrame(look); })(); });

  /* 1 */
  {
    const { page, errors, context } = await open();
    await go(page, 18.07, 59.325, 11, 4000);
    await log(page);
    await page.evaluate(() => document.querySelector("#visa-medlemmar").click());
    await sleep(5000);
    const frames = await page.evaluate(() => window.__log);
    let rise = 0, top = 0;
    for (let i = 1; i < frames.length; i++) { rise = Math.max(rise, frames[i].pitch - frames[i - 1].pitch); }
    const after = frames.filter((f) => f.t - frames[0].t > 700);
    for (const f of after) top = Math.max(top, f.pitch);
    const s = await st(page);
    say("1 into the members' view from Stockholm: the pitch only falls, and stays down", frames[0].pitch === 45 && rise < 0.05 && top < 0.5 && s.pitch === 0 && s.zoom < 9, "from " + frames[0].pitch + ", largest rise in a frame " + rise.toFixed(2) + ", highest after 0.7 s " + top.toFixed(2) + ", ends at zoom " + s.zoom);
    // and out again: the pitch only grows
    await page.evaluate(() => { window.__log = []; document.querySelector("#visa-medlemmar").click(); });
    await sleep(6000);
    const back = await page.evaluate(() => window.__log);
    let fall = 0;
    for (let i = 1; i < back.length; i++) fall = Math.max(fall, back[i - 1].pitch - back[i].pitch);
    const s2 = await st(page);
    say("1 out of the members' view: the pitch only grows, the pixel city again", fall < 0.05 && s2.pitch === 45 && s2.open === "stockholm", "largest fall in a frame " + fall.toFixed(2) + " " + JSON.stringify(s2));
    say("1 no page errors", errors.length === 0, JSON.stringify(errors));
    await context.close();
  }

  /* 2 */
  {
    const { page, errors, context } = await open();
    await go(page, 18.07, 59.325, 8.5, 2500);
    const at = await page.evaluate(() => { const r = window.aiKartan.karta.getCanvas().getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; });
    await page.mouse.move(at[0], at[1]);
    const before = await st(page);
    // one gesture: a step every 25 ms for nine seconds, never a pause long enough to end it
    await page.evaluate(() => { const k = window.aiKartan.karta; window.__z = []; window.__ends = 0; k.on("moveend", () => (window.__ends += 1)); setInterval(() => window.__z.push(k.getZoom()), 100); });
    const t0 = Date.now();
    while (Date.now() - t0 < 9000) { await page.mouse.wheel({ deltaY: -80 }); await sleep(25); }
    const during = await page.evaluate(() => ({ z: window.__z, ends: window.__ends }));
    await sleep(2500);
    const s = await st(page);
    const at14 = during.z.filter((z) => Math.abs(z - 14) < 0.03).length;
    say("2 one unbroken wheel sweep from zoom 8.5 goes deep, without standing at the site's limit of 14", before.pitch > 5 && before.pitch < 44 && during.ends <= 1 && s.zoom > 18.5 && at14 <= 2 && s.open === "stockholm", "started at pitch " + before.pitch + ", ended at zoom " + s.zoom + ", samples standing at 14: " + at14 + " of " + during.z.length + ", movements ended on the way: " + during.ends);
    say("2 no page errors", errors.length === 0, JSON.stringify(errors));
    await context.close();
  }

  /* 3 */
  {
    const { page, seen, context } = await open();
    await go(page, 18.07, 59.325, 12.5, 4500);
    await page.click(".pixelbrytare");
    await sleep(2500);
    seen.length = 0;
    const b = await page.evaluate(() => { const r = window.aiKartan.karta.getCanvas().getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; });
    await page.mouse.move(b[0], b[1]);
    await page.mouse.down();
    for (let i = 1; i <= 20; i++) { await page.mouse.move(b[0] - i * 20, b[1] + i * 10); await sleep(40); }
    await page.mouse.up();
    for (let i = 0; i < 6; i++) { await page.mouse.wheel({ deltaY: -200 }); await sleep(150); }
    await sleep(2500);
    const s = await st(page);
    say("3 switched off: dragging and zooming in Stockholm asks the picture service for nothing", !s.on && s.pitch === 0 && seen.length === 0 && !/gick inte/.test(s.message), seen.length + " requests " + JSON.stringify(s));
    await context.close();
  }

  /* 4 */
  {
    const block = { on: (u) => /openseadragon/i.test(u) };
    const { page, context } = await open(block);
    await go(page, 18.07, 59.325, 12, 5000);
    const s = await st(page);
    say("4 the viewer library does not load: flat, and said", !s.on && s.pitch === 0 && /gick inte att ladda/.test(s.title), JSON.stringify(s));
    block.on = null;
    await page.evaluate(() => document.querySelector(".pixelbrytare").click());
    await sleep(7000);
    const s2 = await st(page);
    say("4 a new try fetches it, and the pixel city is there", s2.on && s2.pitch === 45 && s2.open === "stockholm", JSON.stringify(s2));
    await context.close();
  }

  /* 5 */
  {
    const block = { on: (u) => /-kant\.png/.test(u) };
    const { page, context } = await open(block);
    await sleep(1500);
    await go(page, 18.07, 59.325, 12, 3500);
    const s = await st(page);
    say("5 the edge pictures do not load: flat, and said", !s.on && s.pitch === 0 && /gick inte att ladda/.test(s.title), JSON.stringify(s));
    block.on = null;
    await page.evaluate(() => document.querySelector(".pixelbrytare").click());
    await sleep(7000);
    const s2 = await st(page);
    say("5 a new try fetches them, and the pixel city is there", s2.on && s2.pitch === 45 && s2.open === "stockholm", JSON.stringify(s2));
    await context.close();
  }

  /* 6 */
  {
    const { page, errors, context } = await open();
    await go(page, 18.07, 59.325, 12.5, 4500);
    const lost = await page.evaluate(async () => {
      const k = window.aiKartan.karta, gl = k.getCanvas().getContext("webgl2") || k.getCanvas().getContext("webgl");
      const ext = gl && gl.getExtension("WEBGL_lose_context");
      if (!ext) return "no way to lose the context here";
      ext.loseContext();
      await new Promise((r) => setTimeout(r, 800));
      ext.restoreContext();
      await new Promise((r) => setTimeout(r, 4000));
      return "lost and restored";
    });
    await page.evaluate(() => window.aiKartan.karta.panBy([8, 0], { duration: 0 }));
    await sleep(3000);
    const q = await page.evaluate(() => { const k = window.aiKartan.karta; let layer = null, island = null; try { layer = !!k.getLayer("pixelkarta-glugg"); island = !!k.getLayer("pixelo-stockholm"); } catch (e) { layer = "no style"; } return { layer, island, pitch: +k.getPitch().toFixed(1), open: window.aiKartan.pixel.tillstand().filter((t) => t.glugg > 0.99).map((t) => t.stad).join() }; });
    // what is on the screen where the city should be: the pixel city has strong colour, the paper map has not
    const colour = await page.evaluate(async () => {
      const k = window.aiKartan.karta; k.redraw();
      const c = document.createElement("canvas"), src = k.getCanvas(); c.width = 64; c.height = 64;
      return new Promise((resolve) => k.once("render", () => { const g = c.getContext("2d"); g.drawImage(src, src.width / 2 - 200, src.height / 2 - 200, 400, 400, 0, 0, 64, 64); const d = g.getImageData(0, 0, 64, 64).data; let clear = 0; for (let i = 3; i < d.length; i += 4) if (d[i] < 20) clear += 1; resolve(clear / (64 * 64)); k.triggerRepaint(); }) || k.triggerRepaint());
    });
    say("6 the drawing context lost and back: the opening's layer is there again and open", lost === "lost and restored" && q.layer === true && q.island === true && q.pitch === 45 && q.open === "stockholm" && colour > 0.5, lost + " " + JSON.stringify(q) + ", share of the map canvas rubbed clear over the city: " + (typeof colour === "number" ? colour.toFixed(2) : colour));
    say("6 no page errors", errors.length === 0, JSON.stringify(errors));
    await context.close();
  }

  /* 7 */
  {
    const { page, context } = await open();
    await page.click(".pixelbrytare");
    await sleep(500);
    const shown = await page.evaluate(() => document.querySelector(".pixelbesked").textContent);
    await sleep(3400);
    const gone = await page.evaluate(() => document.querySelector(".pixelbesked").textContent);
    say("7 the message is emptied when it has gone", /är av/.test(shown) && gone === "", JSON.stringify({ shown, gone }));
    await context.close();
  }

  console.log(results.every(Boolean) ? "ALL OK (" + results.length + ")" : "FAILED: " + results.filter((r) => !r).length + " of " + results.length);
  await browser.close();
  process.exit(results.every(Boolean) ? 0 : 1);
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
