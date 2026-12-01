// Renders cells from Google Photorealistic 3D Tiles through Cesium ion.
//
//   node render.mjs --camera <cell>.camera.json --out <cell>.google.png
//   node render.mjs --jobs <jobs.json> [--max-sessions N] [--workers N]
//
// rutor render writes the camera file, or for several cells a jobs file, a JSON list of
// {"id", "view", "out"}, and calls this. The Cesium ion token comes from CESIUM_ION_TOKEN in
// the environment and goes only to the page, never into a URL we log.
//
// Cesium ion meters one request for this asset: GET /v1/assets/<id>/endpoint, made when the
// tileset is loaded. So a worker launches Chrome once, sets the Viewer up once, loads the
// tileset once, and draws every job it is given by moving the camera. It loads the tileset
// again only when the session is old, a tile is refused or Chrome has to be started again.
// --max-sessions caps those loads; a job that would need one more fails with exit 6.
//
// Exit codes follow rutor: 3 for the environment or the token, 4 for the network or the tiles,
// 6 when the session budget is used up. With --camera the last stdout line is a JSON summary.
// With --jobs every job prints one JSON line as it ends, and the last line is {"worker": ...}.

import { createServer } from "node:http";
import { createHash } from "node:crypto";
import { createRequire } from "node:module";
import { copyFileSync, existsSync } from "node:fs";
import { readFile, writeFile } from "node:fs/promises";
import { dirname, extname, join, relative, resolve, isAbsolute } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);

// Bumped when anything that changes the picture changes: it is part of every request id.
const RENDER_CONFIG_VERSION = 1;
// Google: "at least three hours of tile requests from a single root tileset request". The
// tileset is loaded again before that, so no job runs on a session at its end.
const SESSION_MINUTES = 150;
// Chrome is started again when the page holds this much JavaScript heap. The tileset's own
// cache is bounded by Cesium (cacheBytes), so this is a guard, not a schedule.
const RECYCLE_HEAP_BYTES = 1.5 * 1024 ** 3;
const MAX_WORKERS = 4;
// The installed CesiumJS, for the request id. Missing until npm ci; setup() says so then.
const CESIUM_PACKAGE = (() => {
  try {
    return require("cesium/package.json").version;
  } catch {
    return "missing";
  }
})();

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json",
  ".wasm": "application/wasm",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".svg": "image/svg+xml",
  ".ktx2": "image/ktx2",
  ".xml": "application/xml",
  ".txt": "text/plain; charset=utf-8",
};

class Failure extends Error {
  constructor(code, message, extra = {}) {
    super(message);
    this.code = code;
    Object.assign(this, extra);
  }
}

function arg(flag, fallback) {
  const index = process.argv.indexOf(flag);
  if (index === -1 || index + 1 >= process.argv.length) {
    if (fallback !== undefined) return fallback;
    throw new Failure(3, `missing ${flag}`);
  }
  return process.argv[index + 1];
}

function inside(root, target) {
  const rel = relative(root, target);
  return rel !== "" && !rel.startsWith("..") && !isAbsolute(rel);
}

/* Cesium ion's address. Only a server on this machine may stand in for it: the tests' fake. */
function ionServer() {
  const raw = (process.env.PIXELBYGGET_ION_SERVER || "").trim();
  if (!raw) return null;
  let url;
  try {
    url = new URL(raw);
  } catch {
    throw new Failure(3, "PIXELBYGGET_ION_SERVER is not an address");
  }
  if (!["127.0.0.1", "localhost", "[::1]"].includes(url.hostname)) {
    throw new Failure(3, "PIXELBYGGET_ION_SERVER must be on this machine");
  }
  return url.href;
}

function serve(cesiumBuild) {
  const pageRoot = join(here, "page");
  const server = createServer(async (request, response) => {
    const url = new URL(request.url || "/", "http://127.0.0.1");
    let file = null;
    if (url.pathname === "/favicon.ico") {
      response.writeHead(204);
      response.end();
      return;
    }
    if (url.pathname === "/" || url.pathname === "/index.html") {
      file = join(pageRoot, "index.html");
    } else if (url.pathname.startsWith("/page/")) {
      file = resolve(pageRoot, url.pathname.slice("/page/".length));
      if (!inside(pageRoot, file)) file = null;
    } else if (url.pathname.startsWith("/cesium/")) {
      file = resolve(cesiumBuild, decodeURIComponent(url.pathname.slice("/cesium/".length)));
      if (!inside(cesiumBuild, file)) file = null;
    }
    if (!file || !existsSync(file)) {
      response.writeHead(404);
      response.end();
      return;
    }
    try {
      const body = await readFile(file);
      response.writeHead(200, { "Content-Type": MIME[extname(file).toLowerCase()] || "application/octet-stream" });
      response.end(body);
    } catch {
      response.writeHead(500);
      response.end();
    }
  });
  return new Promise((done, fail) => {
    server.once("error", fail);
    server.listen(0, "127.0.0.1", () => done({ server, port: server.address().port }));
  });
}

function chromeArgs(mode) {
  const shared = ["--hide-scrollbars", "--mute-audio", "--enable-webgl", "--ignore-gpu-blocklist", "--disable-dev-shm-usage"];
  if (mode === "swiftshader") return [...shared, "--use-angle=swiftshader", "--enable-unsafe-swiftshader"];
  if (process.platform === "win32") return [...shared, "--use-angle=d3d11", "--enable-gpu"];
  if (process.platform === "darwin") return [...shared, "--use-angle=metal", "--enable-gpu"];
  return [...shared, "--use-angle=gl-egl", "--enable-gpu", "--disable-gpu-sandbox"];
}

/* What this process did, for the ledger rutor keeps. "endpoint" is counted from Chrome's own
   network log, not from our intentions: it is the number Cesium ion saw. */
function newCounts() {
  return {
    jobs: 0,
    images: 0,
    failed: 0,
    deduplicated: 0,
    browsers: 0,
    pages: 0,
    viewers: 0,
    tilesets: 0,
    endpoint: 0,
    endpointRefused: 0,
    root: 0,
    tiles: 0,
    tileErrors: 0,
    bytes: 0,
    restarts: 0,
    renewals: 0,
    renderMs: 0,
    peakHeap: 0,
    uptimeMs: 0,
  };
}

/* A request id: everything that decides the picture, and the renderer's version. */
function requestId(view) {
  const canonical = (value) =>
    Array.isArray(value)
      ? value.map(canonical)
      : value && typeof value === "object"
        ? Object.fromEntries(Object.keys(value).sort().map((key) => [key, canonical(value[key])]))
        : value;
  const body = JSON.stringify({ v: RENDER_CONFIG_VERSION, cesium: CESIUM_PACKAGE, view: canonical(view) });
  return createHash("sha256").update(body).digest("hex").slice(0, 24);
}

/* Jobs near each other run one after the other, so tiles still in the cache are used again.
   A Morton order of the camera position on a 500 m grid; the input order breaks ties. */
function spatialOrder(jobs) {
  const key = (job) => {
    const [x, y, z] = job.view.position.map((v) => Math.max(0, Math.floor(v / 500) + 2 ** 20));
    let code = 0n;
    for (let bit = 20; bit >= 0; bit -= 1) {
      code = (code << 3n) | (BigInt((x >> bit) & 1) << 2n) | (BigInt((y >> bit) & 1) << 1n) | BigInt((z >> bit) & 1);
    }
    return code;
  };
  return jobs
    .map((job, index) => ({ job, index, code: key(job) }))
    .sort((a, b) => (a.code < b.code ? -1 : a.code > b.code ? 1 : a.index - b.index))
    .map((entry) => entry.job);
}

function describe(error, problems) {
  const message = error instanceof Error ? error.message : String(error);
  const seen = problems.length ? ` (${problems.slice(-3).join("; ")})` : "";
  return { message, seen, text: message + seen };
}

/* One Chrome, one page, one Viewer, one tileset. Jobs come one at a time. */
class Worker {
  constructor({ puppeteer, port, token, ion, shared, counts, mode, sessionMs }) {
    this.puppeteer = puppeteer;
    this.port = port;
    this.token = token;
    this.ion = ion;
    this.shared = shared;
    this.sessionMs = sessionMs;
    this.counts = counts;
    this.mode = mode;
    this.browser = null;
    this.page = null;
    this.tilesetAt = 0;
    this.tilesetAsset = null;
    this.problems = [];
    this.gl = "";
    this.width = 0;
    this.height = 0;
  }

  async open(width, height) {
    this.problems = [];
    this.browser = await this.puppeteer.launch({ headless: true, protocolTimeout: 600000, args: chromeArgs(this.mode) });
    this.counts.browsers += 1;
    this.page = await this.browser.newPage();
    this.counts.pages += 1;
    this.page.setDefaultTimeout(600000);
    this.page.on("pageerror", (error) => this.problems.push(error.message));
    this.page.on("error", (error) => {
      this.crashed = error.message || "the page crashed";
    });
    await this.watch();
    await this.page.setViewport({ width, height, deviceScaleFactor: 1 });
    this.width = width;
    this.height = height;
    await this.page.goto(`http://127.0.0.1:${this.port}/`, { waitUntil: "domcontentloaded" });
    await this.page.waitForFunction("window.Cesium && window.setupViewer", { timeout: 60000 });
    this.gl = await this.page.evaluate(() => {
      const gl2 = document.createElement("canvas").getContext("webgl2");
      if (!gl2) return "none";
      const info = gl2.getExtension("WEBGL_debug_renderer_info");
      return String(info ? gl2.getParameter(info.UNMASKED_RENDERER_WEBGL) : gl2.getParameter(gl2.RENDERER));
    });
    await this.page.evaluate(() => window.setupViewer());
    this.counts.viewers += 1;
    this.tilesetAt = 0;
    this.tilesetAsset = null;
    this.openedAt = performance.now();
  }

  /* Counts what Chrome fetched. The query string carries the token, so only paths are read. */
  async watch() {
    const cdp = await this.page.createCDPSession();
    await cdp.send("Network.enable");
    const kinds = new Map();
    const local = `http://127.0.0.1:${this.port}/`;
    cdp.on("Network.responseReceived", ({ requestId: id, response, type }) => {
      if (type === "Preflight") return;
      if (response.url.startsWith(local)) return;
      let path;
      try {
        path = new URL(response.url).pathname;
      } catch {
        return;
      }
      if (/\/v1\/assets\/\d+\/endpoint$/.test(path)) {
        kinds.set(id, response.status === 200 ? "endpoint" : "refused");
        if (response.status !== 200) this.problems.push(`${response.status} ${path}`);
      } else if (response.status >= 400) {
        kinds.set(id, "tileError");
        this.problems.push(`${response.status} ${path}`);
      } else if (/\/root\.json$/.test(path)) {
        kinds.set(id, "root");
      } else {
        kinds.set(id, "tile");
      }
    });
    cdp.on("Network.loadingFinished", ({ requestId: id, encodedDataLength }) => {
      const kind = kinds.get(id);
      kinds.delete(id);
      if (!kind) return;
      if (kind === "endpoint") this.counts.endpoint += 1;
      else if (kind === "refused") this.counts.endpointRefused += 1;
      else if (kind === "root") this.counts.root += 1;
      else if (kind === "tile") this.counts.tiles += 1;
      else if (kind === "tileError") this.counts.tileErrors += 1;
      this.counts.bytes += encodedDataLength;
    });
  }

  /* The budget is shared by every worker of the pool and taken before the request is made. */
  async loadTileset(asset) {
    const shared = this.shared;
    if (shared.left !== null) {
      if (shared.left <= 0) {
        throw new Failure(6, `the Cesium ion budget for this run is used up (${shared.budget} sessions); nothing more was asked`, {
          stop: true,
        });
      }
      shared.left -= 1;
    }
    this.counts.tilesets += 1;
    try {
      await this.page.evaluate((config) => window.loadTileset(config), { token: this.token, ionServer: this.ion, asset });
    } catch (error) {
      throw this.classify(error);
    }
    this.tilesetAt = performance.now();
    this.tilesetAsset = asset;
  }

  /* A refusal of the token or of the quota stops everything: asking again would only be
     refused again, and a used-up quota is not mended by retrying. */
  classify(error) {
    if (error instanceof Failure) return error;
    const { text } = describe(error, this.problems);
    const auth = /endpoint answered 40[13]\b|\b40[13] [^;]*\/endpoint\b|unauthori[sz]ed|invalid token|access token/i.test(text);
    const quota = /\b429\b/.test(text);
    const lost = /context lost|Target closed|Session closed|crash|Protocol error/i.test(text) || Boolean(this.crashed);
    const tile = /tiles failed to load/.test(text);
    if (auth) return new Failure(3, `Cesium ion refused the token${describe(error, this.problems).seen}`, { stop: true });
    if (quota) return new Failure(4, `the Cesium ion quota is used up for now${describe(error, this.problems).seen}`, { stop: true, quota: true });
    return new Failure(4, text, { lost, tile });
  }

  async ready(view) {
    if (this.crashed || !this.page) {
      await this.restart(view.width, view.height);
    } else if (view.width !== this.width || view.height !== this.height) {
      await this.page.setViewport({ width: view.width, height: view.height, deviceScaleFactor: 1 });
      await this.page.evaluate(() => window.dispatchEvent(new Event("resize")));
      this.width = view.width;
      this.height = view.height;
    }
    const old = this.tilesetAt && performance.now() - this.tilesetAt > this.sessionMs;
    if (!this.tilesetAt || old || this.tilesetAsset !== view.ion_asset) {
      if (this.tilesetAt) this.counts.renewals += 1;
      await this.loadTileset(view.ion_asset);
    }
  }

  async restart(width, height) {
    this.counts.restarts += 1;
    await this.close();
    this.crashed = null;
    await this.open(width, height);
  }

  async draw(view) {
    const started = performance.now();
    let result;
    try {
      result = await this.page.evaluate((v) => window.renderView(v), view);
    } catch (error) {
      throw this.classify(error);
    }
    if (!result.orthographic) throw new Failure(4, "the camera is not orthographic");
    if (result.width !== view.width || result.height !== view.height) {
      throw new Failure(4, `the canvas is ${result.width}x${result.height}, expected ${view.width}x${view.height}`);
    }
    this.counts.renderMs += performance.now() - started;
    return result;
  }

  /* One job. A refused tile may be a session at its end: the tileset is loaded anew and the
     job drawn once more. A lost page is started anew, once. Anything else is the job's failure. */
  async run(view, crash = false) {
    if (crash && process.env.PIXELBYGGET_RENDER_TEST_HOOKS === "1" && this.page) {
      // Tests only: the page dies the way a GPU process or renderer crash kills it.
      await this.page.goto("chrome://crash").catch(() => {});
      this.crashed = "the page crashed";
    }
    for (let attempt = 0; ; attempt += 1) {
      try {
        await this.ready(view);
        const result = await this.draw(view);
        await this.guard();
        return result;
      } catch (raw) {
        const error = raw instanceof Failure ? raw : this.classify(raw);
        if (error.stop || attempt >= 1) throw error;
        if (error.lost) {
          this.crashed = this.crashed || error.message;
          continue;
        }
        if (error.tile) {
          this.counts.renewals += 1;
          this.tilesetAt = 0;
          continue;
        }
        throw error;
      }
    }
  }

  /* After a job: a page that has grown too big, or lost its GPU context, is started again
     before the next job, not in the middle of one. */
  async guard() {
    const state = await this.page.evaluate(() => window.pageState());
    this.counts.peakHeap = Math.max(this.counts.peakHeap, state.heap);
    if (state.contextLost) this.crashed = "webgl context lost";
    else if (state.heap > RECYCLE_HEAP_BYTES) this.crashed = "the page grew too big";
  }

  async close() {
    if (this.openedAt) this.counts.uptimeMs += performance.now() - this.openedAt;
    this.openedAt = 0;
    const browser = this.browser;
    this.browser = null;
    this.page = null;
    this.tilesetAt = 0;
    if (browser) await browser.close().catch(() => {});
  }
}

/* Start a worker on the GPU. When the GPU cannot give WebGL2 the worker uses the software
   renderer. That is decided before the tileset is loaded, so it costs no session: a failure
   after the tileset was loaded fails on the software renderer too, and only costs one more. */
async function startWorker(options, width, height) {
  const worker = new Worker({ ...options, mode: "gpu" });
  try {
    await worker.open(width, height);
    if (worker.gl === "none") throw new Error("headless Chrome has no WebGL2 on the GPU");
    return worker;
  } catch (error) {
    await worker.close();
    if (process.env.PIXELBYGGET_RENDER_NO_FALLBACK) throw error;
    console.error(`gpu start failed (${error.message}), using the software renderer`);
    const software = new Worker({ ...options, mode: "swiftshader" });
    await software.open(width, height);
    return software;
  }
}

async function setup() {
  const token = (process.env.CESIUM_ION_TOKEN || "").trim();
  if (!token) throw new Failure(3, "CESIUM_ION_TOKEN is not set");
  let puppeteer;
  let cesiumBuild;
  try {
    puppeteer = (await import("puppeteer")).default;
    cesiumBuild = join(dirname(require.resolve("cesium/package.json")), "Build", "Cesium");
  } catch {
    throw new Failure(3, `run npm ci in ${here}`);
  }
  return { token, puppeteer, cesiumBuild, ion: ionServer() };
}

function budgetArg() {
  const raw = arg("--max-sessions", "");
  if (raw === "") return null;
  const value = Number(raw);
  if (!Number.isInteger(value) || value < 0) throw new Failure(3, "--max-sessions must be a whole number");
  return value;
}

/* The queue: jobs in spatial order, identical jobs drawn once, workers pulling one at a time. */
async function runJobs(jobs, { workers: wanted, budget, report, sessionMinutes = SESSION_MINUTES }) {
  const { token, puppeteer, cesiumBuild, ion } = await setup();
  const counts = newCounts();
  counts.jobs = jobs.length;
  const { server, port } = await serve(cesiumBuild);
  const byId = new Map();
  const unique = [];
  for (const job of jobs) {
    const id = requestId(job.view);
    if (byId.has(id)) {
      byId.get(id).copies.push(job);
      counts.deduplicated += 1;
    } else {
      const entry = { id, job, copies: [] };
      byId.set(id, entry);
      unique.push(entry);
    }
  }
  const queue = spatialOrder(unique.map((entry) => ({ ...entry.job, entry })));
  const pool = [];
  let stopped = null;
  let worst = 0;
  const started = performance.now();
  // One budget for the whole pool: every worker's tileset counts against it.
  const options = { puppeteer, port, token, ion, counts, shared: { left: budget, budget }, sessionMs: sessionMinutes * 60000 };
  try {
    const size = Math.max(1, Math.min(wanted, MAX_WORKERS, queue.length));
    const lane = async () => {
      let worker = null;
      while (queue.length) {
        const job = queue.shift();
        const t0 = performance.now();
        if (stopped) {
          report({ job: job.id, ok: false, code: stopped.code, error: `not drawn: ${stopped.message}` });
          counts.failed += 1;
          continue;
        }
        try {
          if (!worker) {
            worker = await startWorker(options, job.view.width, job.view.height);
            pool.push(worker);
          }
          const result = await worker.run(job.view, job.crash === true);
          const comma = result.png.indexOf(",");
          await writeFile(job.out, Buffer.from(result.png.slice(comma + 1), "base64"));
          for (const copy of job.entry.copies) copyFileSync(job.out, copy.out);
          const ms = Math.round(performance.now() - t0);
          const line = {
            ok: true,
            ms,
            request: job.entry.id,
            cesium: result.cesium,
            tiles: result.tiles,
            heights: result.heights,
            gl: worker.gl,
            heading: result.heading.toFixed(3),
            pitch: result.pitch.toFixed(3),
          };
          counts.images += 1 + job.entry.copies.length;
          report({ job: job.id, ...line });
          for (const copy of job.entry.copies) report({ job: copy.id, ...line, copyOf: job.id });
        } catch (raw) {
          const error = raw instanceof Failure ? raw : new Failure(4, raw instanceof Error ? raw.message : String(raw));
          counts.failed += 1 + job.entry.copies.length;
          worst = worst === 3 || error.code === 3 ? 3 : Math.max(worst, error.code);
          report({ job: job.id, ok: false, code: error.code, error: error.message, request: job.entry.id });
          for (const copy of job.entry.copies) report({ job: copy.id, ok: false, code: error.code, error: error.message });
          if (error.stop) stopped = error;
          if (worker && worker.crashed) {
            // A page that could not be started again is not used for more jobs.
            await worker.close();
            pool.splice(pool.indexOf(worker), 1);
            worker = null;
          }
        }
      }
    };
    await Promise.all(Array.from({ length: size }, lane));
  } finally {
    for (const worker of pool) await worker.close();
    await new Promise((done) => server.close(() => done()));
  }
  counts.wallMs = Math.round(performance.now() - started);
  counts.renderMs = Math.round(counts.renderMs);
  counts.uptimeMs = Math.round(counts.uptimeMs);
  return { counts, worst };
}

async function mainJobs() {
  const jobs = JSON.parse(await readFile(arg("--jobs"), "utf8"));
  if (!Array.isArray(jobs) || !jobs.every((job) => job && typeof job.id === "string" && job.view && typeof job.out === "string")) {
    throw new Failure(3, "the jobs file must be a list of {id, view, out}");
  }
  const workers = Number(arg("--workers", "1"));
  if (!Number.isInteger(workers) || workers < 1) throw new Failure(3, "--workers must be 1 or more");
  const sessionMinutes = Number(arg("--session-minutes", String(SESSION_MINUTES)));
  if (!(sessionMinutes > 0 && sessionMinutes <= SESSION_MINUTES)) throw new Failure(3, `--session-minutes must be above 0 and at most ${SESSION_MINUTES}`);
  const { counts, worst } = await runJobs(jobs, {
    workers,
    sessionMinutes,
    budget: budgetArg(),
    report: (line) => console.log(JSON.stringify(line)),
  });
  console.log(JSON.stringify({ worker: counts }));
  process.exitCode = worst;
}

async function mainCamera() {
  const view = JSON.parse(await readFile(arg("--camera"), "utf8"));
  const out = arg("--out");
  let line = null;
  const { counts } = await runJobs([{ id: "cell", view, out }], {
    workers: 1,
    budget: budgetArg(),
    report: (said) => {
      line = said;
    },
  });
  if (!line || !line.ok) {
    // What it cost is said even when nothing came of it: rutor's ledger counts the requests.
    console.log(JSON.stringify({ worker: counts }));
    throw new Failure(line ? line.code : 4, line ? line.error : "nothing was drawn");
  }
  const { job: _job, ok: _ok, ms: _ms, request, ...rest } = line;
  console.log(JSON.stringify({ ...rest, request, counts }));
}

const main = process.argv.includes("--jobs") ? mainJobs : mainCamera;
main().catch((error) => {
  console.error(`error: ${error instanceof Error ? error.message : String(error)}`);
  process.exitCode = error instanceof Failure ? error.code : 3;
});
