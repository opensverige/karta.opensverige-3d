# Södermalm på hyrd GPU

Lokala 5070 väntar till 00:30 och fortsätter bara Gamla Stan från `diffusion/out/gamla-stan-tiles-full.png.ckpt`. Det här jobbet rör inte den checkpointen.

## Vad som ska upp på den hyrda maskinen

- `diffusion/run_md_district.py`
- `renderer/output/sodermalm-color.png` (färgpasset från Google 3D-tiles). Filen som låg lokalt 17:11 var 68 KB. Gamla Stan-passet är 44 MB. 68 KB är inte ett användbart underlag. Rendera om färgpasset på den hyrda GPU:n, eller lokalt efter 00:30, innan omritningen startar.
- Qwen-Image-2.1-Turbo-4bit och LoRA `handful/mndf-pixel-qwen-image-2.1`

Skriptet vägrar `gamla-stan` som argument.

## Färgpass först

Samma kommando som det fungerande Gamla Stan-färgpasset, med `--district sodermalm`. Från projektroten. `renderer/render-tile.ts` läser kameran i `renderer/camera-config.ts` (syd 59.314, nord 59.320, väst 18.058, öst 18.073, heading 45, pitch -45, 0.25 m/pixel) och `renderer/page/main.js` behåller den smala perspektivfrustum när ortoläget är tomt (`keepPerspective`). Behöver Chrome, Cesium och `CESIUM_ION_TOKEN` på den hyrda maskinen.

Do not run it on the local RTX 5070 before 00:30.

```
node --experimental-strip-types --experimental-detect-module renderer/render-tile.ts --district sodermalm
```

Skriver `renderer/output/sodermalm-color.png` och `renderer/output/sodermalm-height.png`. Färdig färgfil ska vara tiotals megabyte, i samma storleksordning som Gamla Stan (44 MB), inte 68 KB.

## Körning

Sätt `SIMCITY_ROOT` till projektroten på den hyrda maskinen. Sätt `SIMCITY_DOWNLOAD=1` om modellen inte redan ligger där. Sätt `SIMCITY_MODEL` om snapshot-sökvägen skiljer sig.

```
python diffusion/run_md_district.py sodermalm
```

Utdata blir `diffusion/out/sodermalm-tiles-full.png`. Checkpoint var fjärde fönster: `sodermalm-tiles-full.png.ckpt`. Samma kommando fortsätter efter avbrott.

Norrmalm är samma kommando med `norrmalm` när `renderer/output/norrmalm-color.png` finns.
