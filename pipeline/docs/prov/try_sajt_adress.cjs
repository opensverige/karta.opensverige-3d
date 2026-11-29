// Does the detail view say what the map shows about the address? (18 Nov 2026: a lit house in the
// pixel city while the detail view said only "Stockholm, Stockholms län".)
// usage (project root): node docs/prov/try_sajt_adress.cjs [address of the site, default http://localhost:4321]
// Against localhost the site must run with PUBLIC_PIXELKARTA_URL pointing at docs/prov/bildtjanst_lokal.cjs.
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const fs = require("fs");
const site = (process.argv[2] || "http://localhost:4321").replace(/\/$/, "");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// id, what the panel's place line must say, and what the organisation page's position row must say
const CASES = [
  { id: "bitnomad", panel: [/^Exakt adress enligt bitnomad\.se\. Huset tänds i pixelstaden Stockholm\.$/], exakt: true, sida: /^Exakt adress \(59\.26\d\d, 18\.03\d\d\)/ },
  { id: "voidleap", panel: [/^Exakt adress enligt aigothenburg\.com\. Huset tänds i pixelstaden Göteborg\.$/], exakt: true, sida: /^Exakt adress/ },
  { id: "hiasynth", panel: [/^Ingen bekräftad adress än: flyter i vattnet\. Lägg till adress så tänds huset\.$/], exakt: false, sida: /^Bara kommun, ingen exakt adress än\. Lägg till adress/ },
  { id: "recnote", panel: [/^Exakt adress enligt recnote\.ai\.$/], exakt: true, sida: /^Exakt adress/ },
];
let fel = 0, ok = 0;
const check = (cond, what) => { if (cond) { ok += 1; console.log("ok  ", what); } else { fel += 1; console.log("FEL ", what); } };

(async () => {
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  fs.mkdirSync("docs/prov/bilder-sajt-adress", { recursive: true });
  for (const c of CASES) {
    await page.goto(`${site}/?org=${c.id}`, { waitUntil: "load" });
    await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
    await sleep(7000);
    const panel = await page.evaluate(() => {
      const not = document.querySelector(".detalj .rutor__not");
      return not ? { text: not.textContent.trim(), exakt: not.classList.contains("rutor__not--exakt"), href: not.querySelector("a")?.getAttribute("href") } : null;
    });
    check(panel && c.panel.some((re) => re.test(panel.text)), `${c.id}: panel says ${JSON.stringify(panel && panel.text)}`);
    check(panel && panel.exakt === c.exakt, `${c.id}: filled marker ${c.exakt ? "for an exact address" : "absent without one"}`);
    if (c.exakt) check(panel && /^https?:\/\//.test(panel.href || ""), `${c.id}: the source is a link (${panel && panel.href})`);
    await page.screenshot({ path: `docs/prov/bilder-sajt-adress/${c.id}.png` });
    await page.goto(`${site}/organisation/${c.id}`, { waitUntil: "load" });
    const rad = await page.evaluate(() => document.querySelector("#falt-coordinates td")?.textContent.replace(/\s+/g, " ").trim() || null);
    check(rad && c.sida.test(rad), `${c.id}: organisation page says ${JSON.stringify(rad)}`);
  }
  check(errors.length === 0, `no page errors ${errors.length ? JSON.stringify(errors.slice(0, 3)) : ""}`);
  await browser.close();
  console.log(fel ? `${fel} FAILED, ${ok} ok` : `ALL OK (${ok})`);
  process.exit(fel ? 1 : 0);
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
