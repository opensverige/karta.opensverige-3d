import { createServer } from "node:http";
import { createRequire } from "node:module";
import { readFile, mkdir, writeFile } from "node:fs/promises";
import { existsSync, readFileSync } from "node:fs";
import { dirname, extname, join, relative, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import puppeteer from "puppeteer";
import sharp from "sharp";
import {
  DISTRICT_IDS,
  buildTileCamera,
  isDistrictId,
  type DistrictId,
  type TileCamera,
} from "./camera-config.ts";
import { ensureOsmBuildings, type OsmBuilding } from "./osm-buildings.ts";

const rendererDir = dirname(fileURLToPath(import.meta.url));
const repoRoot = dirname(rendererDir);
const require = createRequire(import.meta.url);
const cesiumBuild = join(dirname(require.resolve("cesium/package.json")), "Build", "Cesium");

const MIME: Record<string, string> = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json",
  ".wasm": "application/wasm",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".gif": "image/gif",
  ".svg": "image/svg+xml",
  ".webp": "image/webp",
  ".ktx2": "image/ktx2",
  ".xml": "application/xml",
  ".txt": "text/plain; charset=utf-8",
};

interface RenderResult {
  colorDataUrl: string;
  heightDataUrl: string;
  canvasWidth: number;
  canvasHeight: number;
  geometrySource: string;
  warning: string | null;
  headingDegrees: number;
  pitchDegrees: number;
  cameraLongitude: number;
  cameraLatitude: number;
  cameraHeight: number;
  orthographic: boolean;
  basis: { pos: number[]; right: number[]; up: number[]; dir: number[] };
}

export function loadEnvFiles() {
  for (const file of [join(repoRoot, ".env"), join(rendererDir, ".env")]) {
    if (!existsSync(file)) continue;
    for (const line of readFileSync(file, "utf8").split(/\r?\n/)) {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith("#") || !trimmed.includes("=")) continue;
      const eq = trimmed.indexOf("=");
      const key = trimmed.slice(0, eq).trim();
      let value = trimmed.slice(eq + 1).trim();
      if (
        (value.startsWith('"') && value.endsWith('"')) ||
        (value.startsWith("'") && value.endsWith("'"))
      ) {
        value = value.slice(1, -1);
      }
      if (process.env[key] === undefined) process.env[key] = value;
    }
  }
}

function argValue(flag: string) {
  const index = process.argv.indexOf(flag);
  if (index === -1 || index + 1 >= process.argv.length) return undefined;
  return process.argv[index + 1];
}

function inside(root: string, target: string) {
  const rel = relative(root, target);
  return rel !== "" && !rel.startsWith("..") && !resolve(rel).startsWith("..");
}

export function startStaticServer() {
  const pageRoot = join(rendererDir, "page");
  const server = createServer(async (request, response) => {
    try {
      const url = new URL(request.url || "/", "http://127.0.0.1");
      let file: string | null = null;
      if (url.pathname === "/" || url.pathname === "/index.html") {
        file = join(pageRoot, "index.html");
      } else if (url.pathname.startsWith("/page/")) {
        file = resolve(pageRoot, url.pathname.slice("/page/".length));
        if (!inside(pageRoot, file)) file = null;
      } else if (url.pathname.startsWith("/cesium/")) {
        file = resolve(cesiumBuild, url.pathname.slice("/cesium/".length));
        if (!inside(cesiumBuild, file)) file = null;
      }
      if (!file || !existsSync(file)) {
        response.writeHead(404);
        response.end("saknas");
        return;
      }
      const body = await readFile(file);
      response.writeHead(200, {
        "Content-Type": MIME[extname(file).toLowerCase()] || "application/octet-stream",
        "Cache-Control": "no-store",
      });
      response.end(body);
    } catch {
      response.writeHead(500);
      response.end("fel");
    }
  });
  return new Promise<{ server: typeof server; port: number }>((listenResolve, listenReject) => {
    server.once("error", listenReject);
    server.listen(0, "127.0.0.1", () => {
      const address = server.address();
      if (!address || typeof address === "string") {
        listenReject(new Error("Servern fick ingen port"));
        return;
      }
      listenResolve({ server, port: address.port });
    });
  });
}

export function browserArgs(mode: "gpu" | "swiftshader") {
  const shared = ["--disable-dev-shm-usage", "--mute-audio", "--hide-scrollbars", "--enable-webgl", "--ignore-gpu-blocklist"];
  if (mode === "gpu" && process.platform === "linux") {
    return [
      ...shared,
      "--no-sandbox",
      "--use-gl=angle",
      "--use-angle=gl-egl",
      "--disable-software-rasterizer",
      "--disable-gpu-sandbox",
      "--use-cmd-decoder=passthrough",
      "--enable-gpu",
    ];
  }
  if (mode === "gpu") {
    return [...shared, "--use-gl=angle", "--use-angle=d3d11", "--enable-gpu"];
  }
  return [...shared, "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"];
}

export async function readGlRenderer(page: import("puppeteer").Page) {
  return page.evaluate(() => {
    const canvas = document.createElement("canvas");
    const gl = canvas.getContext("webgl2") || canvas.getContext("webgl");
    if (!gl) return "no-webgl";
    const ext = gl.getExtension("WEBGL_debug_renderer_info");
    if (!ext) return `no-debug-info ${gl.getParameter(gl.RENDERER)}`;
    return String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL));
  });
}

async function renderInBrowser(
  camera: TileCamera,
  port: number,
  mode: "gpu" | "swiftshader",
  ionToken: string | null,
  buildings: OsmBuilding[] | null,
) {
  const executablePath = process.env.PUPPETEER_EXECUTABLE_PATH || process.env.CHROME_PATH;
  const browser = await puppeteer.launch({
    headless: true,
    protocolTimeout: 600000,
    args: browserArgs(mode),
    ...(executablePath ? { executablePath } : {}),
  });
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(600000);
    const glRenderer = await readGlRenderer(page);
    console.log(`GL renderer: ${glRenderer}`);
    if (/swiftshader|llvmpipe/i.test(glRenderer) || !/nvidia/i.test(glRenderer)) {
      throw new Error(`GL-renderaren är inte NVIDIA: ${glRenderer}`);
    }
    const logs: string[] = [];
    page.on("console", (message) => logs.push(`${message.type()}: ${message.text()}`));
    page.on("pageerror", (error) => logs.push(`pageerror: ${error.message}`));
    page.on("response", (response) => {
      if (response.status() < 400) return;
      const url = response.url().split("?")[0];
      logs.push(`${response.status()} ${url}`);
    });
    await page.setViewport({ width: camera.width, height: camera.height, deviceScaleFactor: 1 });
    await page.goto(`http://127.0.0.1:${port}/`, { waitUntil: "domcontentloaded" });
    await page.waitForFunction("window.Cesium && window.renderPasses", { timeout: 30000 });
    const result = (await page.evaluate(
      async (payload) => {
        const renderPasses = (window as unknown as { renderPasses: (value: unknown) => Promise<RenderResult> }).renderPasses;
        return renderPasses(payload);
      },
      {
        camera,
        forceOffline: false,
        ionToken,
        buildings,
        googleKey: process.env.GOOGLE_MAPS_API_KEY || process.env.GOOGLE_API_KEY || null,
      },
    )) as RenderResult;
    await page.screenshot({ path: join(rendererDir, "output", "tiles-screen.png"), type: "png" });
    return { result, logs };
  } finally {
    await browser.close();
  }
}

export function dataUrlBuffer(dataUrl: string) {
  const comma = dataUrl.indexOf(",");
  if (comma === -1) throw new Error("Bilden saknar data-URL");
  return Buffer.from(dataUrl.slice(comma + 1), "base64");
}

async function sampleChannel(buffer: Buffer, x: number, y: number, radius: number) {
  const { data, info } = await sharp(buffer).raw().toBuffer({ resolveWithObject: true });
  const cx = Math.min(info.width - 1, Math.max(0, Math.round(x)));
  const cy = Math.min(info.height - 1, Math.max(0, Math.round(y)));
  const values: number[] = [];
  for (let dy = -radius; dy <= radius; dy += 1) {
    for (let dx = -radius; dx <= radius; dx += 1) {
      const px = Math.min(info.width - 1, Math.max(0, cx + dx));
      const py = Math.min(info.height - 1, Math.max(0, cy + dy));
      values.push(data[(py * info.width + px) * info.channels]);
    }
  }
  values.sort((a, b) => a - b);
  return { min: values[0], max: values[values.length - 1], mid: values[Math.floor(values.length / 2)] };
}

function metersFromGray(gray: number, camera: TileCamera) {
  const { minMeters, maxMeters } = camera.heightEncoding;
  return minMeters + (gray / 255) * (maxMeters - minMeters);
}

function ellipsoidHeight(x: number, y: number, z: number) {
  const a = 6378137;
  const e2 = 6.69437999014e-3;
  const p = Math.hypot(x, y);
  let lat = Math.atan2(z, p * (1 - e2));
  for (let i = 0; i < 6; i += 1) {
    const sinLat = Math.sin(lat);
    const n = a / Math.sqrt(1 - e2 * sinLat * sinLat);
    lat = Math.atan2(z + e2 * n * sinLat, p);
  }
  const sinLat = Math.sin(lat);
  const n = a / Math.sqrt(1 - e2 * sinLat * sinLat);
  return p / Math.cos(lat) - n;
}

export async function heightFromDepth(
  depthPng: Buffer,
  camera: TileCamera,
  basis: RenderResult["basis"],
) {
  const { data, info } = await sharp(depthPng).raw().toBuffer({ resolveWithObject: true });
  const width = info.width ?? 0;
  const height = info.height ?? 0;
  const channels = info.channels;
  const { left, right, top, bottom, near, far } = camera.frustum;
  const a = 2 / (right - left);
  const b = 2 / (top - bottom);
  const c = -2 / (far - near);
  const tx = -(right + left) / (right - left);
  const ty = -(top + bottom) / (top - bottom);
  const tz = -(far + near) / (far - near);
  const span = camera.heightEncoding.maxMeters - camera.heightEncoding.minMeters;
  const out = Buffer.alloc(width * height);
  const [px, py, pz] = basis.pos;
  const [rx, ry, rz] = basis.right;
  const [ux, uy, uz] = basis.up;
  const [dx, dy, dz] = basis.dir;
  for (let y = 0; y < height; y += 1) {
    const eyeY = (((height - 1 - y) / height) * 2 - 1 - ty) / b;
    for (let x = 0; x < width; x += 1) {
      const windowZ = data[(y * width + x) * channels] / 255;
      if (windowZ >= 0.999) continue;
      const eyeX = ((x / width) * 2 - 1 - tx) / a;
      const eyeZ = (windowZ * 2 - 1 - tz) / c;
      const ahead = -eyeZ;
      const meters = ellipsoidHeight(
        px + rx * eyeX + ux * eyeY + dx * ahead,
        py + ry * eyeX + uy * eyeY + dy * ahead,
        pz + rz * eyeX + uz * eyeY + dz * ahead,
      );
      const normalized = (meters - camera.heightEncoding.minMeters) / span;
      out[y * width + x] = normalized <= 0 ? 0 : normalized >= 1 ? 255 : Math.round(normalized * 255);
    }
  }
  return sharp(out, { raw: { width, height, channels: 1 } }).png({ compressionLevel: 9 }).toBuffer();
}

async function assertPasses(color: Buffer, height: Buffer, camera: TileCamera, source: string) {
  const colorMeta = await sharp(color).metadata();
  const heightMeta = await sharp(height).metadata();
  if (colorMeta.width !== camera.width || colorMeta.height !== camera.height) {
    throw new Error(`Färgpasset är ${colorMeta.width}×${colorMeta.height}, väntade ${camera.width}×${camera.height}`);
  }
  if (heightMeta.width !== camera.width || heightMeta.height !== camera.height) {
    throw new Error(`Höjdpasset är ${heightMeta.width}×${heightMeta.height}, väntade ${camera.width}×${camera.height}`);
  }
  const colorStats = await sharp(color).stats();
  const heightStats = await sharp(height).stats();
  const colorSpread = Math.max(...colorStats.channels.map((channel) => channel.stdev));
  const heightRange = heightStats.channels[0].max - heightStats.channels[0].min;
  if (colorSpread < 2) throw new Error("Färgpasset är nästan tomt");
  if (heightRange < 8) throw new Error("Höjdpasset saknar höjdskillnad");
  if (source === "osm-buildings") {
    const { data, info } = await sharp(height).raw().toBuffer({ resolveWithObject: true });
    const span = camera.heightEncoding.maxMeters - camera.heightEncoding.minMeters;
    const threshold = Math.round(((8 - camera.heightEncoding.minMeters) / span) * 255);
    let raised = 0;
    for (let i = 0; i < data.length; i += info.channels) {
      if (data[i] >= threshold) raised += 1;
    }
    const pixels = (info.width ?? 1) * (info.height ?? 1);
    const raisedFraction = raised / pixels;
    if (raised < 20000 || raisedFraction < 0.02) {
      throw new Error(`För få upphöjda byggnadspixlar (${raised}, ${(raisedFraction * 100).toFixed(1)} %)`) ;
    }
    return { colorSpread, heightRange, raisedPixels: raised, raisedFraction, probes: null };
  }
  if (source !== "offline-stand-in") return { colorSpread, heightRange, probes: null };

  const probes = [];
  for (const probe of camera.standIn.probes) {
    const radius = probe.name === "roof" ? 2 : 1;
    const sample = await sampleChannel(height, probe.pixel.x, probe.pixel.y, radius);
    const gray = sample.mid;
    const meters = metersFromGray(gray, camera);
    probes.push({ ...probe, gray, meters, min: sample.min, max: sample.max });
    if (Math.abs(meters - probe.expectedMeters) > 12) {
      throw new Error(
        `${probe.name}-proben blev ${meters.toFixed(1)} m (mitt ${sample.mid}, min ${sample.min}, max ${sample.max}), väntade ${probe.expectedMeters} m (pixel ${probe.pixel.x.toFixed(0)},${probe.pixel.y.toFixed(0)})`,
      );
    }
  }
  const ground = probes.find((probe) => probe.name === "ground");
  const roof = probes.find((probe) => probe.name === "roof");
  if (!ground || !roof || roof.meters < ground.meters + 25) {
    throw new Error("Taket ligger inte tydligt över marken i höjdpasset");
  }
  return { colorSpread, heightRange, probes };
}

function assertSharedCameras() {
  const built = DISTRICT_IDS.map((id) => buildTileCamera(id, { maxEdge: 256 }));
  for (const camera of built) {
    if (camera.cameraId !== "stockholm-iso-45" || camera.headingDegrees !== 45 || camera.pitchDegrees !== -45) {
      throw new Error(`${camera.label} använder inte den delade 45°-kameran`);
    }
    if (camera.projection !== "orthographic") throw new Error(`${camera.label} är inte ortografisk`);
  }
  return built;
}

async function main() {
  loadEnvFiles();
  const ionToken = process.env.CESIUM_ION_TOKEN || null;
  if (!ionToken) {
    console.log("CESIUM_ION_TOKEN saknas. Renderar extruderade OSM-byggnader i stället. Ingen token hittas på.");
  }
  require.resolve("cesium/package.json");
  require.resolve("three");
  require.resolve("puppeteer");
  require.resolve("sharp");
  if (!existsSync(join(cesiumBuild, "Cesium.js"))) {
    throw new Error(`Hittar inte Cesium.js i ${cesiumBuild}`);
  }

  const hooks = assertSharedCameras();
  const districtArg = argValue("--district") ?? "gamla-stan";
  if (!isDistrictId(districtArg)) {
    throw new Error(`Okänd stadsdel ${districtArg}. Välj ${DISTRICT_IDS.join(", ")}`);
  }
  const districtId: DistrictId = districtArg;
  const maxEdgeArg = argValue("--max-edge");
  const maxEdge = maxEdgeArg ? Number(maxEdgeArg) : undefined;
  const metersPerPixel = argValue("--meters-per-pixel") ? Number(argValue("--meters-per-pixel")) : undefined;
  const camera = buildTileCamera(districtId, { maxEdge, metersPerPixel });
  const outDir = resolve(argValue("--out") ?? join(rendererDir, "output"));
  await mkdir(outDir, { recursive: true });

  console.log(
    `${camera.label}: ${camera.width}×${camera.height}, ${camera.screenMetersPerPixel.x.toFixed(3)} m/px, ortografisk ${camera.headingDegrees}°/${camera.pitchDegrees}°`,
  );
  for (const hook of hooks) {
    if (hook.districtId !== districtId) {
      console.log(`Krok: ${hook.label} delar kamera ${hook.cameraId}`);
    }
  }
  if (process.argv.includes("--camera-only")) return;

  const buildings = ionToken ? null : await ensureOsmBuildings(camera.bbox, districtId);
  if (buildings) {
    const tops = buildings.map((building) => building.height);
    const aboveDefault = buildings.filter((building) => building.height !== 12).length;
    console.log(
      `OSM-byggnader: ${buildings.length}, höjd ${Math.min(...tops).toFixed(0)}–${Math.max(...tops).toFixed(0)} m, ${aboveDefault} med höjd eller våningsantal`,
    );
  }

  const { server, port } = await startStaticServer();
  try {
    let rendered: { result: RenderResult; logs: string[] };
    try {
      rendered = await renderInBrowser(camera, port, "gpu", ionToken, buildings);
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      if (process.platform === "linux" || message.includes("GL-renderaren är inte NVIDIA")) {
        throw error instanceof Error ? error : new Error(message);
      }
      console.log(`GPU-försöket startade inte (${message}). Försöker SwiftShader.`);
      rendered = await renderInBrowser(camera, port, "swiftshader", ionToken, buildings);
    }
    const { result, logs } = rendered;
    console.log(`geometry ${result.geometrySource}`);
    console.log(`warning ${result.warning ?? ""}`);
    if (logs.length) console.log(logs.slice(-40).join("\n"));
    if (result.canvasWidth !== camera.width || result.canvasHeight !== camera.height) {
      throw new Error(`Canvas är ${result.canvasWidth}×${result.canvasHeight}`);
    }
    if (!result.orthographic) {
      console.log("frustum perspective");
    }
    const color = dataUrlBuffer(result.colorDataUrl);
    const depth = dataUrlBuffer(result.heightDataUrl);
    const height = await heightFromDepth(depth, camera, result.basis);
    const colorPath = join(outDir, `${districtId}-color.png`);
    const heightPath = join(outDir, `${districtId}-height.png`);
    const metaPath = join(outDir, `${districtId}.json`);
    await sharp(color).png({ compressionLevel: 9 }).toFile(colorPath);
    await sharp(height).png({ compressionLevel: 9 }).toFile(heightPath);
    const checks = await assertPasses(color, height, camera, result.geometrySource);
    const metadata = {
      districtId,
      label: camera.label,
      geometrySource: result.geometrySource,
      warning: result.warning,
      cameraId: camera.cameraId,
      headingDegrees: camera.headingDegrees,
      pitchDegrees: camera.pitchDegrees,
      rollDegrees: camera.rollDegrees,
      projection: camera.projection,
      measuredHeadingDegrees: result.headingDegrees,
      measuredPitchDegrees: result.pitchDegrees,
      bbox: camera.bbox,
      groundSizeMeters: camera.groundSizeMeters,
      width: camera.width,
      height: camera.height,
      screenMetersPerPixel: camera.screenMetersPerPixel,
      heightEncoding: camera.heightEncoding,
      lookAt: camera.lookAt,
      files: { color: colorPath, height: heightPath },
      checks,
    };
    await writeFile(metaPath, `${JSON.stringify(metadata, null, 2)}\n`, "utf8");
    console.log(`Källa: ${result.geometrySource}`);
    if (result.warning) console.log(`Varning: ${result.warning}`);
    console.log(`Färgpass: ${colorPath}`);
    console.log(`Höjdpass: ${heightPath}`);
  } finally {
    await new Promise<void>((closeResolve, closeReject) => {
      server.close((error) => (error ? closeReject(error) : closeResolve()));
    });
  }
}

const isDirectRun = process.argv[1] && fileURLToPath(import.meta.url).toLowerCase() === resolve(process.argv[1]).toLowerCase();
if (isDirectRun) {
  main().catch((error: unknown) => {
    console.error(error instanceof Error ? error.message : error);
    process.exitCode = 1;
  });
}
