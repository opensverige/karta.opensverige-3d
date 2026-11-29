import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import * as THREE from "three";

/**
 * Ortografisk 45°-kamera för Gamla Stan-testrutan.
 * Rutan ligger i test_area/gamla-stan.json.
 */
export const SHARED_ISOMETRIC_CAMERA = {
  id: "stockholm-iso-45",
  headingDegrees: 45,
  pitchDegrees: -45,
  rollDegrees: 0,
  projection: "orthographic" as const,
  screenMetersPerPixel: 0.25,
  rangeMeters: 4000,
  volumeHeightMeters: 90,
  padding: 1.06,
  heightEncoding: {
    minMeters: -10,
    maxMeters: 160,
  },
};

export const DISTRICT_IDS = ["gamla-stan", "sodermalm", "norrmalm", "ostermalm", "kungsholmen", "djurgarden", "vasastan", "adolf-fredrik", "humlegarden", "gardet", "odenplan", "observatorielunden", "villastaden", "tessinparken", "norra-djurgarden", "pampas", "vanadislunden", "albano", "hjorthagen"] as const;

export type DistrictId = (typeof DISTRICT_IDS)[number];

export interface LonLatBox {
  west: number;
  south: number;
  east: number;
  north: number;
}

export interface District {
  id: DistrictId;
  label: string;
  bbox: LonLatBox;
}

function loadArea(id: DistrictId) {
  return JSON.parse(
    readFileSync(fileURLToPath(new URL(`./test_area/${id}.json`, import.meta.url)), "utf8"),
  ) as { id: DistrictId; name: string; bbox: LonLatBox; screenMetersPerPixel: number };
}

/** Samma 45°-kamera. Gränserna ligger i test_area/<id>.json. */
export const DISTRICTS: Record<DistrictId, District> = {
  "gamla-stan": {
    id: "gamla-stan",
    label: loadArea("gamla-stan").name,
    bbox: loadArea("gamla-stan").bbox,
  },
  sodermalm: {
    id: "sodermalm",
    label: loadArea("sodermalm").name,
    bbox: loadArea("sodermalm").bbox,
  },
  norrmalm: {
    id: "norrmalm",
    label: loadArea("norrmalm").name,
    bbox: loadArea("norrmalm").bbox,
  },
  ostermalm: {
    id: "ostermalm",
    label: loadArea("ostermalm").name,
    bbox: loadArea("ostermalm").bbox,
  },
  kungsholmen: {
    id: "kungsholmen",
    label: loadArea("kungsholmen").name,
    bbox: loadArea("kungsholmen").bbox,
  },
  djurgarden: {
    id: "djurgarden",
    label: loadArea("djurgarden").name,
    bbox: loadArea("djurgarden").bbox,
  },
  vasastan: {
    id: "vasastan",
    label: loadArea("vasastan").name,
    bbox: loadArea("vasastan").bbox,
  },
  "adolf-fredrik": {
    id: "adolf-fredrik",
    label: loadArea("adolf-fredrik").name,
    bbox: loadArea("adolf-fredrik").bbox,
  },
  humlegarden: {
    id: "humlegarden",
    label: loadArea("humlegarden").name,
    bbox: loadArea("humlegarden").bbox,
  },
  gardet: {
    id: "gardet",
    label: loadArea("gardet").name,
    bbox: loadArea("gardet").bbox,
  },
  odenplan: {
    id: "odenplan",
    label: loadArea("odenplan").name,
    bbox: loadArea("odenplan").bbox,
  },
  observatorielunden: {
    id: "observatorielunden",
    label: loadArea("observatorielunden").name,
    bbox: loadArea("observatorielunden").bbox,
  },
  villastaden: {
    id: "villastaden",
    label: loadArea("villastaden").name,
    bbox: loadArea("villastaden").bbox,
  },
  tessinparken: {
    id: "tessinparken",
    label: loadArea("tessinparken").name,
    bbox: loadArea("tessinparken").bbox,
  },
  "norra-djurgarden": {
    id: "norra-djurgarden",
    label: loadArea("norra-djurgarden").name,
    bbox: loadArea("norra-djurgarden").bbox,
  },
  pampas: {
    id: "pampas",
    label: loadArea("pampas").name,
    bbox: loadArea("pampas").bbox,
  },
  vanadislunden: {
    id: "vanadislunden",
    label: loadArea("vanadislunden").name,
    bbox: loadArea("vanadislunden").bbox,
  },
  albano: {
    id: "albano",
    label: loadArea("albano").name,
    bbox: loadArea("albano").bbox,
  },
  hjorthagen: {
    id: "hjorthagen",
    label: loadArea("hjorthagen").name,
    bbox: loadArea("hjorthagen").bbox,
  },
};

export function isDistrictId(value: string): value is DistrictId {
  return (DISTRICT_IDS as string[]).includes(value);
}

export interface Geodetic {
  latitude: number;
  longitude: number;
  height: number;
}

export interface StandInBlock {
  longitude: number;
  latitude: number;
  centerHeight: number;
  dimensions: [number, number, number];
  color: string;
}

export interface PixelProbe {
  name: "ground" | "roof";
  expectedMeters: number;
  pixel: { x: number; y: number };
}

export interface TileCamera {
  districtId: DistrictId;
  label: string;
  bbox: LonLatBox;
  groundSizeMeters: { east: number; north: number };
  width: number;
  height: number;
  screenMetersPerPixel: { x: number; y: number };
  headingDegrees: number;
  pitchDegrees: number;
  rollDegrees: number;
  projection: "orthographic";
  cameraId: string;
  lookAt: Geodetic;
  destination: Geodetic;
  offsetEnu: { east: number; north: number; up: number };
  frustum: {
    left: number;
    right: number;
    top: number;
    bottom: number;
    near: number;
    far: number;
  };
  heightEncoding: { minMeters: number; maxMeters: number };
  standIn: { blocks: StandInBlock[]; probes: PixelProbe[] };
}

const WGS84_A = 6378137;
const WGS84_E2 = (1 / 298.257223563) * (2 - 1 / 298.257223563);

export function geodeticToEcef(latitude: number, longitude: number, height: number) {
  const lat = (latitude * Math.PI) / 180;
  const lon = (longitude * Math.PI) / 180;
  const sinLat = Math.sin(lat);
  const cosLat = Math.cos(lat);
  const n = WGS84_A / Math.sqrt(1 - WGS84_E2 * sinLat * sinLat);
  return {
    x: (n + height) * cosLat * Math.cos(lon),
    y: (n + height) * cosLat * Math.sin(lon),
    z: (n * (1 - WGS84_E2) + height) * sinLat,
  };
}

export function ecefToGeodetic(x: number, y: number, z: number): Geodetic {
  const lon = Math.atan2(y, x);
  const p = Math.hypot(x, y);
  let lat = Math.atan2(z, p * (1 - WGS84_E2));
  for (let i = 0; i < 8; i += 1) {
    const sinLat = Math.sin(lat);
    const n = WGS84_A / Math.sqrt(1 - WGS84_E2 * sinLat * sinLat);
    lat = Math.atan2(z + WGS84_E2 * n * sinLat, p);
  }
  const sinLat = Math.sin(lat);
  const n = WGS84_A / Math.sqrt(1 - WGS84_E2 * sinLat * sinLat);
  const height = p / Math.cos(lat) - n;
  return {
    latitude: (lat * 180) / Math.PI,
    longitude: (lon * 180) / Math.PI,
    height,
  };
}

export function enuOffsetToGeodetic(origin: Geodetic, east: number, north: number, up: number): Geodetic {
  const lat = (origin.latitude * Math.PI) / 180;
  const lon = (origin.longitude * Math.PI) / 180;
  const sinLat = Math.sin(lat);
  const cosLat = Math.cos(lat);
  const sinLon = Math.sin(lon);
  const cosLon = Math.cos(lon);
  const dx = -sinLon * east - sinLat * cosLon * north + cosLat * cosLon * up;
  const dy = cosLon * east - sinLat * sinLon * north + cosLat * sinLon * up;
  const dz = cosLat * north + sinLat * up;
  const o = geodeticToEcef(origin.latitude, origin.longitude, origin.height);
  return ecefToGeodetic(o.x + dx, o.y + dy, o.z + dz);
}

function lookDirectionEnu(headingDegrees: number, pitchDegrees: number) {
  const heading = (headingDegrees * Math.PI) / 180;
  const pitch = (pitchDegrees * Math.PI) / 180;
  const cosPitch = Math.cos(pitch);
  const east = Math.sin(heading) * cosPitch;
  const north = Math.cos(heading) * cosPitch;
  const up = Math.sin(pitch);
  const length = Math.hypot(east, north, up);
  return { east: east / length, north: north / length, up: up / length };
}

function enuToThree(east: number, north: number, up: number) {
  return new THREE.Vector3(east, up, -north);
}

function bboxMeters(bbox: LonLatBox) {
  const lat = (((bbox.south + bbox.north) / 2) * Math.PI) / 180;
  const east = (bbox.east - bbox.west) * (111412.84 * Math.cos(lat) - 93.5 * Math.cos(3 * lat));
  const north =
    (bbox.north - bbox.south) *
    (111132.95 - 559.82 * Math.cos(2 * lat) + 1.175 * Math.cos(4 * lat));
  return { east, north };
}

function projectPixel(
  point: THREE.Vector3,
  view: THREE.Matrix4,
  frustum: TileCamera["frustum"],
  width: number,
  height: number,
) {
  const cameraSpace = point.clone().applyMatrix4(view);
  const u = (cameraSpace.x - frustum.left) / (frustum.right - frustum.left);
  const v = (cameraSpace.y - frustum.bottom) / (frustum.top - frustum.bottom);
  return {
    x: Math.min(width - 1, Math.max(0, u * width)),
    y: Math.min(height - 1, Math.max(0, (1 - v) * height)),
  };
}

export function buildTileCamera(
  districtId: DistrictId,
  options?: { metersPerPixel?: number; maxEdge?: number },
): TileCamera {
  const district = DISTRICTS[districtId];
  const shared = SHARED_ISOMETRIC_CAMERA;
  const ground = bboxMeters(district.bbox);
  const halfEast = ground.east / 2;
  const halfNorth = ground.north / 2;
  const lookHeight = shared.volumeHeightMeters / 2;
  const direction = lookDirectionEnu(shared.headingDegrees, shared.pitchDegrees);
  const range = shared.rangeMeters;
  const offsetEast = -direction.east * range;
  const offsetNorth = -direction.north * range;
  const offsetUp = -direction.up * range;

  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, range * 4);
  camera.position.copy(enuToThree(offsetEast, offsetNorth, offsetUp));
  camera.up.set(0, 1, 0);
  camera.lookAt(0, 0, 0);
  camera.updateMatrixWorld(true);
  const view = camera.matrixWorldInverse.clone();

  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  let minZ = Infinity;
  let maxZ = -Infinity;
  for (const east of [-halfEast, halfEast]) {
    for (const north of [-halfNorth, halfNorth]) {
      for (const up of [0, shared.volumeHeightMeters]) {
        const point = enuToThree(east, north, up - lookHeight).applyMatrix4(view);
        minX = Math.min(minX, point.x);
        maxX = Math.max(maxX, point.x);
        minY = Math.min(minY, point.y);
        maxY = Math.max(maxY, point.y);
        minZ = Math.min(minZ, point.z);
        maxZ = Math.max(maxZ, point.z);
      }
    }
  }

  const centerX = (minX + maxX) / 2;
  const centerY = (minY + maxY) / 2;
  const halfW = ((maxX - minX) / 2) * shared.padding;
  const halfH = ((maxY - minY) / 2) * shared.padding;
  const metersPerPixel = options?.metersPerPixel ?? loadArea(districtId).screenMetersPerPixel;
  let width = Math.max(2, Math.ceil((halfW * 2) / metersPerPixel));
  let height = Math.max(2, Math.ceil((halfH * 2) / metersPerPixel));
  const maxEdge = options?.maxEdge;
  if (maxEdge && Math.max(width, height) > maxEdge) {
    const scale = maxEdge / Math.max(width, height);
    width = Math.max(2, Math.round(width * scale));
    height = Math.max(2, Math.round(height * scale));
  }
  if (width % 2 === 1) width += 1;
  if (height % 2 === 1) height += 1;

  const frustum = {
    left: centerX - halfW,
    right: centerX + halfW,
    top: centerY + halfH,
    bottom: centerY - halfH,
    near: Math.max(1, -maxZ - 80),
    far: -minZ + 80,
  };
  if (!(frustum.left < frustum.right && frustum.bottom < frustum.top && frustum.near < frustum.far)) {
    throw new Error(`Ogiltig frustum för ${district.label}`);
  }

  const origin: Geodetic = {
    latitude: (district.bbox.south + district.bbox.north) / 2,
    longitude: (district.bbox.west + district.bbox.east) / 2,
    height: 0,
  };
  const lookAt = enuOffsetToGeodetic(origin, 0, 0, lookHeight);
  const destination = enuOffsetToGeodetic(origin, offsetEast, offsetNorth, lookHeight + offsetUp);
  if (!(destination.height > lookAt.height)) {
    throw new Error("Kameran hamnade under målet");
  }
  if (!(destination.latitude < lookAt.latitude && destination.longitude < lookAt.longitude)) {
    throw new Error("Kameran ska ligga sydväst om målet vid heading 45°");
  }

  const tower = { east: 0, north: 0, width: 18, depth: 18, height: 60, color: "#8d3b32" };
  const blocks = [
    tower,
    { east: -80, north: 48, width: 36, depth: 22, height: 24, color: "#c4a574" },
    { east: 62, north: 28, width: 28, depth: 18, height: 18, color: "#efe1c6" },
    { east: 46, north: -58, width: 32, depth: 24, height: 30, color: "#a3533a" },
    { east: -36, north: -52, width: 26, depth: 20, height: 16, color: "#d7c09a" },
    { east: -96, north: -18, width: 22, depth: 16, height: 14, color: "#b85a42" },
  ];
  const standInBlocks: StandInBlock[] = blocks.map((block) => {
    const position = enuOffsetToGeodetic(origin, block.east, block.north, block.height / 2);
    return {
      longitude: position.longitude,
      latitude: position.latitude,
      centerHeight: position.height,
      dimensions: [block.width, block.depth, block.height],
      color: block.color,
    };
  });

  const probes: PixelProbe[] = [
    {
      name: "ground",
      expectedMeters: 0,
      pixel: projectPixel(
        enuToThree(halfEast * 0.72, halfNorth * 0.72, -lookHeight),
        view,
        frustum,
        width,
        height,
      ),
    },
    {
      name: "roof",
      expectedMeters: tower.height,
      pixel: projectPixel(enuToThree(tower.east, tower.north, tower.height - lookHeight), view, frustum, width, height),
    },
  ];

  return {
    districtId,
    label: district.label,
    bbox: district.bbox,
    groundSizeMeters: ground,
    width,
    height,
    screenMetersPerPixel: {
      x: (frustum.right - frustum.left) / width,
      y: (frustum.top - frustum.bottom) / height,
    },
    headingDegrees: shared.headingDegrees,
    pitchDegrees: shared.pitchDegrees,
    rollDegrees: shared.rollDegrees,
    projection: shared.projection,
    cameraId: shared.id,
    lookAt,
    destination,
    offsetEnu: { east: offsetEast, north: offsetNorth, up: offsetUp },
    frustum,
    heightEncoding: shared.heightEncoding,
    standIn: { blocks: standInBlocks, probes },
  };
}
