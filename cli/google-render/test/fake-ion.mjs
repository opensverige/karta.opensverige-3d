// A stand-in for Cesium ion and Google's tiles, on this machine only. Nothing here reaches
// the internet, so the renderer can be measured and tested without spending anybody's quota.
//
// GET /v1/assets/<id>/endpoint answers the way ion answers for Google Photorealistic 3D Tiles:
// an external 3DTILES asset whose url points straight at the tile server. That request is the
// one ion meters. Everything after it goes to /tiles/..., which ion never sees.
//
// The tileset is a quadtree over a box of ground around a given origin, with a block of
// buildings of different heights in every leaf: enough for the tile selection, the depth read
// and the flat check to behave as they do over a town.

import { createServer } from "node:http";
import * as Cesium from "cesium";

const LEVELS = 7; // root plus six levels below it: 4096 leaves of 750 x 375 m
const BLOCKS = 10; // buildings along each side of a leaf
const SPAN_E = 48000; // metres east-west, around the origin
const SPAN_N = 24000; // metres north-south

function hash(...parts) {
  let h = 2166136261;
  for (const part of parts) {
    h ^= part + 0x9e3779b9 + (h << 6) + (h >>> 2);
    h = Math.imul(h, 16777619) >>> 0;
  }
  return h / 4294967295;
}

/* A glb with one mesh: BLOCKS x BLOCKS boxes over a leaf of width w and depth d metres,
   centred on the tile's own east-north-up origin. glTF is y-up: (east, up, -north). */
function blocksGlb(level, x, y, w, d) {
  const positions = [];
  const normals = [];
  const indices = [];
  const box = (e0, n0, e1, n1, h) => {
    const faces = [
      [[0, 1, 0], [[e0, h, -n0], [e1, h, -n0], [e1, h, -n1], [e0, h, -n1]]],
      [[0, 0, 1], [[e0, 0, -n0], [e1, 0, -n0], [e1, h, -n0], [e0, h, -n0]]],
      [[0, 0, -1], [[e1, 0, -n1], [e0, 0, -n1], [e0, h, -n1], [e1, h, -n1]]],
      [[1, 0, 0], [[e1, 0, -n0], [e1, 0, -n1], [e1, h, -n1], [e1, h, -n0]]],
      [[-1, 0, 0], [[e0, 0, -n1], [e0, 0, -n0], [e0, h, -n0], [e0, h, -n1]]],
    ];
    for (const [normal, corners] of faces) {
      const base = positions.length / 3;
      for (const corner of corners) {
        positions.push(...corner);
        normals.push(...normal);
      }
      indices.push(base, base + 1, base + 2, base, base + 2, base + 3);
    }
  };
  // The ground of the leaf, then the buildings on it.
  box(-w / 2, -d / 2, w / 2, d / 2, 0.5);
  for (let j = 0; j < BLOCKS; j += 1) {
    for (let i = 0; i < BLOCKS; i += 1) {
      const e0 = -w / 2 + ((i + 0.15) * w) / BLOCKS;
      const n0 = -d / 2 + ((j + 0.15) * d) / BLOCKS;
      const height = level === LEVELS - 1 ? 6 + 40 * hash(level, x, y, i, j) : 4;
      box(e0, n0, e0 + 0.7 * (w / BLOCKS), n0 + 0.7 * (d / BLOCKS), height);
    }
  }
  const pos = new Float32Array(positions);
  const nor = new Float32Array(normals);
  const idx = new Uint32Array(indices);
  const min = [Infinity, Infinity, Infinity];
  const max = [-Infinity, -Infinity, -Infinity];
  for (let k = 0; k < pos.length; k += 3) {
    for (let a = 0; a < 3; a += 1) {
      min[a] = Math.min(min[a], pos[k + a]);
      max[a] = Math.max(max[a], pos[k + a]);
    }
  }
  const bin = Buffer.concat([Buffer.from(pos.buffer), Buffer.from(nor.buffer), Buffer.from(idx.buffer)]);
  const shade = 0.45 + 0.4 * hash(level, x, y);
  const gltf = {
    asset: { version: "2.0" },
    scene: 0,
    scenes: [{ nodes: [0] }],
    nodes: [{ mesh: 0 }],
    meshes: [{ primitives: [{ attributes: { POSITION: 0, NORMAL: 1 }, indices: 2, material: 0 }] }],
    materials: [{ pbrMetallicRoughness: { baseColorFactor: [shade, 0.8 * shade, 0.6, 1], metallicFactor: 0, roughnessFactor: 1 } }],
    buffers: [{ byteLength: bin.length }],
    bufferViews: [
      { buffer: 0, byteOffset: 0, byteLength: pos.byteLength, target: 34962 },
      { buffer: 0, byteOffset: pos.byteLength, byteLength: nor.byteLength, target: 34962 },
      { buffer: 0, byteOffset: pos.byteLength + nor.byteLength, byteLength: idx.byteLength, target: 34963 },
    ],
    accessors: [
      { bufferView: 0, componentType: 5126, count: pos.length / 3, type: "VEC3", min, max },
      { bufferView: 1, componentType: 5126, count: nor.length / 3, type: "VEC3" },
      { bufferView: 2, componentType: 5125, count: idx.length, type: "SCALAR" },
    ],
  };
  const pad = (buffer, fill) => Buffer.concat([buffer, Buffer.alloc((4 - (buffer.length % 4)) % 4, fill)]);
  const json = pad(Buffer.from(JSON.stringify(gltf)), 0x20);
  const body = pad(bin, 0);
  const header = Buffer.alloc(12);
  header.writeUInt32LE(0x46546c67, 0);
  header.writeUInt32LE(2, 4);
  header.writeUInt32LE(12 + 8 + json.length + 8 + body.length, 8);
  const chunk = (buffer, type) => {
    const head = Buffer.alloc(8);
    head.writeUInt32LE(buffer.length, 0);
    head.writeUInt32LE(type, 4);
    return Buffer.concat([head, buffer]);
  };
  return Buffer.concat([header, chunk(json, 0x4e4f534a), chunk(body, 0x004e4942)]);
}

function tilesetJson(originLat, originLon) {
  const tile = (level, x, y) => {
    const n = 2 ** level;
    const w = SPAN_E / n;
    const d = SPAN_N / n;
    const east = -SPAN_E / 2 + (x + 0.5) * w;
    const north = -SPAN_N / 2 + (y + 0.5) * d;
    // The tile's centre on the ellipsoid, on the plane that touches it at the origin.
    const origin = Cesium.Cartesian3.fromDegrees(originLon, originLat, 0);
    const enu = Cesium.Transforms.eastNorthUpToFixedFrame(origin);
    const centre = Cesium.Matrix4.multiplyByPoint(enu, new Cesium.Cartesian3(east, north, 0), new Cesium.Cartesian3());
    const transform = Cesium.Transforms.eastNorthUpToFixedFrame(centre);
    const node = {
      boundingVolume: { box: [0, 0, 30, w / 2, 0, 0, 0, d / 2, 0, 0, 0, 60] },
      geometricError: level === LEVELS - 1 ? 0 : 400 / 2 ** level,
      refine: "REPLACE",
      content: { uri: `c/${level}/${x}/${y}.glb` },
      transform: level === 0 ? Cesium.Matrix4.toArray(transform) : undefined,
    };
    if (level > 0) {
      // Children of the root sit in the root's frame: their box centre moves, not a transform.
      const root = tile.rootCentre;
      const local = Cesium.Matrix4.multiplyByPoint(Cesium.Matrix4.inverse(root, new Cesium.Matrix4()), centre, new Cesium.Cartesian3());
      node.boundingVolume.box[0] = local.x;
      node.boundingVolume.box[1] = local.y;
      node.content.uri = `c/${level}/${x}/${y}.glb?e=${local.x.toFixed(2)}&n=${local.y.toFixed(2)}`;
    }
    if (level < LEVELS - 1) {
      node.children = [];
      for (const [dx, dy] of [[0, 0], [1, 0], [0, 1], [1, 1]]) node.children.push(tile(level + 1, 2 * x + dx, 2 * y + dy));
    }
    return node;
  };
  const origin = Cesium.Cartesian3.fromDegrees(originLon, originLat, 0);
  tile.rootCentre = Cesium.Transforms.eastNorthUpToFixedFrame(origin);
  const root = tile(0, 0, 0);
  root.transform = Cesium.Matrix4.toArray(tile.rootCentre);
  return { asset: { version: "1.1" }, geometricError: 800, root };
}

/* A glb whose boxes are moved to (e, n) in the root's frame: the leaf's own offset is baked
   into the vertices, since only the root has a transform. */
function placedGlb(level, x, y, e, n) {
  const w = SPAN_E / 2 ** level;
  const d = SPAN_N / 2 ** level;
  const glb = blocksGlb(level, x, y, w, d);
  if (!e && !n) return glb;
  // Offset POSITION in place: JSON chunk length is at 12, BIN starts after it.
  const jsonLength = glb.readUInt32LE(12);
  const gltf = JSON.parse(glb.subarray(20, 20 + jsonLength).toString());
  const count = gltf.accessors[0].count;
  const binStart = 20 + jsonLength + 8;
  for (let k = 0; k < count; k += 1) {
    const at = binStart + k * 12;
    glb.writeFloatLE(glb.readFloatLE(at) + e, at);
    glb.writeFloatLE(glb.readFloatLE(at + 8) - n, at + 8);
  }
  gltf.accessors[0].min[0] += e;
  gltf.accessors[0].max[0] += e;
  gltf.accessors[0].min[2] -= n;
  gltf.accessors[0].max[2] -= n;
  const fixed = Buffer.from(JSON.stringify(gltf));
  if (fixed.length > jsonLength) return glb; // bounds a little stale; Cesium does not need them
  fixed.copy(glb, 20);
  glb.fill(0x20, 20 + fixed.length, 20 + jsonLength);
  return glb;
}

export async function startFakeIon({ originLat = 59.335, originLon = 18.055, status = 200, delayMs = 0 } = {}) {
  const stats = { endpoint: 0, endpointRefused: 0, root: 0, tiles: 0, bytes: 0 };
  const tileset = Buffer.from(JSON.stringify(tilesetJson(originLat, originLon)));
  const state = { status, failTiles: 0 };
  const server = createServer((request, response) => {
    const url = new URL(request.url || "/", "http://127.0.0.1");
    const send = (code, type, body) => {
      response.writeHead(code, {
        "Content-Type": type,
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Headers": request.headers["access-control-request-headers"] || "*",
        "Cache-Control": "no-store",
      });
      response.end(body);
    };
    if (request.method === "OPTIONS") return send(204, "text/plain", "");
    const later = (fn) => (delayMs ? setTimeout(fn, delayMs) : fn());
    const endpoint = url.pathname.match(/^\/v1\/assets\/(\d+)\/endpoint$/);
    if (endpoint) {
      if (state.status !== 200) {
        stats.endpointRefused += 1;
        return send(state.status, "application/json", JSON.stringify({ code: state.status === 429 ? "QUOTA" : "INVALID_TOKEN" }));
      }
      stats.endpoint += 1;
      const base = `http://127.0.0.1:${server.address().port}`;
      return send(
        200,
        "application/json",
        JSON.stringify({
          type: "3DTILES",
          externalType: "3DTILES",
          options: { url: `${base}/tiles/root.json?key=fake` },
          attributions: [{ html: "Fake tiles for tests", collapsible: false }],
        }),
      );
    }
    if (url.pathname === "/tiles/root.json") {
      stats.root += 1;
      stats.bytes += tileset.length;
      return later(() => send(200, "application/json", tileset));
    }
    const leaf = url.pathname.match(/^\/tiles\/c\/(\d+)\/(\d+)\/(\d+)\.glb$/);
    if (leaf && state.failTiles > 0) {
      // Google refuses the tiles of a session that has ended.
      state.failTiles -= 1;
      stats.tileRefused = (stats.tileRefused || 0) + 1;
      return send(403, "application/json", JSON.stringify({ error: "session expired" }));
    }
    if (leaf) {
      const [level, x, y] = leaf.slice(1).map(Number);
      const body = placedGlb(level, x, y, Number(url.searchParams.get("e") || 0), Number(url.searchParams.get("n") || 0));
      stats.tiles += 1;
      stats.bytes += body.length;
      return later(() => send(200, "model/gltf-binary", body));
    }
    return send(404, "text/plain", "");
  });
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  return {
    url: `http://127.0.0.1:${server.address().port}/`,
    stats,
    setStatus(code) {
      state.status = code;
    },
    failTiles(count) {
      state.failTiles = count;
    },
    close: () => new Promise((done) => server.close(() => done())),
  };
}
