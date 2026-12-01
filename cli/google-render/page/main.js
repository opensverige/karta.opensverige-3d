/* Cells from Google Photorealistic 3D Tiles. render.mjs sets the page up once, loads the tileset
   once, and then hands it one camera after another (rutor/renderer/google.py makes them).

   Cesium ion meters one request: GET /v1/assets/<id>/endpoint, made when the tileset is loaded.
   Google answers the root tileset that follows with a session for its tiles that lasts at least
   three hours. So the page keeps one Viewer and one tileset for as long as render.mjs keeps it,
   and a new cell only moves the camera. */
(function () {
  "use strict";

  const TILE_WAIT_MS = 240000;

  let viewer = null;
  let tileset = null;
  let tilesetAsset = null;
  // Tiles that failed since the current job began. Cesium does not ask for a failed tile again,
  // and the frame would come out with a hole where it belonged.
  let failedTiles = [];
  let contextLost = false;

  function cartesian(v) {
    return new Cesium.Cartesian3(v[0], v[1], v[2]);
  }

  /* The live map's camera: position and axes in the earth-centred frame, from
     rutor/renderer/google.py. Only the position changes from cell to cell. Set directly: a
     flight would ask for tiles all along its way. */
  function applyCamera(view) {
    viewer.camera.lookAtTransform(Cesium.Matrix4.IDENTITY);
    viewer.camera.position = cartesian(view.position);
    viewer.camera.direction = cartesian(view.direction);
    viewer.camera.up = cartesian(view.up);
    viewer.camera.right = cartesian(view.right);
    const frustum = new Cesium.OrthographicOffCenterFrustum();
    frustum.left = view.frustum.left;
    frustum.right = view.frustum.right;
    frustum.bottom = view.frustum.bottom;
    frustum.top = view.frustum.top;
    frustum.near = view.frustum.near;
    frustum.far = view.frustum.far;
    viewer.camera.frustum = frustum;
  }

  /* Cesium's tile selection assumes a perspective camera. With an orthographic one every tile
     is the same distance in screen terms, so the error is the geometric error over the pixel
     size. Without this the tiles stay coarse. */
  function useOrthographicScreenSpaceError(tiles) {
    const root = tiles && tiles.root;
    if (!root) return;
    const proto = Object.getPrototypeOf(root);
    if (!proto || proto.__pixelbyggetOrtho || typeof proto.getScreenSpaceError !== "function") return;
    const original = proto.getScreenSpaceError;
    proto.getScreenSpaceError = function (frameState, useParentGeometricError, heightFraction) {
      const frustum = frameState.camera && frameState.camera.frustum;
      if (!(frustum instanceof Cesium.OrthographicOffCenterFrustum)) {
        return original.call(this, frameState, useParentGeometricError, heightFraction);
      }
      const parentError = this.parent ? this.parent.geometricError : this._tileset && this._tileset._scaledGeometricError;
      const geometricError = useParentGeometricError ? parentError : this.geometricError;
      if (!geometricError) return 0;
      const context = frameState.context;
      const width = context.drawingBufferWidth;
      const height = context.drawingBufferHeight * (heightFraction || 1);
      const pixelSize = Math.max(frustum.top - frustum.bottom, frustum.right - frustum.left) / Math.max(width, height);
      return geometricError / pixelSize / (frameState.pixelRatio || 1);
    };
    proto.__pixelbyggetOrtho = true;
  }

  function sleep(ms) {
    return new Promise(function (resolve) {
      setTimeout(resolve, ms);
    });
  }

  /* Ready when the tiles this camera needs are in: the statistics and tilesLoaded are worked out
     anew in every frame, for the camera of that frame, so nothing from the last cell counts. */
  async function waitForTiles() {
    const started = performance.now();
    let settledFrames = 0;
    while (performance.now() - started < TILE_WAIT_MS) {
      viewer.scene.render();
      if (contextLost) throw new Error("webgl context lost");
      if (failedTiles.length) {
        const error = new Error("tiles failed to load: " + failedTiles.slice(-3).join("; "));
        error.tileFailure = true;
        throw error;
      }
      const stats = tileset.statistics || {};
      const ready = stats.numberOfTilesWithContentReady || 0;
      const pending = stats.numberOfPendingRequests || 0;
      const processing = stats.numberOfTilesProcessing || 0;
      if (ready > 0 && tileset.tilesLoaded === true && pending === 0 && processing === 0) {
        settledFrames += 1;
        // A few quiet frames in a row: a refinement can start right after a load ends.
        if (settledFrames >= 8) return ready;
      } else {
        settledFrames = 0;
      }
      await sleep(250);
    }
    throw new Error("the tiles did not finish loading within " + TILE_WAIT_MS / 1000 + " s");
  }

  /* How high the picture's surface lies, on a grid of HEIGHT_GRID x HEIGHT_GRID points, read
     from the depth of the frame that was just drawn. rutor uses it to tell a place where
     Google has 3D buildings from one where the houses are a photo on flat ground. Null where
     nothing can be read: the caller then leaves the question open. */
  const HEIGHT_GRID = 24;

  function surfaceHeights() {
    const scene = viewer.scene;
    const canvas = viewer.canvas;
    if (!scene.pickPositionSupported) return null;
    const heights = [];
    for (let j = 0; j < HEIGHT_GRID; j += 1) {
      for (let i = 0; i < HEIGHT_GRID; i += 1) {
        const at = new Cesium.Cartesian2(
          ((i + 0.5) * canvas.width) / HEIGHT_GRID,
          ((j + 0.5) * canvas.height) / HEIGHT_GRID,
        );
        let hit;
        try {
          hit = scene.pickPosition(at);
        } catch (error) {
          return null;
        }
        if (!hit) return null;
        heights.push(Math.round(Cesium.Cartographic.fromCartesian(hit).height * 10) / 10);
      }
    }
    return heights;
  }

  /* The Viewer, once per page. No imagery, no terrain from ion, no globe, no sky: the cell is
     the tileset alone, so nothing here asks Cesium ion for anything. */
  window.setupViewer = function setupViewer() {
    const probe = document.createElement("canvas");
    if (!probe.getContext("webgl2")) {
      throw new Error("headless Chrome has no WebGL2");
    }
    if (viewer) return { cesium: Cesium.VERSION };
    viewer = new Cesium.Viewer("cesiumContainer", {
      animation: false,
      timeline: false,
      baseLayerPicker: false,
      geocoder: false,
      homeButton: false,
      sceneModePicker: false,
      navigationHelpButton: false,
      infoBox: false,
      selectionIndicator: false,
      fullscreenButton: false,
      baseLayer: false,
      skyBox: false,
      skyAtmosphere: false,
      terrainProvider: new Cesium.EllipsoidTerrainProvider(),
      // Frames are drawn when a job asks for them, and not in between.
      useDefaultRenderLoop: false,
      requestRenderMode: false,
      msaaSamples: 1,
      creditContainer: document.createElement("div"),
      contextOptions: { webgl: { alpha: false, antialias: false, preserveDrawingBuffer: true } },
    });
    viewer.useBrowserRecommendedResolution = false;
    viewer.resolutionScale = 1;
    const scene = viewer.scene;
    scene.backgroundColor = Cesium.Color.BLACK;
    scene.fog.enabled = false;
    scene.globe.show = false;
    if (scene.sun) scene.sun.show = false;
    if (scene.moon) scene.moon.show = false;
    scene.postProcessStages.fxaa.enabled = false;
    if ("highDynamicRange" in scene) scene.highDynamicRange = false;
    scene.screenSpaceCameraController.enableInputs = false;
    viewer.canvas.addEventListener("webglcontextlost", function () {
      contextLost = true;
    });
    viewer.resize();
    return { cesium: Cesium.VERSION };
  };

  /* The tileset, from Cesium ion: the one metered request. Called once per page, and again only
     when render.mjs decides the session is old or a tile was refused. */
  window.loadTileset = async function loadTileset(config) {
    if (tileset) {
      viewer.scene.primitives.remove(tileset);
      tileset = null;
    }
    Cesium.Ion.defaultAccessToken = config.token;
    if (config.ionServer) Cesium.Ion.defaultServer = config.ionServer;
    let loaded;
    try {
      loaded = await Cesium.Cesium3DTileset.fromIonAssetId(config.asset, { maximumScreenSpaceError: 1 });
    } catch (error) {
      // Cesium throws a RequestErrorEvent, not an Error: say the status in words that reach Node.
      const status = error && error.statusCode;
      throw new Error(status ? "the Cesium ion endpoint answered " + status : "the tileset did not load: " + String(error));
    }
    loaded.dynamicScreenSpaceError = false;
    if ("foveatedScreenSpaceError" in loaded) loaded.foveatedScreenSpaceError = false;
    loaded.tileFailed.addEventListener(function (failure) {
      failedTiles.push(String((failure && failure.message) || "a tile failed"));
    });
    useOrthographicScreenSpaceError(loaded);
    viewer.scene.primitives.add(loaded);
    tileset = loaded;
    tilesetAsset = config.asset;
    return { asset: tilesetAsset };
  };

  /* One cell. Everything a job sets is set again by the next one: the camera and the light. */
  window.renderView = async function renderView(view) {
    if (!viewer || !tileset) throw new Error("the page is not set up");
    failedTiles = [];
    const scene = viewer.scene;
    scene.light = new Cesium.DirectionalLight({
      direction: cartesian(view.light.direction),
      intensity: view.light.intensity,
    });
    applyCamera(view);
    const tiles = await waitForTiles();
    applyCamera(view);
    for (let frame = 0; frame < 3; frame += 1) scene.render();
    if (contextLost) throw new Error("webgl context lost");
    return {
      png: viewer.canvas.toDataURL("image/png"),
      width: viewer.canvas.width,
      height: viewer.canvas.height,
      tiles: tiles,
      heights: surfaceHeights(),
      cesium: Cesium.VERSION,
      heading: Cesium.Math.toDegrees(viewer.camera.heading),
      pitch: Cesium.Math.toDegrees(viewer.camera.pitch),
      orthographic: viewer.camera.frustum instanceof Cesium.OrthographicOffCenterFrustum,
    };
  };

  /* What render.mjs watches to decide when the page has grown too big to keep. */
  window.pageState = function pageState() {
    return {
      heap: (performance.memory && performance.memory.usedJSHeapSize) || 0,
      tilesetBytes: tileset ? tileset.totalMemoryUsageInBytes : 0,
      contextLost: contextLost,
    };
  };
})();
