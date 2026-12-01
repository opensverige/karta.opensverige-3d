// Measures the renderer against the fake ion in fake-ion.mjs. Spends no quota.
//
//   node test/bench.mjs [--mode per-image|worker] [--set same,nearby,dispersed] [--repeat N] [--out dir]
//
// per-image runs `node render.mjs --camera` once for every image, the way `rutor render` drew
// one cell per process. worker hands every camera to one `node render.mjs --jobs` process.
// The fake server's own count of endpoint requests is the number ion would meter.

import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { startFakeIon } from "./fake-ion.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const renderer = join(here, "..", "render.mjs");

function option(flag, fallback) {
  const at = process.argv.indexOf(flag);
  return at === -1 ? fallback : process.argv[at + 1];
}

function run(args, env) {
  return new Promise((done) => {
    const child = spawn(process.execPath, [renderer, ...args], { env, stdio: ["ignore", "pipe", "pipe"] });
    let out = "";
    let err = "";
    child.stdout.on("data", (chunk) => (out += chunk));
    child.stderr.on("data", (chunk) => (err += chunk));
    child.on("close", (code) => done({ code, out, err }));
  });
}

const lastJson = (text) => {
  const lines = text.trim().split(/\r?\n/).reverse();
  for (const line of lines) {
    try {
      return JSON.parse(line);
    } catch {
      /* not this one */
    }
  }
  return null;
};

async function main() {
  const mode = option("--mode", "per-image");
  const sets = option("--set", "same,nearby,dispersed").split(",");
  const repeat = Number(option("--repeat", "1"));
  const outDir = option("--out", mkdtempSync(join(tmpdir(), "rutor-bench-")));
  mkdirSync(outDir, { recursive: true });
  const cameras = JSON.parse(readFileSync(option("--cameras", join(here, "cameras.json")), "utf8"));
  const views = [];
  for (let r = 0; r < repeat; r += 1) for (const set of sets) views.push(...cameras[set].map((v) => ({ ...v, set })));

  const ion = await startFakeIon();
  const env = { ...process.env, CESIUM_ION_TOKEN: "fake.token.for-bench", PIXELBYGGET_ION_SERVER: ion.url };
  const started = performance.now();
  const images = [];
  let failures = 0;
  let reported = null;
  try {
    if (mode === "per-image") {
      for (const [i, view] of views.entries()) {
        const camera = join(outDir, `${i}.camera.json`);
        const out = join(outDir, `${i}-${view.cell}.png`);
        writeFileSync(camera, JSON.stringify(view));
        const t0 = performance.now();
        const done = await run(["--camera", camera, "--out", out], env);
        if (done.code !== 0) {
          failures += 1;
          console.error(done.err.trim().split(/\r?\n/).pop());
          continue;
        }
        images.push({ cell: view.cell, set: view.set, ms: performance.now() - t0, out });
        const summary = lastJson(done.out);
        reported = reported || { browsers: 0, pages: 0, viewers: 0, tilesets: 0, endpoint: 0 };
        for (const key of Object.keys(reported)) reported[key] += (summary && summary.counts && summary.counts[key]) || (key === "viewers" || key === "tilesets" ? 1 : 0);
      }
    } else {
      const jobs = views.map((view, i) => ({ id: `${i}-${view.cell}`, view, out: join(outDir, `${i}-${view.cell}.png`) }));
      const file = join(outDir, "jobs.json");
      writeFileSync(file, JSON.stringify(jobs));
      const done = await run(["--jobs", file], env);
      for (const line of done.out.trim().split(/\r?\n/)) {
        let item;
        try {
          item = JSON.parse(line);
        } catch {
          continue;
        }
        if (item.job && item.ok) images.push({ cell: item.job, ms: item.ms, out: jobs.find((j) => j.id === item.job).out });
        if (item.job && !item.ok) failures += 1;
        if (item.worker) reported = item.worker;
      }
      if (done.code !== 0) console.error(done.err.trim().split(/\r?\n/).pop());
    }
  } finally {
    await ion.close();
  }
  const seconds = (performance.now() - started) / 1000;
  const digests = {};
  for (const image of images) {
    const digest = createHash("sha256").update(readFileSync(image.out)).digest("hex").slice(0, 16);
    (digests[image.cell] = digests[image.cell] || new Set()).add(digest);
  }
  const result = {
    mode,
    images: images.length,
    failures,
    seconds: Number(seconds.toFixed(1)),
    msPerImage: images.length ? Math.round((seconds * 1000) / images.length) : null,
    ionEndpointRequests: ion.stats.endpoint,
    rootTilesetRequests: ion.stats.root,
    tileRequests: ion.stats.tiles,
    megabytes: Number((ion.stats.bytes / 1e6).toFixed(2)),
    imagesPerEndpointRequest: ion.stats.endpoint ? Number((images.length / ion.stats.endpoint).toFixed(1)) : null,
    endpointRequestsPer100Images: images.length ? Number(((100 * ion.stats.endpoint) / images.length).toFixed(1)) : null,
    renderer: reported,
    // A cell drawn twice must come out the same whichever order the cells were drawn in.
    cellsWithOneDigest: Object.values(digests).filter((set) => set.size === 1).length,
    cellsWithSeveralDigests: Object.entries(digests).filter(([, set]) => set.size > 1).map(([cell]) => cell),
    outDir,
  };
  console.log(JSON.stringify(result, null, 1));
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
