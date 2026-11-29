// Pictures of places in the site's pixel map, to look at what is drawn there.
// usage (project root): node docs/prov/bild_sajt.cjs <address> <folder> <name,lng,lat,zoom[,wait s[,x,y,w,h]]> [...]  [--eval "js run before each picture"]
const puppeteer = require(require.resolve("puppeteer", { paths: [process.cwd()] }));
const fs = require("fs"), path = require("path");
const args = process.argv.slice(2);
const at = args.indexOf("--eval");
const before = at >= 0 ? args.splice(at, 2)[1] : null;
const af = args.indexOf("--after");
const after = af >= 0 ? Number(args.splice(af, 2)[1]) : 0;
const address = args[0].replace(/\/$/, ""), out = args[1], places = args.slice(2).map((p) => p.split(","));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await puppeteer.launch({ headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist", "--window-size=1440,900"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  page.on("pageerror", (e) => console.log("PAGE ERROR", e.message.slice(0, 300)));
  await page.goto(address + "/", { waitUntil: "load" });
  await page.waitForFunction(() => window.aiKartan && window.aiKartan.karta && window.aiKartan.pixel, { timeout: 60000 });
  await sleep(1500);
  const button = await page.$("#fraga-utforska");
  if (button && await button.isIntersectingViewport()) { await button.click(); await sleep(1800); }
  const fold = await page.$("#falla");
  if (fold) { await fold.click(); await sleep(800); }
  for (const [name, lng, lat, zoom, wait, x, y, w, h, z] of places) {
    await page.evaluate((lng, lat, zoom) => { const k = window.aiKartan.karta; k.jumpTo({ center: [lng, lat], zoom: 13.5 }); k.jumpTo({ center: [lng, lat], zoom }); }, Number(lng), Number(lat), Number(zoom));
    await sleep(1000 * Number(wait || 10));
    if (before) { console.log(name, "eval:", JSON.stringify(await page.evaluate(before))); await sleep(1000 * after); }
    // the whole page is taken and cut afterwards: a clip makes the page change its size
    const file = path.join(out, name + ".png");
    await page.screenshot({ path: file });
    if (w) {
      const sharp = null;
      const { execFileSync } = require("child_process");
      execFileSync(path.join(process.cwd(), ".venv", "Scripts", "python.exe"), ["-c", "import sys\nfrom PIL import Image\nf,x,y,w,h,z=sys.argv[1],*map(int,sys.argv[2:7])\nim=Image.open(f).crop((x,y,x+w,y+h))\nim=im.resize((w*z,h*z),Image.NEAREST)\nim.save(f)", file, x, y, w, h, z || "2"]);
    }
    const l = await page.evaluate(() => window.aiKartan.pixel.livprov());
    console.log(name, JSON.stringify({ mpp: l && l.mpp, bilarIRutan: l && l.bilarIRutan, tag: l && l.tag, farjor: l && l.farjor, batar: l && l.batar }));
  }
  await browser.close();
})().catch((e) => { console.error("FAILED", e); process.exit(1); });
