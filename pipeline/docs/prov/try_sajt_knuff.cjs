// The pixel map in the site: the nudge for one without an exact address (15 Nov 2026, Gustaf:
// "jag saknar även att man blir nudgad att ange exakt adress").
//   1 one afloat in a pixel city: the nudge is there, with the city's count, the picture and a way on
//   2 one with an address, one outside the pixel cities, and the pixel map off: no nudge
//   3 phone width
// usage (project root): node docs/prov/try_sajt_knuff.cjs <address of the site> <folder for pictures>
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
  // How many houses are lit in Stockholm, from the picture service's own file: houses, not
  // organisations (several share a house; until 16 Nov 2026 the nudge counted the organisations).
  let lit = null;
  page.on("response", async (r) => { if (/karta\.json$/.test(r.url()) && r.ok()) { try { const c = (await r.json()).cities.find((c) => c.id === "stockholm"); lit = new Set(Object.values(c.addresses).filter((h) => c.houses[h])).size; } catch { /* not this one */ } } });
  const open = async (id) => {
    await page.goto(address + "/?org=" + id, { waitUntil: "load" });
    await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
    await sleep(7000);
  };
  const nudge = () => page.evaluate(() => {
    const a = document.querySelector("#vy-detalj .tandhus");
    if (!a) return null;
    const img = a.querySelector("img"), r = a.getBoundingClientRect();
    return { text: a.textContent.replace(/\s+/g, " ").trim(), href: a.href, target: a.target, picture: !!img && img.complete && img.naturalWidth > 0, box: [Math.round(r.width), Math.round(r.height)], note: (document.querySelector("#vy-detalj .rutor__not") || {}).textContent || "" };
  });

  /* 1 */
  await open("6g-ai-sweden");
  let n = await nudge();
  say("1 afloat in Stockholm: the nudge with the city's count, the picture and the button", !!n && lit > 20 && n.text === `${lit} hus är tända i Stockholm. Ert är inte det än. Tänd ert hus` && n.picture && n.target === "_blank", JSON.stringify(n) + " houses lit: " + lit);
  say("1 the way on: the correction form, with the organisation and the field filled in", !!n && n.href.startsWith("https://github.com/opensverige/ai-kartan/issues/new?template=rattelse.yml") && n.href.includes("organisation=6g-ai-sweden") && n.href.includes("falt=coordinates"), n && n.href.slice(0, 200));
  say("1 the place note says the same thing", !!n && /flyter i vattnet/.test(n.note) && /så tänds huset/.test(n.note), n && n.note);
  await page.screenshot({ path: path.join(out, "1-knuff.png") });

  /* 2 */
  await open("ai-vision-sweden");
  say("2 one with an address: no nudge", (await nudge()) === null);
  await open("sva");
  say("2 one without an address outside the pixel cities: no nudge", (await nudge()) === null);
  await open("6g-ai-sweden");
  await page.evaluate(() => document.querySelector(".pixelbrytare").click());
  await sleep(3500);
  say("2 the pixel map off: the nudge goes", (await nudge()) === null);
  await page.evaluate(() => document.querySelector(".pixelbrytare").click());
  await sleep(4500);
  n = await nudge();
  say("2 on again: the nudge is back", !!n && n.text.startsWith(lit + " hus"));

  /* 3 */
  await page.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true, deviceScaleFactor: 2 });
  await sleep(2500);
  await open("6g-ai-sweden");
  n = await nudge();
  const wide = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1);
  say("3 phone width: the nudge is there and nothing sticks out sideways", !!n && n.box[0] <= 390 && !wide, JSON.stringify(n && n.box));
  await page.screenshot({ path: path.join(out, "3-telefon.png") });

  say("no page errors", errors.length === 0, JSON.stringify(errors));
  console.log(results.every(Boolean) ? "ALL OK (" + results.length + ")" : "FAILED: " + results.filter((r) => !r).length + " of " + results.length);
  await browser.close();
  process.exit(results.every(Boolean) ? 0 : 1);
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
