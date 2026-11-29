# Render, första rutan

En ortografisk kamera, heading 45° och pitch −45°, för en enda Gamla Stan-ruta.

Rutan ligger i `renderer/test_area/gamla-stan.json`: cirka 1332 × 1081 m, 1,44 km². Färgpasset är 7234×5386 px, 0,250 m/pixel. Höjdpasset använder samma pixlar. Grått 0 är −10 m och grått 255 är 160 m över ellipsoiden.

Kör:

```
node --experimental-strip-types --experimental-detect-module renderer/render-tile.ts --offline
```

Utan token ritas en lokal markplatta och några kvarter, så att båda passen går att kontrollera. Med `CESIUM_ION_TOKEN` laddas Google Photorealistic 3D Tiles, Ion-tillgång 2275207, med screen-space error 1. Varningen om att `package.json` saknar `"type": "module"` är väntad. Den filen rörs inte här.

Kontroll 2026-11-09: kommandot avslutades med kod 0 på den här datorn. Markproben blev −1,3 m och takproben 58,7 m mot väntade 0 m och 60 m. Uppmätt kameravinkel var 45,0° / −45,0°.
