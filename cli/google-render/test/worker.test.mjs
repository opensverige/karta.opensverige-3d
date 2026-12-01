// The persistent worker in render.mjs, against the fake ion in fake-ion.mjs. Spends no quota.
// Needs npm ci (Chrome and Cesium) and a machine that can start headless Chrome.
//
//   npm test        (in cli/google-render)

import { test } from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { startFakeIon } from "./fake-ion.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const renderer = join(here, "..", "render.mjs");
const cameras = JSON.parse(readFileSync(join(here, "cameras.json"), "utf8"));
const TIMEOUT = 600000;

function render(ion, args, extraEnv = {}) {
  return new Promise((done) => {
    const env = { ...process.env, CESIUM_ION_TOKEN: "fake.token.for-tests", PIXELBYGGET_ION_SERVER: ion.url, ...extraEnv };
    const child = spawn(process.execPath, [renderer, ...args], { env, stdio: ["ignore", "pipe", "pipe"] });
    let out = "";
    let err = "";
    child.stdout.on("data", (chunk) => (out += chunk));
    child.stderr.on("data", (chunk) => (err += chunk));
    child.on("close", (code) => {
      const lines = out
        .trim()
        .split(/\r?\n/)
        .filter(Boolean)
        .map((line) => {
          try {
            return JSON.parse(line);
          } catch {
            return null;
          }
        })
        .filter(Boolean);
      done({ code, lines, err, worker: (lines.find((line) => line.worker) || {}).worker, jobs: lines.filter((line) => line.job) });
    });
  });
}

function jobsFile(views, extra = () => ({})) {
  const dir = mkdtempSync(join(tmpdir(), "rutor-worker-"));
  const jobs = views.map((view, i) => ({ id: `j${i}`, view, out: join(dir, `j${i}.png`), ...extra(i) }));
  const file = join(dir, "jobs.json");
  writeFileSync(file, JSON.stringify(jobs));
  return { dir, file, jobs };
}

const digest = (path) => createHash("sha256").update(readFileSync(path)).digest("hex");

async function withIon(body, options) {
  const ion = await startFakeIon(options);
  try {
    await body(ion);
  } finally {
    await ion.close();
  }
}

test("many cells, one browser, one Viewer, one metered request", { timeout: TIMEOUT }, async () => {
  await withIon(async (ion) => {
    const views = [...cameras.nearby, ...cameras.dispersed, ...cameras.nearby];
    const { file, jobs } = jobsFile(views);
    const run = await render(ion, ["--jobs", file]);
    assert.equal(run.code, 0, run.err);
    assert.equal(run.jobs.filter((job) => job.ok).length, views.length);
    assert.equal(ion.stats.endpoint, 1);
    assert.equal(run.worker.endpoint, 1);
    assert.equal(run.worker.browsers, 1);
    assert.equal(run.worker.viewers, 1);
    assert.equal(run.worker.tilesets, 1);
    assert.equal(run.worker.deduplicated, cameras.nearby.length);
    // A cell asked for twice is the same picture both times.
    for (let i = 0; i < cameras.nearby.length; i += 1) {
      assert.equal(digest(jobs[i].out), digest(jobs[i + cameras.nearby.length + cameras.dispersed.length].out));
    }
  });
});

test("a cell drawn after others is the same as a cell drawn alone", { timeout: TIMEOUT }, async () => {
  await withIon(async (ion) => {
    const target = cameras.nearby[3];
    const alone = jobsFile([target]);
    const after = jobsFile([...cameras.dispersed, target]);
    assert.equal((await render(ion, ["--jobs", alone.file])).code, 0);
    assert.equal((await render(ion, ["--jobs", after.file])).code, 0);
    assert.equal(digest(alone.jobs[0].out), digest(after.jobs.at(-1).out));
  });
});

test("one cell through --camera says what it did on its last line", { timeout: TIMEOUT }, async () => {
  await withIon(async (ion) => {
    const dir = mkdtempSync(join(tmpdir(), "rutor-worker-"));
    writeFileSync(join(dir, "c.json"), JSON.stringify(cameras.same[0]));
    const run = await render(ion, ["--camera", join(dir, "c.json"), "--out", join(dir, "c.png")]);
    assert.equal(run.code, 0, run.err);
    const summary = run.lines.at(-1);
    assert.equal(summary.cesium, "1.147.0");
    assert.equal(summary.heights.length, 24 * 24);
    assert.equal(summary.counts.endpoint, 1);
    assert.match(summary.request, /^[0-9a-f]{24}$/);
  });
});

test("an old session is renewed, once per session", { timeout: TIMEOUT }, async () => {
  await withIon(async (ion) => {
    const { file } = jobsFile(cameras.nearby);
    // 0.0001 minutes: every job finds its session too old and loads the tileset again.
    const run = await render(ion, ["--jobs", file, "--session-minutes", "0.0001"]);
    assert.equal(run.code, 0, run.err);
    assert.equal(ion.stats.endpoint, cameras.nearby.length);
    assert.equal(run.worker.renewals, cameras.nearby.length - 1);
    assert.equal(run.worker.browsers, 1);
  });
});

test("refused tiles load the tileset again and draw the job once more", { timeout: TIMEOUT }, async () => {
  await withIon(async (ion) => {
    const { file } = jobsFile([cameras.nearby[0], cameras.nearby[1]]);
    ion.failTiles(3);
    const run = await render(ion, ["--jobs", file]);
    assert.equal(run.code, 0, run.err);
    assert.equal(run.jobs.filter((job) => job.ok).length, 2);
    assert.equal(ion.stats.endpoint, 2);
    assert.equal(run.worker.browsers, 1);
  });
});

test("a used-up quota stops every job after one refused request", { timeout: TIMEOUT }, async () => {
  await withIon(
    async (ion) => {
      const { file } = jobsFile(cameras.dispersed);
      const run = await render(ion, ["--jobs", file]);
      assert.equal(run.code, 4);
      assert.equal(ion.stats.endpoint, 0);
      assert.equal(ion.stats.endpointRefused, 1);
      assert.equal(run.jobs.filter((job) => job.ok).length, 0);
      assert.match(run.jobs[0].error, /quota is used up/);
      assert.match(run.jobs.at(-1).error, /^not drawn: /);
    },
    { status: 429 },
  );
});

test("a refused token is exit 3 and asked once", { timeout: TIMEOUT }, async () => {
  await withIon(
    async (ion) => {
      const { file } = jobsFile(cameras.nearby);
      const run = await render(ion, ["--jobs", file]);
      assert.equal(run.code, 3);
      assert.equal(ion.stats.endpointRefused, 1);
      assert.match(run.jobs[0].error, /refused the token/);
    },
    { status: 401 },
  );
});

test("no budget left: nothing is asked and the exit is 6", { timeout: TIMEOUT }, async () => {
  await withIon(async (ion) => {
    const { file } = jobsFile(cameras.nearby);
    const run = await render(ion, ["--jobs", file, "--max-sessions", "0"]);
    assert.equal(run.code, 6);
    assert.equal(ion.stats.endpoint + ion.stats.endpointRefused, 0);
    assert.equal(run.jobs.filter((job) => job.ok).length, 0);
  });
});

test("a budget of one session is enough for every job of a run", { timeout: TIMEOUT }, async () => {
  await withIon(async (ion) => {
    const { file } = jobsFile(cameras.dispersed);
    const run = await render(ion, ["--jobs", file, "--max-sessions", "1"]);
    assert.equal(run.code, 0, run.err);
    assert.equal(ion.stats.endpoint, 1);
  });
});

test("a crashed page is started again and the job still drawn", { timeout: TIMEOUT }, async () => {
  await withIon(async (ion) => {
    const { file, jobs } = jobsFile([cameras.nearby[0], cameras.nearby[1], cameras.nearby[2]], (i) => (i === 1 ? { crash: true } : {}));
    const fresh = jobsFile([cameras.nearby[1]]);
    const run = await render(ion, ["--jobs", file], { PIXELBYGGET_RENDER_TEST_HOOKS: "1" });
    assert.equal(run.code, 0, run.err);
    assert.equal(run.jobs.filter((job) => job.ok).length, 3);
    assert.equal(run.worker.restarts, 1);
    assert.equal(run.worker.browsers, 2);
    assert.equal(ion.stats.endpoint, 2);
    assert.equal((await render(ion, ["--jobs", fresh.file])).code, 0);
    assert.equal(digest(jobs[1].out), digest(fresh.jobs[0].out));
  });
});

test("two workers: one session each, the same pictures", { timeout: TIMEOUT }, async () => {
  await withIon(async (ion) => {
    const one = jobsFile(cameras.dispersed);
    const two = jobsFile(cameras.dispersed);
    assert.equal((await render(ion, ["--jobs", one.file])).code, 0);
    const before = ion.stats.endpoint;
    const run = await render(ion, ["--jobs", two.file, "--workers", "2"]);
    assert.equal(run.code, 0, run.err);
    assert.equal(ion.stats.endpoint - before, 2);
    for (let i = 0; i < one.jobs.length; i += 1) assert.equal(digest(one.jobs[i].out), digest(two.jobs[i].out));
  });
});

test("a job of another size resizes the same Viewer", { timeout: TIMEOUT }, async () => {
  await withIon(async (ion) => {
    const small = { ...cameras.nearby[0], width: 768, height: 768 };
    const mixed = jobsFile([cameras.nearby[1], small]);
    const alone = jobsFile([small]);
    const run = await render(ion, ["--jobs", mixed.file]);
    assert.equal(run.code, 0, run.err);
    assert.equal(run.worker.browsers, 1);
    assert.equal(ion.stats.endpoint, 1);
    assert.equal((await render(ion, ["--jobs", alone.file])).code, 0);
    assert.equal(digest(mixed.jobs[1].out), digest(alone.jobs[0].out));
  });
});
