// After an upload of the site files: does production see the new houses? (16 Nov 2026: the four agencies of pull request 96)
// usage (project root): node docs/prov/kolla_produktion_hus.cjs <address of the site> <organisation id> [...]
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const address = process.argv[2].replace(/\/$/, ""), ids = process.argv.slice(3);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  let file = null;
  page.on("response", async (r) => { if (/karta\.json$/.test(r.url()) && r.ok()) { try { file = await r.json(); } catch { /* not this one */ } } });
  await page.goto(address + "/?org=" + ids[0], { waitUntil: "load" });
  await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
  await sleep(9000);
  const city = file && file.cities.find((c) => c.id === "stockholm");
  console.log("the service's file: Stockholm has", city ? Object.keys(city.addresses).length : "?", "with a house,", city ? Object.keys(city.water).length : "?", "in the water");
  for (const id of ids) console.log(id, city && city.addresses[id] ? "has a house" : city && city.water[id] ? "in the water" : "not in the file");
  console.log("the chosen one on the page:", JSON.stringify(await page.evaluate(() => window.aiKartan.pixel.husprov())));
  await page.screenshot({ path: "docs/prov/bilder-produktion/hus-" + ids[0] + ".png" });
  await browser.close();
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
