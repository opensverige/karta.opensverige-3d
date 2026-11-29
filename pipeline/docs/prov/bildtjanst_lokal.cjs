// A local stand-in for the picture service, for trying the site on localhost (the Worker refuses
// localhost since 16 Nov 2026). Serves the same addresses as the Worker:
//   /v1/karta.json, /v1/oar/*, /v1/liv/*        from deploy/site/v1/ (scripts/make_site_files.py)
//   /v1/<map>.dzi, /v1/<map>_files/...           from tiles-webp/ (scripts/make_webp_tiles.py)
// usage (project root): node docs/prov/bildtjanst_lokal.cjs [port, default 4190]
// then start the site with PUBLIC_PIXELKARTA_URL=http://localhost:<port>/v1
const http = require("http");
const fs = require("fs");
const path = require("path");

const ROOT = path.resolve(__dirname, "..", "..");
const SITE = path.join(ROOT, "deploy", "site", "v1");
const TILES = path.join(ROOT, "tiles-webp");
const port = Number(process.argv[2] || 4190);
const TYPES = { ".json": "application/json; charset=utf-8", ".webp": "image/webp", ".png": "image/png", ".gz": "application/octet-stream", ".dzi": "application/xml" };

http.createServer((req, res) => {
  const headers = { "Access-Control-Allow-Origin": "*", "Cache-Control": "no-store" };
  const name = decodeURIComponent(new URL(req.url, "http://x").pathname).replace(/^\/v1\//, "");
  if (!/^[a-z0-9_/.-]+$/i.test(name) || name.includes("..")) {
    res.writeHead(400, headers).end();
    return;
  }
  const inSite = name === "karta.json" || name.startsWith("oar/") || name.startsWith("liv/");
  const file = path.join(inSite ? SITE : TILES, name);
  fs.readFile(file, (err, body) => {
    if (err) {
      res.writeHead(404, headers).end();
      return;
    }
    res.writeHead(200, { ...headers, "Content-Type": TYPES[path.extname(file)] || "application/octet-stream" }).end(body);
  });
}).listen(port, () => console.log(`local picture service on http://localhost:${port}/v1`));
