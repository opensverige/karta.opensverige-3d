# Prompt till ChatGPT: lösa figurer i pixelkartans stil

Bifoga `stilreferens-a.png` (ligger i samma mapp: Gamla stan och Skeppsbron ur kartan i full
skärpa) till varje bild du ber om. Klistra in prompten nedan och byt bara ut raden under
**OBJECT**. En figur per bild. Be om "transparent background, PNG, 1024 × 1024".

Spara svaren i den här mappen som `ballong-1.png`, `ballong-2.png`, `ballong-3.png`,
`flygplan.png` och `vasa.png`, så klipper jag ut dem och lägger in dem i kartan.

## Prompten

```
Use the attached image only as the style reference. Draw ONE single object in exactly the
same style, as a game sprite to be placed on top of that map.

STYLE (must match the reference exactly):
- Stylized isometric city-builder map illustration, like a modern SimCity-style aerial map.
- Flat solid colors with soft, simple shading. Filled shapes only.
- NO dark outlines, NO ink lines, NO contour lines, NO line art.
- Not photorealistic. Not chunky 8-bit pixel art, no visible square pixels, no voxels.
- Same palette family as the reference: slate-blue and warm ochre, brick orange-red,
  copper green, clean off-white, deep teal-blue. Saturated but soft daylight.
- Same level of detail as the small boats and cars in the reference: few, clear shapes
  that still read when the sprite is shown only 40 to 120 pixels large.

CAMERA (must match the reference exactly):
- Aerial view from the south, looking north, tilted 45 degrees down.
- Orthographic projection: no perspective, no vanishing point, parallel lines stay parallel.
- North is up in the image. East is to the right.

LIGHT:
- Sun from the east (from the right). Surfaces facing right are lit, surfaces facing left
  are in soft shade. Tops are brightest.
- Do NOT draw any shadow on the ground or on water. No ground, no water, no sky, no clouds.

OUTPUT:
- Only the object, centered, filling about 70 percent of a square 1024 x 1024 image.
- Fully transparent background (PNG with alpha). Clean edge, no glow, no halo, no frame.
- No text, no letters, no logos, no watermark.

OBJECT:
<byt ut den här raden mot en av raderna nedan>
```

## Raderna att sätta in under OBJECT

**Ballong 1**

```
A hot-air balloon seen from this camera: a round envelope with vertical gores alternating
red and yellow, a white band around the middle, a small dark skirt at the mouth, thin ropes
and a brown wicker basket hanging below. Upright, floating in the air.
```

**Ballong 2**

```
A hot-air balloon seen from this camera: a round envelope with vertical gores alternating
deep blue and off-white, a yellow band around the middle, thin ropes and a brown wicker
basket hanging below. Upright, floating in the air.
```

**Ballong 3**

```
A hot-air balloon seen from this camera: a round envelope with vertical gores alternating
cream white and orange-red, a black band around the middle, thin ropes and a brown wicker
basket hanging below. Upright, floating in the air.
```

**Flygplan**

```
A small single-engine high-wing propeller plane (like a classic bush plane), white with red
wing tips, a red tail fin and a red stripe along the body. It is flying level, due WEST: the
nose points exactly to the left of the image and the tail to the right, the wings span
straight up and down in the image. Seen from this camera, so we see the top of the wing and
the side of the body that faces south. Nothing towed behind it.
```

**Vasa (påskägget)**

```
The Swedish 17th-century warship Vasa under sail: dark oak hull with red upper works and a
tall gilded stern castle, three masts with cream square sails set, a blue flag with a yellow
cross at the top of the main mast. She is sailing due EAST: the bow points exactly to the
right of the image and the stern to the left. Seen from this camera, so we see the deck from
above and the starboard side of the hull. The hull is cut off flat at the waterline (no
water drawn).
```

## Varför bara de här

En figur som alltid pekar åt samma håll (ballongen, planet som flyger västerut, Vasa på sin
sträcka) klarar sig med en enda bild. Bilar, bussar, tåg och båtar svänger åt alla håll och
skulle behöva 16 bilder var som stämmer med varandra i vinkel och storlek, och det håller
bildmodellerna inte ihop. De ritas därför i kod, i tre led, med kartbildens ljus.
