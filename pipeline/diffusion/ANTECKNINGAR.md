# Första omritningen (en tile)

En kvadratisk tile på 1024 px. Inte hela staden, ingen tile-pyramid.

- Fönster: 768 px (tillåtet på RTX 5070 12 GB: 768–1024)
- Överlapp: 128 px (tillåtet: 128–256)
- Prompt: `Redraw this aerial view as detailed isometric pixel art.`
- Denoiser: lokal dummy som står in för Qwen-Image. Vikter laddas inte ner.
- Style LoRA: `style-lora/placeholder.py`. Ingen viktfil, inget trigger-ord.
- Färg- och höjdpass: hooks finns. Utan Cesium-pass byggs en dummy-flygbild i `diffusion/`.

```
python diffusion/multidiffusion.py
python diffusion/multidiffusion.py --check
python diffusion/multidiffusion.py --color pass.png --height hojd.png
```

`--check` provar fönsterplanen och att överlapp medelvärdesbildas. Standardkörningen skriver

- `diffusion/out/dummy-flygbild-1024.png`
- `diffusion/out/forsta-omritning-1024.png`
