// The site: dropping the choice from the map (16 Nov 2026, Gustaf: "När man klickar på en dot igen
// efter att den är markerad så bör den unselecta och visa kartan som vanligt igen. När man klickar
// utanför huset som den markerar så bör den unselecta också").
//   1 one with a house chosen (from the address): a press on the house keeps the choice
//   2 a press outside the house drops it: the city in colour again, no organisation in the address
//   3 a press on its dot chooses it; a press on the same dot again drops it (through the history)
//   4 a press on another dot while one is chosen: that one is chosen instead
//   5 one afloat in the water: a press on empty water drops it
//   6 the choices leave nothing behind in the browser's history; no page errors
// usage (project root): node docs/prov/try_sajt_avmarkera.cjs <address of the site> <folder for pictures>
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const fs = require("fs"), path = require("path");
const address = process.argv[2].replace(/\/$/, ""), out = process.argv[3];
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
  const open = async (query) => {
    await page.goto(address + "/" + query, { waitUntil: "load" });
    await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
    await sleep(9000);
  };
  // what is chosen: by the address, by the detail view, by the pixel map, and whether the city is toned
  const st = () => page.evaluate(() => ({
    org: new URLSearchParams(location.search).get("org"),
    detail: !document.querySelector("#vy-detalj").hidden,
    hus: window.aiKartan.pixel.husprov(),
    toned: !!document.querySelector(".pixelstad--tonad"),
    path: location.pathname,
  }));
  // Points in the map's box, in page coordinates. kind "house": on the chosen house and on no dot.
  // "empty": away from the house and from every dot. "dot": where the topmost dot is the one named.
  // "other": where the topmost dot is another one.
  const find = (kind, id) => page.evaluate((kind, id) => {
    const k = window.aiKartan.karta, box = k.getContainer().getBoundingClientRect();
    const layers = k.getStyle().layers.filter((l) => l.source === "orgs" || l.source === "vald").map((l) => l.id);
    const dots = ["punkter", "exakta-bas", "exakta-delade", "landmarken"].filter((l) => k.getLayer(l));
    const r = window.aiKartan.pixel.husprov().ruta;
    const inHouse = (x, y, m) => !!r && x >= r.x - m && x <= r.x + r.b + m && y >= r.y - m && y <= r.y + r.h + m;
    // the panel, the filters and the buttons lie over the map: only points where the map itself is on top
    const free = (x, y) => { const el = document.elementFromPoint(box.left + x, box.top + y); return !!el && el.tagName === "CANVAS" && k.getContainer().contains(el); };
    for (let y = 140; y < box.height - 120; y += 6) {
      for (let x = 60; x < box.width - 120; x += 6) {
        if (!free(x, y)) continue;
        const all = k.queryRenderedFeatures([x, y], { layers });
        if (kind === "house" && inHouse(x, y, -4) && !k.queryRenderedFeatures([[x - 14, y - 14], [x + 14, y + 14]], { layers }).length) return { x: box.left + x, y: box.top + y };
        if (kind === "empty" && !inHouse(x, y, 40) && !k.queryRenderedFeatures([[x - 30, y - 30], [x + 30, y + 30]], { layers }).length) return { x: box.left + x, y: box.top + y };
        if (kind === "dot" || kind === "other") {
          const top = k.queryRenderedFeatures([x, y], { layers: dots })[0];
          const name = top && String(top.properties.id);
          // every dot at the point is the same one: the press cannot be taken for a neighbour's
          const here = k.queryRenderedFeatures([[x - 5, y - 5], [x + 5, y + 5]], { layers: dots }).map((f) => String(f.properties.id));
          if (name && (kind === "dot" ? name === id : name !== id) && here.every((n) => n === name)) return { x: box.left + x, y: box.top + y, id: name };
        }
      }
    }
    return null;
  }, kind, id);
  const press = async (p) => { await page.mouse.click(p.x, p.y); await sleep(1800); };

  /* 1, 2 */
  const ID = "ai-vision-sweden";
  await open("?org=" + ID);
  let s = await st();
  say("0 chosen from the address: the house drawn, the city toned", s.org === ID && s.detail && s.hus.vald === ID && s.hus.ritat && s.toned, JSON.stringify(s));
  let p = await find("house");
  if (p) {
    await press(p);
    s = await st();
    say("1 a press on the house keeps the choice", s.org === ID && s.detail && s.hus.vald === ID && s.toned, JSON.stringify(p));
  } else say("1 a press on the house", false, "no point on the house free of dots");
  p = await find("empty");
  await press(p);
  s = await st();
  say("2 a press outside the house drops it", s.org === null && !s.detail && s.hus.vald === null && !s.toned, JSON.stringify({ at: p, ...s }));
  await page.screenshot({ path: path.join(out, "2-slappt.png") });

  /* 3 */
  p = await find("dot", ID);
  if (p) {
    await press(p);
    s = await st();
    say("3 a press on its dot chooses it", s.org === ID && s.detail && s.hus.vald === ID, JSON.stringify(p));
    await sleep(2500);
    // the same place: the map did not move, and the dot is where it was
    await press(p);
    s = await st();
    say("3 a press on the same dot again drops it", s.org === null && !s.detail && s.hus.vald === null && !s.toned, JSON.stringify(s));
    await page.screenshot({ path: path.join(out, "3-slappt-igen.png") });

    /* 4 */
    await press(p);
    const other = await find("other", ID);
    if (other) {
      await press(other);
      s = await st();
      say("4 a press on another dot chooses that one instead", s.org === other.id && s.detail, JSON.stringify({ other, org: s.org }));
      await press(other);
      s = await st();
      say("4 and a press on it again drops it", s.org === null && !s.detail, JSON.stringify(s));
    } else say("4 another dot", false, "none in view");
  } else say("3 its dot", false, "not found in view");

  /* 6, before the page is left */
  // Every drop of a choice made on the map went back through the history, so nothing is left in it:
  // the empty first page, the site, and at most the one entry a choice adds (kept for "forward").
  const entries = await page.evaluate(() => history.length);
  s = await st();
  say("6 the choices left nothing behind in the history", entries <= 3 && s.path === "/" && s.org === null, `${entries} entries`);

  /* 5 */
  await open("?org=6g-ai-sweden");
  s = await st();
  say("5 one afloat chosen", s.org === "6g-ai-sweden" && s.detail, JSON.stringify(s.hus));
  p = await find("empty");
  await press(p);
  s = await st();
  say("5 a press on empty water drops it", s.org === null && !s.detail, JSON.stringify({ at: p, org: s.org }));

  say("6 no page errors", errors.length === 0, errors.join(" | "));
  await browser.close();
  const failed = results.filter((r) => !r).length;
  console.log(`\n${results.length - failed} of ${results.length} passed`);
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
