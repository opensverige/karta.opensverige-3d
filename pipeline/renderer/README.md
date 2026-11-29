# Renderer

Headless-render för en Gamla Stan-ruta. Kameran är ortografisk, tilt 45° och azimut 45°, med målupplösning 0,25 m/pixel. Skriptet skriver ett färgpass och ett höjdpass.

Rutan ligger i `test_area/gamla-stan.json` (ungefär 59,322–59,328 N, 18,063–18,078 E).

## Körning

I repots rot:

```
node --experimental-strip-types --experimental-detect-module renderer/render-tile.ts
```

## Token

`CESIUM_ION_TOKEN` behövs för fotorealistiska 3D-tiles. Den finns inte i koden. Utan token hämtar skriptet byggnadsytor från OpenStreetMap för rutan och extruderar dem, sedan skrivs samma två pass.

Sätt variabeln i samma terminal och kör kommandot igen:

```
$env:CESIUM_ION_TOKEN = "din-cesium-ion-token"
node --experimental-strip-types --experimental-detect-module renderer/render-tile.ts
```

Passen skrivs till `renderer/output/gamla-stan-color.png` och `renderer/output/gamla-stan-height.png`.
