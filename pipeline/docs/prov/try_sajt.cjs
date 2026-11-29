// The pixel map in the site itself (the ai-kartan checkout, run locally with PUBLIC_PIXELKARTA_URL):
// islands on the site's own map, the lean with the zoom, the pixel city through the opening, the
// site's dots still on top, deeper zoom over a city, the switch, and the site untouched far away.
// usage (project root): node docs/prov/try_sajt.cjs <address of the site> <folder for pictures>
const path = require("path");
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const address = process.argv[2], out = process.argv[3];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  const errors = [], failed = [];
  page.on("pageerror", (e) => errors.push(e.message.slice(0, 200)));
  page.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") errors.push(m.type() + ": " + m.text().slice(0, 200)); });
  page.on("requestfailed", (r) => failed.push(r.url().slice(0, 120)));
  const results = [];
  const say = (name, ok, more) => { results.push(ok); console.log((ok ? "ok   " : "FAIL ") + name + (more ? "  " + more : "")); };
  await page.evaluateOnNewDocument(() => { try { if (!sessionStorage.getItem("prov")) { localStorage.removeItem("pixelkarta"); sessionStorage.setItem("prov", "1"); } } catch (e) {} });
  // past the question box on the start page, to the map itself
  const enter = async () => {
    await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
    await sleep(1500);
    const button = await page.$("#fraga-utforska");
    if (button && await button.isIntersectingViewport()) { await button.click(); await sleep(1800); }
  };
  await page.goto(address, { waitUntil: "load" });
  await enter();
  const state = () => page.evaluate(() => {
    const k = window.aiKartan.karta, c = k.getCenter(), b = document.querySelector(".pixelbrytare");
    return { zoom: +k.getZoom().toFixed(2), pitch: +k.getPitch().toFixed(1), lat: +c.lat.toFixed(4), lng: +c.lng.toFixed(4), max: +k.getMaxZoom().toFixed(1),
      islands: ["stockholm", "goteborg", "malmo"].map((s) => k.getLayer("pixelo-" + s) ? k.getLayoutProperty("pixelo-" + s, "visibility") !== "none" : null),
      viewer: !!document.querySelector(".pixelstad canvas"), open: window.aiKartan.pixel.tillstand().filter((t) => t.glugg > 0).map((t) => t.stad + " " + t.glugg.toFixed(2)), drawn: window.aiKartan.pixel.tillstand().filter((t) => t.ritad).map((t) => t.stad), pressed: b && b.getAttribute("aria-pressed"), message: (document.querySelector(".pixelbesked--visas") || {}).textContent || "" };
  });
  const shot = (name) => out ? page.screenshot({ path: path.join(out, name + ".jpg"), type: "jpeg", quality: 82 }) : null;
  // every frame: pitch and zoom
  await page.evaluate(() => { window.__log = []; (function look() { const k = window.aiKartan.karta; window.__log.push({ pitch: +k.getPitch().toFixed(2), zoom: +k.getZoom().toFixed(3) }); requestAnimationFrame(look); })(); });

  let s = await state();
  say("start: the site's map lies flat, three islands, the switch is there and on", s.pitch === 0 && s.islands.every((v) => v === true) && s.pressed === "true", JSON.stringify(s));
  await shot("sajt-1-sverige");

  // the wheel in over Stockholm
  const at = await page.evaluate(() => { const k = window.aiKartan.karta, q = k.project([18.07, 59.325]), b = k.getCanvas().getBoundingClientRect(); return [b.left + q.x, b.top + q.y]; });
  await page.mouse.move(at[0], at[1]);
  for (let i = 0; i < 26; i++) { await page.mouse.wheel({ deltaY: -200 }); await sleep(170); if (i % 5 === 4) await shot("sajt-2-in-" + (i + 1)); }
  await sleep(3500);
  s = await state();
  const log = await page.evaluate(() => window.__log);
  let back = 0, jump = 0;
  for (let i = 1; i < log.length; i++) { if (log[i].zoom >= log[i - 1].zoom) back = Math.max(back, log[i - 1].pitch - log[i].pitch); jump = Math.max(jump, Math.abs(log[i].pitch - log[i - 1].pitch)); }
  say("wheel in over Stockholm: the map leans to 45, never back, never a jump", s.pitch === 45 && back < 0.05 && jump < 2.5, "zoom " + s.zoom + ", pitch " + s.pitch + ", largest step back " + back.toFixed(2) + ", largest in one frame " + jump.toFixed(2));
  say("the pixel city's viewer is there under the map, and the opening to it is fully open", s.viewer && s.open.join() === "stockholm 1.00", JSON.stringify({ viewer: s.viewer, open: s.open, drawn: s.drawn }));
  await shot("sajt-3-stockholm");
  // the map and the viewer under it: the same place on the ground at the same place on the screen
  const apart = () => page.evaluate(() => { const t = window.aiKartan.pixel.tillstand().find((x) => x.avvikelse !== null); return t ? +t.avvikelse.toFixed(2) : null; });
  const a1 = await apart();
  // a drag in the city, measured while it moves
  const mid = await page.evaluate(() => { const r = window.aiKartan.karta.getCanvas().getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; });
  await page.mouse.move(mid[0], mid[1]);
  await page.mouse.down();
  let worst = 0;
  for (let i = 1; i <= 12; i++) { await page.mouse.move(mid[0] - i * 18, mid[1] + i * 9); await sleep(30); worst = Math.max(worst, await apart()); }
  await page.mouse.up();
  await sleep(1200);
  say("the map and the pixel city agree, still and while dragged", a1 !== null && a1 < 4 && worst < 4, "still " + a1 + " px, while dragged at most " + worst.toFixed(2) + " px");

  // deeper than the site's own limit, over the city
  for (let i = 0; i < 30; i++) { await page.mouse.wheel({ deltaY: -200 }); await sleep(120); }
  await sleep(3500);
  s = await state();
  say("over the city the map goes deeper than zoom 14", s.zoom > 16, "zoom " + s.zoom);
  await shot("sajt-4-djupt");
  // the two pictures agree: a place on the ground, in the map and in the viewer
  const off = await page.evaluate(() => {
    const k = window.aiKartan.karta, canvas = document.querySelector(".pixelstad canvas");
    return canvas ? { w: canvas.clientWidth, h: canvas.clientHeight, map: [k.getCanvas().clientWidth, k.getCanvas().clientHeight] } : null;
  });
  console.log("     viewer and map sizes: " + JSON.stringify(off));

  // far from every city: the site's own limit, and flat
  await page.evaluate(() => window.aiKartan.karta.jumpTo({ center: [22.15, 65.58], zoom: 18 }));
  await sleep(1200);
  s = await state();
  say("in Luleå the map is as before: flat, no deeper than 14, nothing open", s.pitch === 0 && s.zoom <= 14.001 && s.open.length === 0, "zoom " + s.zoom + ", pitch " + s.pitch);

  // the switch
  await page.evaluate(() => { const k = window.aiKartan.karta; k.jumpTo({ center: [18.07, 59.325] }); k.jumpTo({ zoom: 13 }); });
  await sleep(3500);
  s = await state();
  const before = s;
  await page.click(".pixelbrytare");
  await sleep(1500);
  s = await state();
  say("the switch off over Stockholm: flat, no islands, said so", before.pitch === 45 && s.pitch === 0 && s.islands.every((v) => v === false) && s.pressed === "false" && /är av/.test(s.message), JSON.stringify(s));
  await shot("sajt-5-av");
  await page.reload({ waitUntil: "load" });
  await enter();
  s = await state();
  say("kept over a reload", s.pressed === "false" && s.islands.every((v) => v === false), JSON.stringify({ pressed: s.pressed, islands: s.islands }));
  await page.click(".pixelbrytare");
  await sleep(1200);
  s = await state();
  say("on again", s.pressed === "true" && s.islands.every((v) => v === true), JSON.stringify({ pressed: s.pressed, islands: s.islands }));

  // a press on an island from far out leads to the city
  await page.evaluate(() => window.aiKartan.karta.jumpTo({ center: [14.5, 58.6], zoom: 6.2 }));
  await sleep(1500);
  const gbg = await page.evaluate(() => { const k = window.aiKartan.karta, q = k.project([11.97, 57.70]), b = k.getCanvas().getBoundingClientRect(); return [b.left + q.x, b.top + q.y]; });
  await page.mouse.click(gbg[0], gbg[1]);
  await sleep(6500);
  s = await state();
  say("a press on Gothenburg's island: the map goes there, leans, and the city is shown", Math.abs(s.lat - 57.7) < 0.2 && s.pitch === 45 && s.open.join() === "goteborg 1.00", JSON.stringify({ lat: s.lat, lng: s.lng, zoom: s.zoom, pitch: s.pitch, open: s.open }));
  await shot("sajt-7-goteborg");
  // an organisation chosen in the site's own list: the site flies there as always, and the city is the pixel city
  const picked = await page.evaluate(() => { const o = window.aiKartan.poster().find((x) => typeof x.lat === "number" && Math.abs(x.lat - 55.6) < 0.05 && Math.abs(x.lng - 13.0) < 0.1); if (!o) return Object.keys(window.aiKartan.poster()[0] || {}).join(","); window.aiKartan.oppnaOrg(o.id, null); return o.id; });
  await sleep(7500);
  s = await state();
  say("an organisation in Malmö chosen in the list: the site's own flight ends in the pixel city", !!picked && Math.abs(s.lat - 55.6) < 0.15 && s.pitch === 45 && s.open.join() === "malmo 1.00", picked + " -> " + JSON.stringify({ lat: s.lat, zoom: s.zoom, pitch: s.pitch, open: s.open }));
  await shot("sajt-8-malmo-org");
  // the members' view has its own camera: the site's flight there is left alone, and the pixel map rests
  await page.evaluate(() => { const k = window.aiKartan.karta; k.jumpTo({ center: [18.07, 59.325] }); k.jumpTo({ zoom: 12.5 }); });
  await sleep(3500);
  const hadMembers = await page.evaluate(() => { const b = document.querySelector("#visa-medlemmar"); if (!b) return false; b.click(); return true; });
  await sleep(5000);
  s = await state();
  const inMembers = await page.evaluate(() => ({ vy: document.querySelector(".app").dataset.vy || "", button: getComputedStyle(document.querySelector(".pixelbrytare")).display }));
  say("into the members' view from inside Stockholm: the site's own camera, flat, no islands, no deeper than 14", hadMembers && inMembers.vy === "medlemmar" && s.pitch === 0 && s.zoom < 9 && s.islands.every((v) => v === false) && s.open.length === 0 && inMembers.button === "none", JSON.stringify({ zoom: s.zoom, pitch: s.pitch, islands: s.islands, vy: inMembers.vy }));
  await shot("sajt-9-medlemmar");
  await page.evaluate(() => document.querySelector("#visa-medlemmar").click());
  await sleep(6000);
  s = await state();
  say("out of the members' view: back where the map was, the pixel city again", s.islands.every((v) => v === true) && s.pitch === 45 && Math.abs(s.lat - 59.325) < 0.05 && s.open.join() === "stockholm 1.00", JSON.stringify({ lat: s.lat, zoom: s.zoom, pitch: s.pitch, open: s.open }));
  // a link straight to an organisation: the site's first flight is its own, and ends in the pixel city
  {
    const id = await page.evaluate(() => { const o = window.aiKartan.poster().find((x) => typeof x.lat === "number" && Math.abs(x.lat - 57.70) < 0.04 && Math.abs(x.lng - 11.97) < 0.08); return o ? o.id : null; });
    const context = await browser.createBrowserContext(), p5 = await context.newPage();
    await p5.setViewport({ width: 1440, height: 900 });
    const errors5 = [];
    p5.on("pageerror", (e) => errors5.push(e.message.slice(0, 200)));
    await p5.goto(address + "?org=" + id, { waitUntil: "load" });
    await p5.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
    await sleep(9000);
    const q = await p5.evaluate(() => { const k = window.aiKartan.karta, c = k.getCenter(); return { lat: +c.lat.toFixed(3), zoom: +k.getZoom().toFixed(2), pitch: +k.getPitch().toFixed(1), open: window.aiKartan.pixel.tillstand().filter((t) => t.glugg > 0.99).map((t) => t.stad).join(), url: location.search }; });
    say("a link to an organisation in Gothenburg: the site's first flight ends there, in the pixel city", !!id && Math.abs(q.lat - 57.7) < 0.06 && q.pitch === 45 && q.open === "goteborg" && errors5.length === 0, id + " " + JSON.stringify(q) + " " + JSON.stringify(errors5));
    if (out) await p5.screenshot({ path: path.join(out, "sajt-10-lank.jpg"), type: "jpeg", quality: 82 });
    await context.close();
  }
  say("no errors on the page", errors.length === 0, JSON.stringify(errors.slice(0, 6)));

  // the picture service does not answer at all: the site is as it is today, nothing said
  {
    const context = await browser.createBrowserContext(), p2 = await context.newPage(), errors2 = [];
    await p2.setViewport({ width: 1440, height: 900 });
    p2.on("pageerror", (e) => errors2.push(e.message.slice(0, 200)));
    await p2.setRequestInterception(true);
    p2.on("request", (r) => (/workers\.dev/.test(r.url()) ? r.abort("failed") : r.continue()));
    await p2.goto(address, { waitUntil: "load" });
    await p2.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.redo && window.aiKartan.karta.getSource("orgs"), { timeout: 60000 });
    await sleep(4000);
    const q = await p2.evaluate(() => ({ pixel: !!window.aiKartan.pixel, button: !!document.querySelector(".pixelbrytare"), layer: !!window.aiKartan.karta.getLayer("pixelkarta-glugg"), max: window.aiKartan.karta.getMaxZoom(), message: !!document.querySelector(".pixelbesked--visas") }));
    say("no answer from the picture service: the site as it is today, no button, nothing said", !q.pixel && !q.button && !q.layer && q.max === 14 && !q.message && errors2.length === 0, JSON.stringify(q) + " " + JSON.stringify(errors2));
    await context.close();
  }
  // the tiles do not come: flat again, and it is said; a press tries again
  {
    const context = await browser.createBrowserContext(), p3 = await context.newPage(), block = { on: true };
    await p3.setViewport({ width: 1440, height: 900 });
    await p3.setRequestInterception(true);
    p3.on("request", (r) => (block.on && /_files\//.test(r.url()) ? r.abort("failed") : r.continue()));
    await p3.goto(address, { waitUntil: "load" });
    await p3.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
    await sleep(1500);
    await p3.evaluate(() => { const k = window.aiKartan.karta; k.jumpTo({ center: [18.07, 59.325] }); k.jumpTo({ zoom: 12 }); });
    await sleep(6000);
    const q = await p3.evaluate(() => { const k = window.aiKartan.karta, b = document.querySelector(".pixelbrytare"); return { on: window.aiKartan.pixel.pa(), pitch: +k.getPitch().toFixed(1), island: k.getLayoutProperty("pixelo-stockholm", "visibility"), title: b.title, message: (document.querySelector(".pixelbesked--visas") || {}).textContent || "" }; });
    say("no tiles: the map lies flat again, and it is said", !q.on && q.pitch === 0 && q.island === "none" && /gick inte att ladda/.test(q.message + q.title), JSON.stringify(q));
    block.on = false;
    await p3.evaluate(() => document.querySelector(".pixelbrytare").click());
    await sleep(6000);
    const q2 = await p3.evaluate(() => ({ on: window.aiKartan.pixel.pa(), pitch: +window.aiKartan.karta.getPitch().toFixed(1), open: window.aiKartan.pixel.tillstand().filter((t) => t.glugg > 0.99).map((t) => t.stad) }));
    say("a press tries again, and the pixel city is there", q2.on && q2.pitch === 45 && q2.open.join() === "stockholm", JSON.stringify(q2));
    await context.close();
  }
  // a phone
  {
    const context = await browser.createBrowserContext(), p4 = await context.newPage();
    await p4.setViewport({ width: 390, height: 844, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
    await p4.goto(address, { waitUntil: "load" });
    await p4.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
    await sleep(1500);
    const button = await p4.$("#fraga-utforska");
    if (button && await button.isIntersectingViewport()) { await button.tap(); await sleep(1800); }
    await p4.evaluate(() => { const k = window.aiKartan.karta; k.jumpTo({ center: [18.07, 59.325] }); k.jumpTo({ zoom: 12.5 }); });
    await sleep(6000);
    const q = await p4.evaluate(() => { const k = window.aiKartan.karta, t = window.aiKartan.pixel.tillstand().find((x) => x.avvikelse !== null), b = document.querySelector(".pixelbrytare").getBoundingClientRect(); return { pitch: +k.getPitch().toFixed(1), open: t ? +t.glugg.toFixed(2) : 0, apart: t ? +t.avvikelse.toFixed(2) : null, button: [Math.round(b.left), Math.round(b.top), Math.round(b.width)] }; });
    say("at phone width: the pixel city is there and agrees with the map", q.pitch === 45 && q.open === 1 && q.apart !== null && q.apart < 4 && q.button[2] > 30, JSON.stringify(q));
    if (out) await p4.screenshot({ path: path.join(out, "sajt-6-telefon.jpg"), type: "jpeg", quality: 82 });
    await context.close();
  }
  console.log("     requests that failed: " + JSON.stringify(failed.slice(0, 6)));
  console.log(results.every(Boolean) ? "ALL OK (" + results.length + ")" : "FAILED: " + results.filter((r) => !r).length + " of " + results.length);
  await browser.close();
  process.exit(results.every(Boolean) ? 0 : 1);
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
