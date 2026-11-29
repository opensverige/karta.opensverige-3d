// The pixel map in the site: the maker's mark "Skapad av Gustaf Baltsar Garnow" (15 Nov 2026,
// after Gustaf asked where his credit was: it stood only in the small source line).
//   1 over the country: the mark with the name, the link, and the question under it
//   2 in a pixel city: the name, no question
//   3 switched off the mark is gone, on again it is back; gone in the members' view
//   4 it lies on nothing else that lies on the map: wide, narrow, panel folded away, phone
// usage (project root): node docs/prov/try_sajt_marke.cjs <address of the site> <folder for pictures> [file with a share link]
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const fs = require("fs"), path = require("path");
const address = process.argv[2].replace(/\/$/, ""), out = process.argv[3];
const share = process.argv[4] ? fs.readFileSync(process.argv[4], "utf8").trim() : null;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const results = [];
  const say = (name, ok, more) => { results.push(ok); console.log((ok ? "ok   " : "FAIL ") + name + (more ? "  " + more : "")); };
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message.slice(0, 200)));
  if (share) await page.goto(share, { waitUntil: "load" });
  const open = async () => {
    await page.goto(address + "/", { waitUntil: "load" });
    await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
    await sleep(1500);
    const button = await page.$("#fraga-utforska");
    if (button && await button.isIntersectingViewport()) { await button.click(); await sleep(1800); }
  };
  const go = (lng, lat, zoom, wait) => page.evaluate((lng, lat, zoom) => window.aiKartan.karta.jumpTo({ center: [lng, lat], zoom }), lng, lat, zoom).then(() => sleep(wait || 5000));
  // the mark as the visitor has it, and everything else on the map that it touches
  const mark = () => page.evaluate(() => {
    const m = document.querySelector(".skaparmarke");
    if (!m) return { there: false };
    const shown = (e) => { if (!e) return false; const s = getComputedStyle(e), r = e.getBoundingClientRect(); return s.display !== "none" && s.visibility !== "hidden" && r.width > 0 && r.height > 0; };
    const r = m.getBoundingClientRect(), area = document.querySelector(".kartyta").getBoundingClientRect();
    const others = [".karta__not", ".kartknappar", ".filterrad > *", "#oppna-filter", ".visa-panel", ".maplibregl-ctrl-bottom-right .maplibregl-ctrl", ".pixelbesked--visas", "#panel", ".medlemskort"];
    const touches = [];
    for (const sel of others) for (const e of document.querySelectorAll(sel)) {
      if (!shown(e) || e.contains(m)) continue;
      if (sel === "#panel" && innerWidth > 900) continue;   // beside the map on a wide screen
      const o = e.getBoundingClientRect();
      if (r.left < o.right && o.left < r.right && r.top < o.bottom && o.top < r.bottom) touches.push(sel);
    }
    // is it the mark itself that is on top where it stands?
    const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return { there: true, shown: shown(m), text: m.querySelector(".skaparmarke__rad").textContent.replace(/\s+/g, " ").trim(), question: shown(m.querySelector(".skaparmarke__fraga")), href: m.href, target: m.target, rel: m.rel,
      box: [Math.round(r.left - area.left), Math.round(r.top - area.top), Math.round(r.width), Math.round(r.height)], inside: r.left >= area.left && r.right <= area.right && r.top >= area.top && r.bottom <= area.bottom, onTop: !!top && m.contains(top), touches };
  });
  const fine = (m) => m.shown && m.inside && m.onTop && m.touches.length === 0;

  /* 1 */
  await open();
  await sleep(2500);
  let m = await mark();
  say("1 over the country: the mark, the name, the link", fine(m) && m.text === "Skapad av Gustaf Baltsar Garnow ↗" && m.href === "https://headless.design/" && m.target === "_blank" && /noopener/.test(m.rel), JSON.stringify(m));
  say("1 over the country: the question under the name", m.question);
  await page.screenshot({ path: path.join(out, "1-sverige.png") });

  /* 2 */
  await go(18.07, 59.325, 12.5, 7000);
  m = await mark();
  say("2 in Stockholm: the name, no question", fine(m) && !m.question, JSON.stringify(m));
  await page.screenshot({ path: path.join(out, "2-stockholm.png") });
  // the source line opened: it must not reach the mark
  const info = await page.$(".maplibregl-ctrl-attrib-button");
  if (info) { await info.click(); await sleep(600); }
  m = await mark();
  say("2 with the source line opened or shut the mark is still free", fine(m), JSON.stringify(m.touches));
  await page.screenshot({ path: path.join(out, "2-stockholm-kallrad.png") });
  if (info) { await info.click(); await sleep(300); }

  /* 3 */
  await page.click(".pixelbrytare");
  await sleep(3500);
  m = await mark();
  say("3 switched off: no mark", m.there && !m.shown);
  await page.click(".pixelbrytare");
  await sleep(4500);
  m = await mark();
  say("3 on again: the mark is back", fine(m), JSON.stringify(m.touches));
  const members = await page.$("#visa-medlemmar");
  if (members) {
    await members.click(); await sleep(4000);
    m = await mark();
    say("3 the members' view: no mark", !m.shown);
    await page.screenshot({ path: path.join(out, "3-medlemmar.png") });
    await page.click("#stang-medlemmar"); await sleep(4000);
    m = await mark();
    say("3 back from the members' view: the mark again", fine(m), JSON.stringify(m.touches));
  }

  /* 4 */
  const fold = await page.$("#falla");
  if (fold) {
    await fold.click(); await sleep(1500);
    m = await mark();
    say("4 the panel folded away: free", fine(m), JSON.stringify({ box: m.box, touches: m.touches, onTop: m.onTop, inside: m.inside }));
    await page.screenshot({ path: path.join(out, "4-utan-panel.png") });
  }
  for (const w of [1200, 1180, 1000, 901]) {
    await page.setViewport({ width: w, height: 760 });
    await sleep(2500);
    await open();
    await go(18.07, 59.325, 12.5, 6000);
    m = await mark();
    say("4 width " + w + ": free", fine(m), JSON.stringify({ box: m.box, touches: m.touches, onTop: m.onTop, inside: m.inside }));
    await page.screenshot({ path: path.join(out, "4-bredd-" + w + ".png") });
  }
  for (const [w, h] of [[390, 844], [320, 640]]) {
    await page.setViewport({ width: w, height: h, isMobile: true, hasTouch: true, deviceScaleFactor: 2 });
    await sleep(2500);
    await open();
    await sleep(2500);
    m = await mark();
    say("4 phone " + w + ": over the country, with the question, free", fine(m) && m.question, JSON.stringify({ box: m.box, touches: m.touches, onTop: m.onTop, inside: m.inside }));
    await page.screenshot({ path: path.join(out, "4-telefon-" + w + "-sverige.png") });
    await go(18.07, 59.325, 12.5, 7000);
    m = await mark();
    say("4 phone " + w + ": in Stockholm, free", fine(m) && !m.question, JSON.stringify({ box: m.box, touches: m.touches, onTop: m.onTop, inside: m.inside }));
    await page.screenshot({ path: path.join(out, "4-telefon-" + w + "-stockholm.png") });
  }

  say("no page errors", errors.length === 0, JSON.stringify(errors));
  console.log(results.every(Boolean) ? "ALL OK (" + results.length + ")" : "FAILED: " + results.filter((r) => !r).length + " of " + results.length);
  await browser.close();
  process.exit(results.every(Boolean) ? 0 : 1);
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
