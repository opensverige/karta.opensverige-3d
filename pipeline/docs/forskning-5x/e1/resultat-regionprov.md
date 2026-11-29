# Bruset i ritskripten, och en provregion per riktning

Prov förmiddagen 12 november 2026 på den lokala RTX 5070. Inget hyrdes. Inget i kartornas mappar, bildrutor, tiles eller visaren ändrades.

## Svar

**Alternativet finns nu i båda ritskripten, avstängt som standard, och det håller på en hel region i båda riktningarna.** Skarvarna blir skarpa på kaj, bro, räls, industri och fält, precis som på de fyra små dukarna. Det som inte blir bättre är antalet fönster där modellen ritar fel: felen flyttar till andra fönster, ungefär lika många som förut.

**Min rekommendation: ja, rita om båda kartorna, men till egna mappar bredvid dagens.** Vad som saknas innan dess står under "Inför en omritning". Inget är startat.

| | Norr upp: innerstaden, 124 fönster | Första riktningen: Västberga, 140 fönster |
|---|---|---|
| Kantenergi där två fönster möts, idag → nytt | 0,83 → 0,96 | 0,84 → 0,96 |
| Kantenergi där fyra fönster möts | 0,70 → 0,93 | 0,72 → 0,93 |
| Två fönster skiljer på samma mark, av 255 | 31 → 13 | 28 → 13 |
| Kantkorrelation mot färgbilden, medel per fönster | 0,67 → 0,67 | 0,71 → 0,72 |
| Påhittat grönt i den blandade bilden, px | 164 600 → 121 200 | 252 900 → 215 700 |
| Yta där fyllningen byter sida | 3 689 m² (0,08 %) | 3 254 m² (0,07 %) |
| Fönster där det nya är tydligt sämre, för ögat | 2 ställen | 3 ställen |

Kantenergin är mätt på land, mot fönstrens egen kantenergi på samma mark (1,00 = lika skarpt som mitt i ett fönster).

## Del 1: alternativet i ritskripten

`diffusion/run_block.py` och `diffusion/run_fix.py` har fått `--ground-noise` (eller `SIMCITY_GROUND_NOISE=1` i miljön). Skripten som de var ligger i `regionprov/before/`.

- **Avstängt gör skripten exakt som förut.** Två fönster ritade med filen som den var och som den är gav samma bild, pixel för pixel, i båda skripten.
- **Påslaget ger det samma bild som förmiddagens prov**, pixel för pixel. `run_fix.py` ger ett lagningsfönster samma bild som `run_block.py` ger på samma plats.
- **Platsen stämmer för varje planerat fönster.** Jag räknade platsen i bruset för alla 16 023 fönster på två sätt: som ritskriptet gör det, och som blandningen placerar fönstret i kartan. De är lika för alla, också för de 926 innerstadsfönster som första kartan återanvänder, och för de 261 lagningsfönstren.
- **Förankringen blev enklare än jag trodde.** Brusets mönster är ett fönster brett och en bildruta är två fönster bred. Platsen blir därför densamma från vilket bildrutehörn man än räknar, och skriptet behöver inte känna till kartans rutnät.
- **Vad som antecknas:** skripten skriver bara hur de ritar i sin utskrift, som hamnar i jobbets logg. Där står nu en rad till när alternativet är på. Fönsterfilerna bär ingen märkning, så en mapp med båda sorterna går inte att skilja på filerna. Jag har inte lagt till något nytt för det.
- **`dispatch.py` är inte ändrad.** Den behöver en sak: skicka `SIMCITY_GROUND_NOISE` vidare till de hyrda korten, på raden där `SIMCITY_KV_CACHE` redan skickas. Det lokala kortet får variabeln av sig självt.

## Del 2 och 3: två provregioner

Regionerna är kopierade till `regionprov/prov-norr/` och `regionprov/prov-forsta/`, där ingen plan och ingen blandning letar. Ritade med det inlagda skriptet: 124 fönster på 45 minuter och 140 på 50 (21,6 s per fönster).

- **Norr upp, region-0-0:** Centralens spår, Riddarholmen, Strömmen med broarna, Skeppsbron, Blasieholmen, Strandvägen, Skeppsholmen och Djurgården.
- **Första riktningen, region-2-8:** Västberga industriområde med bangården, motorvägskorsning, flerfamiljshus, villor och vikar av Mälaren.

Hela regionen, kartan idag över den nya, i kvarts storlek: `regionprov/oversikt-norr.jpg`, `regionprov/oversikt-forsta.jpg`.

### Vad som blir bättre

![Skarvar i första riktningen](regionprov/skarvar-forsta-1.jpg)

- **Räls:** idag är spåren utsmetade där fönster möts. De blir skarpa.
- **Kajer och broar:** kajkanter, båtar och bropelare är skarpa i skarvarna. Se `regionprov/skarvar-norr-1.jpg` och `skarvar-norr-2.jpg`.
- **Industritak och täta kvarter:** skarpare, annars lika.
- Per marktyp, där två fönster möts: bebyggt 0,83 → 0,95 (norr upp) och 0,84 → 0,96 (första riktningen), träd och gräs 0,82 → 0,97 (norr upp).

### Vad som blir sämre

![Fönster där den nya ritningen är sämre](regionprov/nya-samre.jpg)

Fem ställen där det nya fönstret är tydligt sämre än kartans:

1. **Dammen vid Djurgårdsbrunnskanalen, Isbladskärret** (89 600, 37 120): dammen blir klarblå och vassen försvinner. I blandningen syns en mörk fyrkant där fyllningen möter modellens ljusa vatten.
2. **Kajen framför Grand Hôtel** (73 472, 36 352 och två grannar): en träddunge som inte finns.
3. **Bangården i Västberga** (74 496, 52 480): en häck över de rostiga spåren.
4. **Bergskärningen vid motorvägen** (67 584, 51 712): berget ritas som gräs. Litet fel.
5. **Trappavsatser i en park** (69 120, 53 248): ritas gröna i stället för gula. Litet fel.

Åt andra hållet finns lika tydliga fall där kartans fönster är sämre: en ö i Lilla Värtan där kartan hittat på en pir och större hus, och ett grustag där kartan ritat slänten som odling. Se `regionprov/kartans-samre.jpg`.

**En sak är ny:** när grannfönstren börjar från samma brus hittar de oftare på samma sak. Träddungen vid Grand Hôtel ritades av tre av fyra fönster. Idag späds ett påhitt ut av grannarna till en svag skugga; nu syns det fullt. Totalt är det ändå mindre påhittat grönt i den nya blandade bilden än i dagens.

### Kontroll: beror felen på bruset eller på avkodningen?

Kartans fönster i första riktningens region ritades 10 november, innan skriptet fick avkodning i ett stycke och KV-cache. Jag ritade därför 16 fönster över bangården en gång till med dagens skript och alternativet av.

| 16 fönster, 24 par | Kartans fönster | Dagens skript, alternativet av | Alternativet på |
|---|---|---|---|
| Skärpa i skarven (softnessMid) | 0,83 | 0,83 | 0,94 |
| Två fönster skiljer på samma mark | 29 | 29 | 15 |
| Påhittat grönt, px | 51 800 | 64 800 | 60 700 |

- Avkodningen ändrar bilden 9,9 nivåer av 255 men inte skarvarna.
- Bruset står för hela vinsten i skarvarna.
- Häcken på bangården finns bara med alternativet på. Den kommer av bruset. Men mängden påhittat grönt är ungefär lika stor i alla tre.

### Vattnet

- Fyllningens kant flyttar sig på 0,08 % och 0,07 % av regionen, och bara där fyllningen ändå frågar modellen.
- Vid kajer och bryggor: 8 % och 14 % av den tveksamma zonen byter sida. Vid gröna stränder: 10 % och 11 %.
- På de åtta ställen jag tittade på är ingen version tydligt sämre. På ett ställe i första riktningen försvinner en vattenfläck som kartan har i en trädgård. Se `regionprov/strand-norr-1.jpg` och `strand-forsta-1.jpg`.

### Övrigt som mättes

- **Fönstren med oförändrat brus:** de åtta i norr-upp-regionen skiljer sig 0,7 till 2,0 nivåer från kartans. I första riktningen 8,1 till 10,7, vilket är avkodningen (kontrollens fönster med oförändrat brus är samma bild som det nya, 0,0).
- **Skärpa per brusförskjutning:** de nya fönstren har 0,99 och 0,98 av kartans kantenergi. Ingen förskjutning är mjuk i både regionerna och på de fyra dukarna.
- **Upprepningen** är som i förra provet: lika stor som dagens, med 1024 px mellanrum i stället för 768.
- **Bangården har de svagaste skarvarna:** 0,94 mot 0,96 i övrigt. Spår är många tunna linjer som fönstren ritar lite olika även med samma brus.

## Inför en omritning

Det här finns inte än:

1. **Dispatchern.** En variabel ska skickas vidare till de hyrda korten (se ovan). Den tillhör ritsessionen och jag har inte rört den. Inget hyrt kort har kört det nya skriptet.
2. **Vart de nya fönstren ska.** Dispatchern ritar bara fönster som saknas, och blandningen läser kartans egna mappar. En omritning behöver därför antingen nya kartmappar med kopior av planerna, eller att dagens fönster flyttas undan. Innerstadsfönstren i första kartan ligger i `diffusion/blocks/innerstad/` och pekas ut med namn i `mapgrid.py`.
3. **En granskningsrunda.** Räkna med två till tre tydligt sämre fönster per region, alltså några hundra av 16 000, och ungefär lika många som blir bättre. Dagens kartor är granskade; de nya är det inte.
4. **Ett sätt att rita om ett enstaka fönster.** Samma brus ger samma bild igen, precis som samma frö gör idag. Ett fönster som ska lagas behöver alltså ett annat brus, och får då mjuka skarvar mot grannarna som idag. Det verktyget finns inte.
5. **Lagning efter nya bildrutor** fungerar: `run_fix.py --ground-noise` ger platsens brus.

**Antal och kostnad:** 16 023 fönster. Vart sextonde får samma brus som idag: 1 051 fönster. Av dem är 669 ritade med dagens avkodning och kan behållas, så 15 354 ritas om. Det är cirka 50 korttimmar med 11,6 s per fönster som de hyrda korten gav 11 november, och cirka 23 dollar enligt samma uppskattning som förut (0,0015 dollar per fönster). Därtill kommer att blanda båda kartorna igen, en halvtimme var.

Första kartan får på köpet samma avkodning överallt. Idag är 5 746 av dess 7 991 fönster ritade med den gamla.

## Inte kontrollerat

- Två regioner av cirka 200. Ingen sjö på egen höjd och inga stora åkrar fanns med.
- Hela regionerna är inte granskade i full storlek. Jag har tittat på 16 skarvställen, 8 strandställen, de 17 fönster måtten pekade ut som möjligt sämre, 6 av de 15 som pekades ut åt andra hållet, och 12 av de 25 fönster där det nya har mer påhittat grönt.
- Måttet för påhittat grönt är mitt eget och grovt: skuggade träd i färgbilden räknas ibland som påhittade.
- Kontrollen är 16 fönster på ett ställe.
- `run_fix.py` är provad på två fönster, inte på en riktig lagning.
- Hyrda kort, dispatchern och `apply_fix.py` är inte provade med alternativet.

## Filer

Allt ligger i `docs/forskning-5x/e1/regionprov/`.

- Skripten som de var: `before/`. De testade kopiorna: `build/`. Provet av alternativet: `optiontest/` med `compare.txt`.
- Tal: `matning-regionprov.json`, `pahittat-gront.json`, `kontroll-forsta.json`.
- Bilder: `oversikt-*.jpg`, `skarvar-*.jpg`, `strand-*.jpg`, `nya-samre.jpg`, `kartans-samre.jpg`, `kandidater-*.jpg` (alla utpekade fönster i full storlek), `motsatt-*.jpg`, `pahittat-gront-*.jpg`.
- Skript: `region_lib.py`, `region_places.py`, `region_blend.py`, `region_measure.py`, `region_green.py`, `region_control.py`, `region_sheets.py`, `region_worse.py`, `region_four.py`.
- Fönster och blandningar: `prov-norr/`, `prov-forsta/`, `prov-forsta-kontroll/` (3,1 GB med allt, kan tas bort när talen är godkända).
