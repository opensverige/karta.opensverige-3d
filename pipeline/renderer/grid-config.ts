import { ecefToGeodetic, geodeticToEcef, type TileCamera } from "./camera-config.ts";

/**
 * One map, one camera. Every shot is the same orthographic camera (pitch -45°), moved sideways
 * in its own image plane, so neighbouring shots line up to the pixel.
 *
 * There are two grids, one per viewing direction. A run picks one with the environment variable
 * SIMCITY_GRID; shots of different grids never go in the same folder.
 *   stockholm-grid-1      heading 45°, looking north-east. The first map. The default.
 *   stockholm-grid-north  heading 0°, looking north, so north is up as on ordinary maps.
 *   goteborg-grid-north   heading 0°, with its own origin at Gustaf Adolfs torg in Gothenburg.
 *                         A grid is flat around its origin, so every city has its own.
 *   malmo-grid-north      heading 0°, with its own origin at Stortorget in Malmö.
 *
 * Image-plane coordinates are metres from the origin below: X to the right, Y up the picture
 * (foreshortened, plus height). A point at east e, north n, height h from the origin, seen with
 * heading a, lands at
 *   X = e cos a - n sin a,   Y = (e sin a + n cos a) / sqrt(2) + h / sqrt(2).
 * For heading 45° that is X = (e - n) / sqrt(2), Y = (e + n) / 2 + h / sqrt(2);
 * for heading 0° it is X = e, Y = (n + h) / sqrt(2).
 * Shot (col, row) covers X in [col, col + 1) * S and Y in [row, row + 1) * S, S = 512 m.
 */
const STOCKHOLM = { latitude: 59.335, longitude: 18.055 };
const GOTEBORG = { latitude: 57.707, longitude: 11.967 };
const MALMO = { latitude: 55.605, longitude: 13.0 };
const GRIDS: Record<string, { heading: number; origin: { latitude: number; longitude: number } }> = {
  "stockholm-grid-1": { heading: 45, origin: STOCKHOLM },
  "stockholm-grid-north": { heading: 0, origin: STOCKHOLM },
  "goteborg-grid-north": { heading: 0, origin: GOTEBORG },
  "malmo-grid-north": { heading: 0, origin: MALMO },
};
const gridId = process.env.SIMCITY_GRID || "stockholm-grid-1";
if (!(gridId in GRIDS)) {
  throw new Error(`SIMCITY_GRID=${gridId} is not a known grid (${Object.keys(GRIDS).join(", ")})`);
}

export const GRID = {
  id: gridId,
  origin: { ...GRIDS[gridId].origin, height: 0 },
  headingDegrees: GRIDS[gridId].heading,
  pitchDegrees: -45,
  metersPerPixel: 0.25,
  shotPixels: 2048,
  rangeMeters: 4000,
  // Depth of what a shot can see, around the range: tall buildings come closer, low ground at
  // the top of the picture lies further away.
  nearMarginMeters: 700,
  farMarginMeters: 350,
  // One grey level per metre above the ellipsoid. Sea level in Stockholm is about 24 m, in
  // Gothenburg about 36 m.
  heightEncoding: { minMeters: 0, maxMeters: 255 },
};

type Vec = [number, number, number];

function add(a: Vec, b: Vec, scale = 1): Vec {
  return [a[0] + b[0] * scale, a[1] + b[1] * scale, a[2] + b[2] * scale];
}

function mix(parts: Array<[Vec, number]>): Vec {
  let out: Vec = [0, 0, 0];
  for (const [vector, scale] of parts) out = add(out, vector, scale);
  return out;
}

export function gridBasis() {
  const lat = (GRID.origin.latitude * Math.PI) / 180;
  const lon = (GRID.origin.longitude * Math.PI) / 180;
  const east: Vec = [-Math.sin(lon), Math.cos(lon), 0];
  const north: Vec = [-Math.sin(lat) * Math.cos(lon), -Math.sin(lat) * Math.sin(lon), Math.cos(lat)];
  const up: Vec = [Math.cos(lat) * Math.cos(lon), Math.cos(lat) * Math.sin(lon), Math.sin(lat)];
  const r = Math.SQRT1_2;
  if (GRID.headingDegrees === 45) {
    // The first grid keeps the exact numbers its shots were rendered with.
    return {
      east,
      north,
      up,
      // looking north-east and 45° down
      direction: mix([[east, 0.5], [north, 0.5], [up, -r]]),
      // picture right = south-east on the ground
      right: mix([[east, r], [north, -r]]),
      // picture up
      cameraUp: mix([[east, 0.5], [north, 0.5], [up, r]]),
      // north-east along the ground
      groundForward: mix([[east, r], [north, r]]),
    };
  }
  const heading = (GRID.headingDegrees * Math.PI) / 180;
  // the direction the camera looks, laid flat on the ground
  const groundForward = mix([[east, Math.sin(heading)], [north, Math.cos(heading)]]);
  return {
    east,
    north,
    up,
    // 45° down
    direction: mix([[groundForward, r], [up, -r]]),
    right: mix([[east, Math.cos(heading)], [north, -Math.sin(heading)]]),
    cameraUp: mix([[groundForward, r], [up, r]]),
    groundForward,
  };
}

/** Ground point (height 0 at the origin's tangent plane) for image-plane metres X, Y. */
export function groundPoint(x: number, y: number) {
  const basis = gridBasis();
  const origin = geodeticToEcef(GRID.origin.latitude, GRID.origin.longitude, GRID.origin.height);
  const start: Vec = [origin.x, origin.y, origin.z];
  const point = mix([[start, 1], [basis.right, x], [basis.groundForward, y * Math.SQRT2]]);
  return { ecef: point, geodetic: ecefToGeodetic(point[0], point[1], point[2]) };
}

export function buildShotCamera(col: number, row: number) {
  const basis = gridBasis();
  const size = GRID.shotPixels * GRID.metersPerPixel;
  const xMin = col * size;
  const yMin = row * size;
  const centre = groundPoint(xMin + size / 2, yMin + size / 2);
  const position = add(centre.ecef, basis.direction, -GRID.rangeMeters);
  const corners = [
    groundPoint(xMin, yMin),
    groundPoint(xMin + size, yMin),
    groundPoint(xMin, yMin + size),
    groundPoint(xMin + size, yMin + size),
  ].map((corner) => corner.geodetic);
  const bbox = {
    west: Math.min(...corners.map((corner) => corner.longitude)),
    east: Math.max(...corners.map((corner) => corner.longitude)),
    south: Math.min(...corners.map((corner) => corner.latitude)),
    north: Math.max(...corners.map((corner) => corner.latitude)),
  };
  const camera = {
    districtId: `shot_${col}_${row}`,
    label: `Ruta ${col},${row}`,
    bbox,
    groundSizeMeters: { east: size, north: size * Math.SQRT2 },
    width: GRID.shotPixels,
    height: GRID.shotPixels,
    screenMetersPerPixel: { x: GRID.metersPerPixel, y: GRID.metersPerPixel },
    headingDegrees: GRID.headingDegrees,
    pitchDegrees: GRID.pitchDegrees,
    rollDegrees: 0,
    projection: "orthographic" as const,
    cameraId: GRID.id,
    // the sun and the stand-in use this; it is the same for every shot
    lookAt: { ...GRID.origin },
    destination: ecefToGeodetic(position[0], position[1], position[2]),
    offsetEnu: { east: 0, north: 0, up: 0 },
    frustum: {
      left: -size / 2,
      right: size / 2,
      top: size / 2,
      bottom: -size / 2,
      near: GRID.rangeMeters - GRID.nearMarginMeters,
      far: GRID.rangeMeters + GRID.farMarginMeters,
    },
    heightEncoding: { ...GRID.heightEncoding },
    standIn: { blocks: [], probes: [] },
    // read by renderer/page/main.js
    pose: {
      position,
      direction: basis.direction,
      up: basis.cameraUp,
      right: basis.right,
    },
    strictSettle: true,
    grid: { col, row, xMin, xMax: xMin + size, yMin, yMax: yMin + size },
  };
  return camera as unknown as TileCamera & typeof camera;
}
