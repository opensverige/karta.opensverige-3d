import { readFile, writeFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import type { LonLatBox } from "./camera-config.ts";

export interface OsmBuilding {
  id: number;
  base: number;
  height: number;
  color: string;
  outer: Array<[number, number]>;
  holes: Array<Array<[number, number]>>;
}

interface OsmGeometryPoint {
  lon: number;
  lat: number;
}

interface OsmElement {
  type: string;
  id: number;
  tags?: Record<string, string>;
  geometry?: OsmGeometryPoint[];
  members?: Array<{ type: string; ref: number; role?: string; geometry?: OsmGeometryPoint[] }>;
}

const rendererDir = dirname(fileURLToPath(import.meta.url));
const endpoints = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"];
const palette = [
  "#efe1c6",
  "#c4a574",
  "#d7c09a",
  "#a3533a",
  "#8d3b32",
  "#b85a42",
  "#f4efe4",
  "#9c6b4a",
  "#e7c8a0",
  "#6e3b32",
  "#f7f1e4",
  "#c9845a",
];

function clamp(value: number, min: number, max: number) {
  return Math.min(max, Math.max(min, value));
}

function firstNumber(value: unknown) {
  if (typeof value !== "string" && typeof value !== "number") return null;
  const match = String(value).replace(",", ".").match(/-?\d+(?:\.\d+)?/);
  if (!match) return null;
  const number = Number(match[0]);
  return Number.isFinite(number) ? number : null;
}

function buildingSize(tags: Record<string, string> | undefined) {
  const record = tags ?? {};
  const explicit = firstNumber(record.height);
  const minHeight = firstNumber(record.min_height);
  const minLevel = firstNumber(record["building:min_level"]);
  const base = minHeight != null && minHeight > 0 ? minHeight : minLevel != null && minLevel > 0 ? minLevel * 3 : 0;
  let top: number;
  if (explicit != null && explicit > 0) {
    top = explicit;
  } else {
    const levels = firstNumber(record["building:levels"]);
    top = levels != null && levels > 0 ? levels * 3 : 12;
  }
  top = clamp(top, 3, 90);
  return { base: clamp(base, 0, top - 1), height: top };
}

function cleanRing(points: OsmGeometryPoint[] | undefined) {
  if (!points) return null;
  const ring: Array<[number, number]> = [];
  for (const point of points) {
    if (!Number.isFinite(point.lon) || !Number.isFinite(point.lat)) continue;
    const last = ring[ring.length - 1];
    if (last && last[0] === point.lon && last[1] === point.lat) continue;
    ring.push([point.lon, point.lat]);
  }
  if (ring.length >= 2) {
    const first = ring[0];
    const last = ring[ring.length - 1];
    if (first[0] === last[0] && first[1] === last[1]) ring.pop();
  }
  if (ring.length < 3) return null;
  let area = 0;
  for (let i = 0; i < ring.length; i += 1) {
    const [x1, y1] = ring[i];
    const [x2, y2] = ring[(i + 1) % ring.length];
    area += x1 * y2 - x2 * y1;
  }
  if (Math.abs(area) < 1e-12) return null;
  return ring;
}

function ringCentroid(ring: Array<[number, number]>) {
  let lon = 0;
  let lat = 0;
  for (const point of ring) {
    lon += point[0];
    lat += point[1];
  }
  return { lon: lon / ring.length, lat: lat / ring.length };
}

function pointInRing(lon: number, lat: number, ring: Array<[number, number]>) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i, i += 1) {
    const [xi, yi] = ring[i];
    const [xj, yj] = ring[j];
    const crosses = yi > lat !== yj > lat && lon < ((xj - xi) * (lat - yi)) / (yj - yi) + xi;
    if (crosses) inside = !inside;
  }
  return inside;
}

function toBuilding(id: number, tags: Record<string, string> | undefined, outer: Array<[number, number]>, holes: Array<Array<[number, number]>>) {
  const size = buildingSize(tags);
  return {
    id,
    base: size.base,
    height: size.height,
    color: palette[Math.abs(id) % palette.length],
    outer,
    holes: holes.filter((hole) => {
      const center = ringCentroid(hole);
      return pointInRing(center.lon, center.lat, outer);
    }),
  } satisfies OsmBuilding;
}

export function buildingsFromOverpass(elements: OsmElement[]) {
  const buildings: OsmBuilding[] = [];
  const usedWays = new Set<number>();
  for (const element of elements) {
    if (element.type !== "relation" || !element.tags?.building) continue;
    const outers: Array<Array<[number, number]>> = [];
    const inners: Array<Array<[number, number]>> = [];
    for (const member of element.members ?? []) {
      if (member.type !== "way") continue;
      usedWays.add(member.ref);
      const ring = cleanRing(member.geometry);
      if (!ring) continue;
      if (member.role === "inner") inners.push(ring);
      else outers.push(ring);
    }
    for (const outer of outers) buildings.push(toBuilding(element.id, element.tags, outer, inners));
  }
  for (const element of elements) {
    if (element.type !== "way" || !element.tags?.building || usedWays.has(element.id)) continue;
    const outer = cleanRing(element.geometry);
    if (!outer) continue;
    buildings.push(toBuilding(element.id, element.tags, outer, []));
  }
  return buildings;
}

async function fetchOverpass(bbox: LonLatBox) {
  const query = `[out:json][timeout:90];(way["building"](${bbox.south},${bbox.west},${bbox.north},${bbox.east});relation["building"](${bbox.south},${bbox.west},${bbox.north},${bbox.east}););out geom;`;
  let lastError: unknown;
  for (const endpoint of endpoints) {
    try {
      const response = await fetch(endpoint, {
        method: "POST",
        headers: {
          "Content-Type": "application/x-www-form-urlencoded",
          "User-Agent": "SimCity-AIkarta-renderer/0.1 (local Gamla Stan orthographic render)",
        },
        body: `data=${encodeURIComponent(query)}`,
      });
      if (!response.ok) throw new Error(`${endpoint} svarade ${response.status}`);
      const payload = (await response.json()) as { elements?: OsmElement[] };
      if (!payload.elements) throw new Error(`${endpoint} saknar elements`);
      console.log(`Overpass: ${endpoint}, ${payload.elements.length} element`);
      return buildingsFromOverpass(payload.elements);
    } catch (error) {
      lastError = error;
      const message = error instanceof Error ? error.message : String(error);
      console.log(`Overpass misslyckades (${message})`);
    }
  }
  throw lastError instanceof Error ? lastError : new Error("Overpass gick inte att nå");
}

export async function ensureOsmBuildings(bbox: LonLatBox, areaId = "gamla-stan") {
  const cachePath = join(rendererDir, "test_area", `${areaId}-buildings.json`);
  try {
    const buildings = await fetchOverpass(bbox);
    if (buildings.length < 20) throw new Error(`Bara ${buildings.length} byggnader kom tillbaka`);
    const payload = {
      source: "overpass",
      fetchedAt: new Date().toISOString(),
      bbox,
      count: buildings.length,
      buildings,
    };
    await writeFile(cachePath, JSON.stringify(payload));
    return buildings;
  } catch (error) {
    if (!existsSync(cachePath)) throw error;
    const message = error instanceof Error ? error.message : String(error);
    console.log(`Använder sparade byggnadsytor efter fel: ${message}`);
    const cached = JSON.parse(await readFile(cachePath, "utf8")) as { buildings: OsmBuilding[] };
    return cached.buildings;
  }
}
