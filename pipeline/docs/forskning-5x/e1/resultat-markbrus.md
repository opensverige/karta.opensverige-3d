# Bruset fast i marken, provat på strand, vatten, skog och villor

Prov morgonen 12 november 2026 på den lokala RTX 5070. Inget hyrdes. Inget i kartan, ritskripten eller blandningen ändrades.

## Svar

**Ja, det håller utanför tät stad.** På alla fyra marktyper blir skarvarna nästan lika skarpa som fönstrens mitt, och ingenting jag mätte eller tittade på blev sämre. Jag rekommenderar att rita om båda kartorna så. Det som återstår att göra först står under "Inför en omritning".

Provet är 61 fönster på fyra dukar om 4 × 4 fönster ur norr-upp-kartan, på kartans eget rutnät. Varje nytt fönster jämförs med kartans fönster på exakt samma mark. Båda versionerna är blandade med kartans egen kod, vattenfyllningen inräknad.

| | Hamn, Djurgården | Brygga, öar öster om Nacka | Skog, Nackareservatet | Villor, Bromma |
|---|---|---|---|---|
| Fönster ritade | 15 | 14 | 16 | 16 |
| Kantenergi där två fönster möts, idag → nytt | 0,82 → 0,97 | 0,82 → 0,97 | 0,82 → 0,98 | 0,85 → 0,97 |
| Kantenergi där fyra fönster möts | 0,67 → 0,96 | 0,66 → 0,95 | 0,69 → 0,97 | 0,74 → 0,96 |
| Två fönster skiljer på samma mark, nivåer av 255 | 31 → 12 | 35 → 13 | 35 → 11 | 29 → 11 |
| Kantkorrelation mot färgbilden, medel per fönster | 0,53 → 0,57 | 0,59 → 0,64 | 0,41 → 0,43 | 0,67 → 0,67 |
| Fönster med påhittade celler över 2 % | 1 → 0 | 1 → 0 | 0 → 0 | 0 → 0 |
| Fönster med tappade celler över 2 % | 1 → 0 | 0 → 0 | 0 → 0 | 0 → 0 |
| Yta där fyllningen byter sida | 300 m² | 853 m² | inget vatten | inget vatten |

Kantenergin är mätt på land, mot fönstrens egen kantenergi på samma mark (1,00 = lika skarpt som mitt i ett fönster). E1 gav 0,96 och 0,95 i tät stad.

## Bilder

Kartan idag bredvid bruset fast i marken, hela duken i halv storlek:

- `markbrus/oversikt-hamn.jpg`, `markbrus/oversikt-brygga.jpg`, `markbrus/oversikt-skog.jpg`, `markbrus/oversikt-villor.jpg`
- samma i full storlek: `markbrus/par-full-<duk>.jpg`

Urklipp i dubbel storlek där fyra och två fönster möts, med färgbilden bredvid:

![Skarvar i skogen](markbrus/skarvar-skog.jpg)

- `markbrus/skarvar-hamn.jpg`, `markbrus/skarvar-brygga.jpg`, `markbrus/skarvar-villor.jpg`

Stränder, med en fjärde ruta som visar var fyllningen ändras:

- `markbrus/strand-hamn.jpg`, `markbrus/strand-brygga.jpg`

## Vad som blir bättre

- **Skogen.** Idag är trädkronorna utsmetade där fönster möts, värst där fyra möts (0,66 till 0,69). Med bruset fast i marken är de skarpa överallt.
- **Småbåtshamnen.** Där fyra fönster möts över bryggorna har kartan idag dubbla båtar och bryggor som spöken. De är borta. Se andra raden i `markbrus/skarvar-hamn.jpg`.
- **Villorna** ändras minst. Hus och vägar styrs av färgbilden och var redan ganska lika mellan fönstren.
- Den blandade bilden får 4 till 12 % mer kantenergi än kartan har idag på samma mark.

## Vad som inte blir sämre

- **Skärpan beror inte på hur bruset är förskjutet.** Ett fönster får bruset förskjutet 0, 16, 32 eller 48 celler åt varje håll, 16 varianter. Mot kartans fönster på samma mark har de nya fönstren 1,01 av kantenergin i medel. Varianterna ligger mellan 0,95 och 1,04, och den spridningen (0,029) är inte större än slumpen ger med fyra fönster per variant (0,034). Enskilda fönster ligger mellan 0,85 och 1,15.
- **Fönstren med oförändrat brus blev kartans fönster.** Vart sextonde fönster får samma brus som idag. De fyra i provet skiljer sig 0 till 1,7 nivåer av 255 från kartans. Det visar att förankringen är rätt.
- **Ton och ljushet** per fönster följer inte heller förskjutningen (2,3 nivåer mellan varianterna, slumpen ger 2,3). Enskilda fönster kan få en annan ton än idag: en torr äng på bryggduken är gulgrön i kartan och brun i det nya fönstret, som i färgbilden.
- **Påhittat och tappat.** Kartan idag har tappat en hel brygga i hamnen. Det nya fönstret ritar den. Ett nytt fönster ritar en gräsmatta slät där kartans har ränder. Det påhittade ligger i båda fallen på vatten som fyllningen ändå täcker. Det är för få fall för att säga att det ena är bättre än det andra.

## Vattnet

Fyllningens kant flyttar sig, men lite och bara där fyllningen ändå frågar modellen.

- Hamnen: 300 m² byter sida (0,06 % av duken), 12 % av den tveksamma zonen. Bryggan: 853 m² (0,17 %), 15 %.
- Fyllningen kommer på något mer yta än den försvinner (hamn 185 mot 116 m², brygga 553 mot 300 m²).
- Ingen pixel utanför den tveksamma zonen ändras. Öppet vatten och land långt från vattnet är som idag.
- Jag har tittat på de åtta ställen där mest ändras, bryggan vid 141 312, 59 000 inräknad. Båda versionerna ser rimliga ut. Vid bryggan fylls det ljusa grunda vattnet närmast sjöboden i; inget land försvinner.
- Fönstren som planen lämnar som vatten, och fönster som mest är vatten och därför väger lätt, fungerar som idag.

## Upprepningen

E1 hittade en svag upprepning var 1024:e px i tät stad (0,06 till 0,07). Bland träd är den stark: 0,36 till 0,38 på de tre dukarna med skog. **Men kartan har redan samma sak idag**, var 768:e px, eftersom varje fönster börjar från samma brus: 0,33 till 0,35 på samma dukar.

| Korrelation i fina detaljer, före fyllning | Kartan idag, 768 px bort | Bruset fast i marken, 1024 px bort |
|---|---|---|
| Träd och gräs, skogsduken | 0,34 | 0,38 |
| Träd och gräs, villaduken | 0,24 | 0,28 |
| Hus och vägar, villaduken | 0,09 | 0,10 |
| Vatten, före fyllning | 0,00 till 0,06 | 0,02 till 0,04 |
| På land, alla andra avstånd | 0,01 till 0,02 | 0,01 till 0,02 |

- Upprepningen sitter i fina detaljer. Delad i tre skalor är den upprepade delen lika stor i båda versionerna: 9 till 19 nivåer under 9 px, 6 till 11 nivåer mellan 9 och 65 px, 0 till 3 nivåer mellan 65 och 257 px (det sista går inte att skilja från noll).
- Jag ser inget rutnät eller väv i någon duk i kvarts eller åttondels storlek: `markbrus/monster-skog.jpg` och de tre andra.
- Fyra ställen en period isär ser inte ut som kopior av varandra, i någon av versionerna: `markbrus/upprepning-skog.jpg`.

Perioden byts alltså från 768 till 1024 px. Mängden är densamma, en tiondel mer i skog.

## Inför en omritning

Inget av det här är gjort:

1. **Ändringen i ritskripten.** `run_block.py` och `run_fix.py` ska välja brus efter fönstrets plats. Jag räknar platsen från hörnet på den bildruta som fönsterrutnätet självt räknas från (i norr-upp-kartan ruta 0,-1, idag kartpunkt 69 632, 34 816). Det hörnet flyttar sig inte när kartan växer, så ett fönster behåller sitt brus. Koden finns i `markbrus/ground_draw.py` och är några rader.
2. **Alla fönster blir nya bilder**, utom vart sextonde. Kända fel flyttar på sig: det som lagats i lagningsrundor ritas om, och nya fel dyker upp på andra ställen. Omritningen behöver samma kontroll som första gången (mätning per fönster, en lagningsrunda).
3. **Lagningsfönster måste få samma brus som platsen har**, annars blir just de skarvarna mjuka igen.
4. **Kostnad:** 16 023 fönster, eller cirka 15 000 om de med oförändrat brus behålls. Tiden per fönster är som idag (23,0 s på RTX 5070). Cirka 24 dollar på hyrda kort enligt samma uppskattning som i E1.

Ett rimligt första steg är en region på hyrt kort: kontrollera att fönstren med oförändrat brus blir som dagens, och titta på resten, innan allt ritas om.

## Inte kontrollerat

- 61 fönster av 16 023, alla i norr-upp-kartan. Kartan i första riktningen är inte provad.
- Ingen duk med kajer i innerstan, broar, järnväg, industri, sjöar på egen höjd eller stora åkrar.
- Ändringen i `run_block.py` och `run_fix.py` är inte skriven, och hyrda kort är inte provade.
- Bilderna är granskade som urklipp på 18 skarvställen och 8 strandställen, och hela dukarna i kvarts och åttondels storlek. Inte hela dukarna i full storlek.
- Indelningen i "träd och gräs" och "hus och vägar" är grov: skuggorna mellan trädkronor hamnar i den andra gruppen.
- Påhittat och tappat: två fönster över 2 % idag mot inget med nya bruset är för få för en slutsats.
- En äng ritas med rader som en åker i nya versionen, där dagens karta är slät för att fyra fönster smetats ihop (`markbrus/skarvar-brygga.jpg`, första raden). Så ritar ett ensamt fönster ängen redan idag. Om det är bättre är en smaksak.

## På vägen

- Vattenfyllningens eget mönster upprepas var 1024:e px (`water_texture` i `blend_map.py`). Det gäller kartan idag och har inget med bruset att göra. Det är ± 2,5 nivåer och syns inte.
- Den ljusa rektangeln i vattnet vid småbåtshamnen, där fyllningen möter modellens eget vatten, finns i båda versionerna.

## Filer

Allt ligger i `docs/forskning-5x/e1/markbrus/`.

- Skript: `ground_lib.py` (dukarna, brusets förankring, blandningen), `ground_draw.py` (ritningen), `ground_blend.py`, `ground_measure.py`, `ground_repeat.py`, `ground_sheets.py`.
- Tal: `matning-markbrus.json`, `upprepning-band.json`.
- Fönster, blandningar och loggar: `data/` (cirka 890 MB, kan tas bort när talen är godkända).

`ground_blend.py check` blandar en kartbit med kartans egen `blend_chunk()` och med provets blandning. De 256 rutorna blir lika byte för byte.
