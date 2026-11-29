// The pixel map in the site: what moves, second round (16 Nov 2026, Gustaf: "de fade:ar iväg för
// snabbt, man ska nästan följa den", better boats and vehicles, a balloon or a plane, an easter egg).
//   1 a car can be followed: the median time a car is seen without a break is several seconds
//     (it was 1 s: the networks' seen/hidden bit was speckled)
//   2 zooming out past where cars show and in again leaves no junction held by a car that is gone
//   3 a dead end: cars turn round there instead of vanishing (counted over a while in a suburb)
//   4 balloons are over the city, one can be found and pressed: it burns and a message is shown
//   5 the plane comes with its banner
//   6 the easter egg in Stockholm: Vasa sails, sinks, and the message is shown; none in Göteborg
//   7 nothing of it for a visitor who asked for less motion; no page errors anywhere
// usage (project root): node docs/prov/try_sajt_liv2.cjs <address of the site> <folder for pictures>
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const fs = require("fs"), path = require("path");
const address = process.argv[2].replace(/\/$/, ""), out = process.argv[3];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const results = [];
  const say = (name, ok, more) => { results.push(ok); console.log((ok ? "ok   " : "FAIL ") + name + (more ? "  " + more : "")); };
  let page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  const errors = [];
  const listen = (p) => p.on("pageerror", (e) => errors.push(e.message.slice(0, 200)));
  listen(page);
  const open = async () => {
    await page.goto(address + "/", { waitUntil: "load" });
    await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
    await sleep(1500);
    const button = await page.$("#fraga-utforska");
    if (button && await button.isIntersectingViewport()) { await button.click(); await sleep(1800); }
  };
  // in two jumps: one jump from the whole country to deep in a city stops at the map's usual depth
  const go = (lng, lat, zoom, wait) => page.evaluate((lng, lat, zoom) => { const k = window.aiKartan.karta; k.jumpTo({ center: [lng, lat], zoom: Math.min(zoom, 13.5) }); k.jumpTo({ center: [lng, lat], zoom }); }, lng, lat, zoom).then(() => sleep(wait || 5000));
  const life = () => page.evaluate(() => window.aiKartan.pixel.livprov());
  const message = () => page.evaluate(() => { const b = document.querySelector(".pixelbesked"); return b && b.classList.contains("pixelbesked--visas") ? b.textContent : ""; });

  /* 1 */
  await open();
  await go(18.063, 59.334, 16.4, 12000);
  // the first plane comes within half a minute of the city opening
  let plane = null;
  for (let i = 0; i < 45 && !plane; i += 1) { await sleep(1000); plane = (await life()).flygplan; }
  say("5 the plane comes with its banner", !!plane, plane ? `"${plane}"` : "none in 45 s");
  await sleep(4000);
  await page.screenshot({ path: path.join(out, "5-flygplan.png") });
  await sleep(25000);
  let l = await life();
  // `foljs` is for the car one happens to look at (weighted by time); `syntes` counts every glimpse alike
  say("1 Norrmalm: the car one looks at is seen for at least 8 s without a break", !!l && l.lopp > 60 && l.foljs >= 8 && l.syntes >= 2.5, l && `followed ${l.foljs} s, median of all glimpses ${l.syntes} s, ${l.lopp} runs, ${l.bilarIRutan} cars in view`);
  await go(18.063, 59.334, 15.2, 30000);
  l = await life();
  say("1 the same further out", !!l && l.foljs >= 10 && l.syntes >= 4, l && `followed ${l.foljs} s, median ${l.syntes} s, ${l.bilarIRutan} cars in view`);
  await page.screenshot({ path: path.join(out, "1-norrmalm.png") });

  /* 2 */
  await go(18.063, 59.334, 16.2, 14000);
  const before = await life();
  await page.evaluate(() => window.aiKartan.karta.jumpTo({ zoom: 13.6 }));
  await sleep(2500);
  const far = await life();
  await page.evaluate(() => window.aiKartan.karta.jumpTo({ zoom: 16.2 }));
  await sleep(1200);
  const back = await life();
  say("2 far out there are no cars and no junction is held", !!far && far.bilar === 0 && far.korsningar === 0, far && `cars ${far.bilar}, junctions held ${far.korsningar} (close: ${before.korsningar})`);
  say("2 back in: every junction that is held is held by a car that is there", !!back && back.bilar > 30 && back.korsningar <= back.bilar, back && `cars ${back.bilar}, junctions held ${back.korsningar}, waiting ${back.vantar}`);
  await sleep(12000);
  l = await life();
  say("2 and few stand waiting a while later", !!l && l.vantar <= Math.max(6, l.bilar * 0.12), l && `waiting ${l.vantar} of ${l.bilar}`);

  /* 3 */
  await go(18.0, 59.36, 15.4, 40000); // Sundbyberg and Solna: streets of houses, with dead ends
  l = await life();
  say("3 cars have turned round in dead ends", !!l && l.vanda > 0, l && `turned ${l.vanda}, toned away ${l.tonade}`);

  /* 4 */
  await go(18.07, 59.33, 13.9, 9000);
  l = await life();
  say("4 balloons are over the city, and one is in view", !!l && l.ballonger > 20 && !!l.ballongIRutan, l && `${l.ballonger} balloons, in view at ${JSON.stringify(l.ballongIRutan)}, mpp ${l.mpp}`);
  // the figures that are pictures (16 Nov 2026, his renderings): the service lists them, and they are fetched
  say("4 the balloons are drawn from pictures", !!l && l.ballongbilder >= 1, l && `${l.ballongbilder} pictures`);
  await page.screenshot({ path: path.join(out, "4-ballonger.png") });
  if (l && l.ballongIRutan) {
    // nearer, with the balloon in the middle of the picture
    const at = await page.evaluate((p) => { const k = window.aiKartan.karta; const el = k.getContainer().getBoundingClientRect(); const m = k.unproject([p.x, p.y]); return { lng: m.lng, lat: m.lat, left: el.left, top: el.top }; }, l.ballongIRutan);
    await go(at.lng, at.lat, 15.6, 7000);
    l = await life();
    await page.screenshot({ path: path.join(out, "4-ballong-nara.png") });
    if (l.ballongIRutan) {
      await page.mouse.click(at.left + l.ballongIRutan.x, at.top + l.ballongIRutan.y);
      await sleep(500);
      const said = await message();
      const after = await life();
      say("4 a press on a balloon: it burns, and a message is shown", after.eldar === 1 && /ballong/i.test(said), `"${said}", burning ${after.eldar}`);
      await page.screenshot({ path: path.join(out, "4-ballong-tryckt.png") });
    } else say("4 a press on a balloon", false, "no balloon in view after going nearer");
  }

  /* 6: a new visit, so that she has not sailed already */
  await page.close();
  page = await browser.newPage();
  listen(page);
  await page.setViewport({ width: 1440, height: 900 });
  await open();
  await go(18.0935, 59.3203, 16.6, 9000);
  let v = (await life()).vasa;
  say("6 Vasa waits, and sets out when the water has been looked at", v === "väntar" || v === "seglar", v);
  for (let i = 0; i < 12 && v !== "seglar"; i += 1) { await sleep(1000); v = (await life()).vasa; }
  say("6 she sails", v === "seglar", v);
  say("6 and she is drawn from her picture", (await life()).skeppsbild === true);
  await sleep(25000);
  await page.screenshot({ path: path.join(out, "6-vasa-seglar.png") });
  for (let i = 0; i < 50 && v !== "sjunker"; i += 1) { await sleep(1000); v = (await life()).vasa; }
  say("6 she sinks", v === "sjunker", v);
  await sleep(9000);
  await page.screenshot({ path: path.join(out, "6-vasa-sjunker.png") });
  let said = "";
  for (let i = 0; i < 14 && !said; i += 1) { await sleep(1000); said = await message(); }
  say("6 and the message says what it was", /Vasa/.test(said) && /1628/.test(said), `"${said}"`);
  await sleep(6000);
  v = (await life()).vasa;
  say("6 once per visit: she is gone", v === "borta", v);
  const again = await page.evaluate(() => window.aiKartan.pixel.pask());
  say("6 the egg can be started by hand", again === true && (await life()).vasa === "seglar");
  await go(11.972, 57.707, 16.2, 12000);
  l = await life();
  const egg = await page.evaluate(() => window.aiKartan.pixel.pask());
  say("6 Göteborg has balloons and no egg", !!l && l.stad === "goteborg" && l.ballonger >= 3 && l.vasa === null && egg === false, l && `${l.ballonger} balloons, vasa ${l.vasa}`);

  /* 7 */
  await page.close();
  page = await browser.newPage();
  listen(page);
  await page.setViewport({ width: 1440, height: 900 });
  await page.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: "reduce" }]);
  await open();
  await go(18.063, 59.334, 16.2, 9000);
  l = await life();
  const canvases = await page.evaluate(() => document.querySelectorAll("canvas.pixelliv").length);
  say("7 less motion asked for: nothing of it is there", l === null && canvases === 0, JSON.stringify(l));
  say("7 no page errors", errors.length === 0, errors.join(" | "));

  await browser.close();
  const failed = results.filter((r) => !r).length;
  console.log(`\n${results.length - failed} of ${results.length} passed`);
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
