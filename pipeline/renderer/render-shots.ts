/**
 * Render colour and height shots on the fixed map grid (see grid-config.ts).
 *
 *   node --experimental-strip-types --experimental-detect-module renderer/render-shots.ts --block 0,-2,4,3
 *   node ... renderer/render-shots.ts --shots "-3,1 -2.5,1"
 *
 * --block col,row,cols,rows   every shot in that rectangle of the grid
 * --shots "c,r c,r"           single shots; fractions are allowed for alignment tests
 * --out <dir>                 default renderer/output/grid
 * --force                     render again even if the files exist
 *
 * Each shot writes shot_<col>_<row>-color.png, -height.png and .json. A shot whose tiles did not
 * finish loading is still written, marked "loaded": false in its json, and listed at the end.
 */
import { mkdir, writeFile } from "node:fs/promises";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import puppeteer from "puppeteer";
import sharp from "sharp";
import { GRID, buildShotCamera } from "./grid-config.ts";
import {
  browserArgs,
  dataUrlBuffer,
  heightFromDepth,
  loadEnvFiles,
  readGlRenderer,
  startStaticServer,
} from "./render-tile.ts";

const rendererDir = dirname(fileURLToPath(import.meta.url));

function argValue(flag: string) {
  const index = process.argv.indexOf(flag);
  if (index === -1 || index + 1 >= process.argv.length) return undefined;
  return process.argv[index + 1];
}

function shotName(col: number, row: number) {
  return `shot_${col}_${row}`;
}

function shotList() {
  const shots: Array<[number, number]> = [];
  const block = argValue("--block");
  if (block) {
    const [col, row, cols, rows] = block.split(",").map(Number);
    if (![col, row, cols, rows].every(Number.isFinite)) throw new Error("--block col,row,cols,rows");
    for (let r = row + rows - 1; r >= row; r -= 1) {
      for (let c = col; c < col + cols; c += 1) shots.push([c, r]);
    }
  }
  const single = argValue("--shots");
  if (single) {
    for (const part of single.trim().split(/\s+/)) {
      const [c, r] = part.split(",").map(Number);
      if (!Number.isFinite(c) || !Number.isFinite(r)) throw new Error(`Ogiltig ruta ${part}`);
      shots.push([c, r]);
    }
  }
  // --list <json> takes the "new" array of a shot list file (see renderer/boundary/), top rows first.
  // --part k/n lets several processes share one list: process k takes every n-th shot.
  const listFile = argValue("--list");
  if (listFile) {
    const listed = JSON.parse(readFileSync(resolve(listFile), "utf8")) as { new?: number[][]; shots?: number[][] };
    const wanted = (listed.new ?? listed.shots ?? []).map((pair) => [pair[0], pair[1]] as [number, number]);
    wanted.sort((a, b) => b[1] - a[1] || a[0] - b[0]);
    shots.push(...wanted);
  }
  const part = argValue("--part");
  if (part) {
    const [k, n] = part.split("/").map(Number);
    if (!Number.isInteger(k) || !Number.isInteger(n) || n < 1 || k < 0 || k >= n) throw new Error("--part k/n");
    return shots.filter((_, index) => index % n === k);
  }
  if (!shots.length) throw new Error("Ange --block col,row,cols,rows, --shots \"c,r c,r\" eller --list fil.json");
  return shots;
}

/** Share of 64 px cells with almost no fine detail: unloaded tiles look like this, and so does open water. */
async function flatShare(color: Buffer) {
  const { data, info } = await sharp(color).greyscale().raw().toBuffer({ resolveWithObject: true });
  const cell = 64;
  const cols = Math.floor((info.width - 1) / cell);
  const rows = Math.floor(info.height / cell);
  let flat = 0;
  for (let cy = 0; cy < rows; cy += 1) {
    for (let cx = 0; cx < cols; cx += 1) {
      let sum = 0;
      for (let y = cy * cell; y < (cy + 1) * cell; y += 1) {
        const line = y * info.width;
        for (let x = cx * cell; x < (cx + 1) * cell; x += 1) {
          sum += Math.abs(data[line + x + 1] - data[line + x]);
        }
      }
      if (sum / (cell * cell) < 1.6) flat += 1;
    }
  }
  return flat / Math.max(1, cols * rows);
}

async function main() {
  loadEnvFiles();
  const ionToken = process.env.CESIUM_ION_TOKEN || null;
  const googleKey = process.env.GOOGLE_MAPS_API_KEY || process.env.GOOGLE_API_KEY || null;
  if (!ionToken && !googleKey) throw new Error("CESIUM_ION_TOKEN saknas. Rutnätet renderas bara från Google 3D Tiles.");
  const outDir = resolve(argValue("--out") ?? join(rendererDir, "output", "grid"));
  await mkdir(outDir, { recursive: true });
  const force = process.argv.includes("--force");
  const shots = shotList();
  console.log(`grid ${GRID.id}: ${shots.length} rutor à ${GRID.shotPixels} px, ${GRID.metersPerPixel} m/px -> ${outDir}`);

  const { server, port } = await startStaticServer();
  const executablePath = process.env.PUPPETEER_EXECUTABLE_PATH || process.env.CHROME_PATH;
  const browser = await puppeteer.launch({
    headless: true,
    protocolTimeout: 600000,
    args: browserArgs("gpu"),
    ...(executablePath ? { executablePath } : {}),
  });
  const notLoaded: string[] = [];
  try {
    let checked = false;
    for (const [col, row] of shots) {
      const name = shotName(col, row);
      const colorPath = join(outDir, `${name}-color.png`);
      const heightPath = join(outDir, `${name}-height.png`);
      const metaPath = join(outDir, `${name}.json`);
      if (!force && existsSync(colorPath) && existsSync(heightPath) && existsSync(metaPath)) {
        console.log(`${name} finns redan`);
        continue;
      }
      const camera = buildShotCamera(col, row);
      const started = Date.now();
      const page = await browser.newPage();
      try {
        page.setDefaultTimeout(600000);
        if (!checked) {
          const glRenderer = await readGlRenderer(page);
          console.log(`GL renderer: ${glRenderer}`);
          if (/swiftshader|llvmpipe/i.test(glRenderer) || !/nvidia/i.test(glRenderer)) {
            throw new Error(`GL-renderaren är inte NVIDIA: ${glRenderer}`);
          }
          checked = true;
        }
        const logs: string[] = [];
        page.on("console", (message) => logs.push(`${message.type()}: ${message.text()}`));
        page.on("pageerror", (error) => logs.push(`pageerror: ${error.message}`));
        await page.setViewport({ width: camera.width, height: camera.height, deviceScaleFactor: 1 });
        await page.goto(`http://127.0.0.1:${port}/`, { waitUntil: "domcontentloaded" });
        await page.waitForFunction("window.Cesium && window.renderPasses", { timeout: 30000 });
        const result = (await page.evaluate(
          async (payload) => {
            const renderPasses = (window as unknown as { renderPasses: (value: unknown) => Promise<unknown> }).renderPasses;
            return renderPasses(payload);
          },
          { camera, forceOffline: false, ionToken, buildings: null, googleKey },
        )) as {
          colorDataUrl: string;
          heightDataUrl: string;
          canvasWidth: number;
          canvasHeight: number;
          geometrySource: string;
          warning: string | null;
          settle: { ready: number; loaded: boolean; seconds: number } | null;
          orthographic: boolean;
          basis: { pos: number[]; right: number[]; up: number[]; dir: number[] };
        };
        if (result.geometrySource !== "google-photorealistic-3d-tiles") {
          throw new Error(`${name}: ${result.geometrySource} ${result.warning ?? ""}`);
        }
        if (result.canvasWidth !== camera.width || result.canvasHeight !== camera.height || !result.orthographic) {
          throw new Error(`${name}: canvas ${result.canvasWidth}×${result.canvasHeight}, ortografisk ${result.orthographic}`);
        }
        const color = dataUrlBuffer(result.colorDataUrl);
        const height = await heightFromDepth(dataUrlBuffer(result.heightDataUrl), camera, result.basis);
        await sharp(color).png({ compressionLevel: 9 }).toFile(colorPath);
        await sharp(height).png({ compressionLevel: 9 }).toFile(heightPath);
        const flat = await flatShare(color);
        const loaded = result.settle ? result.settle.loaded : false;
        if (!loaded) notLoaded.push(name);
        const metadata = {
          grid: GRID.id,
          col,
          row,
          imagePlaneMeters: camera.grid,
          origin: GRID.origin,
          metersPerPixel: GRID.metersPerPixel,
          width: camera.width,
          height: camera.height,
          heightEncoding: camera.heightEncoding,
          bbox: camera.bbox,
          loaded,
          tilesReady: result.settle ? result.settle.ready : null,
          loadSeconds: result.settle ? result.settle.seconds : null,
          flatShare: Number(flat.toFixed(4)),
          files: { color: colorPath, height: heightPath },
        };
        await writeFile(metaPath, `${JSON.stringify(metadata, null, 2)}\n`, "utf8");
        const seconds = ((Date.now() - started) / 1000).toFixed(0);
        console.log(
          `${name} loaded=${loaded} tiles=${metadata.tilesReady} flat=${(flat * 100).toFixed(0)}% ${seconds}s` +
            (logs.some((line) => line.startsWith("pageerror")) ? ` ${logs.filter((line) => line.startsWith("pageerror")).join(" | ")}` : ""),
        );
      } finally {
        await page.close();
      }
    }
  } finally {
    await browser.close();
    await new Promise<void>((closeResolve) => server.close(() => closeResolve()));
  }
  if (notLoaded.length) {
    console.log(`INTE FÄRDIGLADDADE: ${notLoaded.join(" ")}`);
    process.exitCode = 3;
  } else {
    console.log("alla rutor färdigladdade");
  }
}

main().catch((error: unknown) => {
  console.error(error instanceof Error ? error.message : error);
  process.exitCode = 1;
});
