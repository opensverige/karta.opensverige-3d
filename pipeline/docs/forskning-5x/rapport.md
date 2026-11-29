# Vad krävs för en 5× bättre pixelkarta?

Undersökning 11 november 2026. Underlag: körloggen, alla 5 278 ritade fönster med sina färgbilder, tre provkörningar på den lokala RTX 5070, och sex andra projekts beskrivningar (tiny.london, Pixel Singapore, SF/Apple, Isometric SF, Tiny València, Marcelos LoRA-logg). Inget hyrdes och inget i kartan ändrades.

## Kort svar

Det finns ingen enskild ratt som ger 5×. Det finns fyra mätbara axlar, och på var och en finns en känd orsak:

| Axel | Idag (uppmätt) | Rimligt mål | Vad som ger det |
|---|---|---|---|
| Yta som är en övertoning mellan två–fyra oberoende ritade bilder | 55,6 % av kartan | 0 % | Gemensam latent för hela duken (E1) |
| Hur ritad bilden är (andel plana ytor på land, median) | 0,12 | 0,35 eller mer | Egen LoRA tränad på Turbo-modellen (E3) |
| Granskad andel av kartan | under 1 % (åtta urklipp i full storlek) | 100 % maskinellt | Kontroll mot facit (E2) |
| Tid per fönster på RTX 5070 | 34 s | 7 s | KV-cache (24 s, klart att slå på) och en mindre elevmodell (E5) |

Kostnaden är inte problemet. Hela kommunen kostade 10,46 dollar.

Det som ingen av de andra har gjort, och där en verklig förändring av metoden finns, är att låta modellen utgå från facit i stället för att gissa från ett foto: geometri, höjd och markslag från öppna svenska data (E6).

## Vad mätningarna visar

### 1. Över hälften av kartan är mjukad av sammanfogningen

Fönstren är 1024 px på 768 px steg och bara de mittersta 512 px har full vikt. Då är 44,4 % av ytan en övertoning mellan två fönster och 11,1 % mellan fyra.

De två bilderna är inte lika. I 600 slumpade fönsterpar skiljer sig samma mark i snitt 28 av 255 nivåer per pixel. När två så olika bilder tonas ihop tappas kanter: kantskärpan är 0,84 i mitten av övertoningen (0,75 där fyra möts, enligt körloggen).

Fönstren i sig är inte sämre mot kanten (0,98 av mitten). Förlusten kommer alltså helt från blandningen, inte från modellen.

### 2. Stilen är en ommålning, inte en omritning

tiny.london sorterar bort lärarbilder som behåller fotots textur genom att mäta hur stor andel av pixlarna som ligger i plana ytor. Samma mått på era data (3×3 pixlar, högst 8 nivåers spann):

| Bild | Plan andel |
|---|---|
| Google-rendern, land | 0,05 |
| Er karta, land (median av 4 239 fönster) | 0,12 |
| tiny.londons publicerade karta, fyra landurklipp | 0,22 till 0,45 |
| tiny.london-LoRA:n på tre Stockholmsfönster | 0,28 / 0,35 / 0,54 |

tiny.london-urklippen är mätta på sidans WebP-bilder, så jämförelsen är ungefärlig.

Provet med tiny.london-LoRA:n är det viktigaste enskilda resultatet. Samma modell, samma kort, samma tid, bara en annan LoRA med sitt eget recept (2 px röd ram, dess egen prompt, inget brus):

![Google-render, er karta, tiny.london-LoRA](lora-jamforelse-skog-vag.jpg)

![Bebyggelse](lora-jamforelse-bebyggelse.jpg)

![Strand](lora-jamforelse-strand.jpg)

Vänster är rendern, mitten det som ligger i kartan, höger tiny.london-LoRA:n.

- Den följer rendern bättre: kantkorrelation 0,83 / 0,78 / 0,69 mot 0,69 / 0,70 / 0,53.
- Den behåller färgerna. Er nuvarande LoRA höjer den gröna kanalen med över 30 nivåer och gör berghällar till gräsmattor.
- Den ritar konturer och plana ytor i stället för glansiga trädkronor.

Den är tränad på London, har Londons grå palett och får inte användas kommersiellt, så den är inte förslaget. Den visar mekanismen: utseendet bestäms av träningsparen, och en LoRA tränad på Turbo-modellen (den ni kör) beter sig bättre än en som tränats på basmodellen med 30° kamera och brasilianska tak.

Testerna av samma LoRA den 9 november säger ingenting. De kördes med 75 % brus inblandat och en prompt utan stiltaggen, och gav brus.

### 3. Det finns fel i den publicerade kartan som stickproven missade

En enkel kontroll över alla fönster (detalj i omritningen där rendern är slät) tog cirka 10 minuter på processorn och flaggade 36 fönster. Jag tittade på fyra av dem. Alla fyra hade påhittat innehåll; tre syns i den publicerade kartan och ett täcks av vattenfyllningen.

![Oladdad tile i innerstan](fel-oladdad-tile-innerstad.jpg)

- **Oladdade Google-tiles.** Renderns kontroll släppte igenom bilder där tiles aldrig laddade i full detalj. Modellen hittade på innehåll där. Två kluster om åtta–nio fönster i nordväst nära 59,391 N 17,954 E och 59,418 N 17,901 E, och ett vid vattnet nära 59,323 N 18,155 E. Rättat samma dag, se körloggen.
- **Ett kvarter som Google har suddat.** Fyra fönster i innerstan nära 59,330 N 18,039 E visar en påhittad stenlagd park (bilden ovan). Det är inget laddningsfel: rutan har raka kanter och blir identisk vid omrendering. Den är inte åtgärdad.
- **Sjöar som blir skog.** Fönster som planerades med fel vattennivå ritades som land. Det mesta täcks av vattenfyllningen. Strandzonen på 24 m fylls inte, och den har jag inte kontrollerat i de färdiga tilesen.

Hela listan med kartkoordinater: `flaggade-fonster.json`. Ortsangivelserna är uppskattade från koordinaterna.

### 4. Två gratis vinster i den nuvarande koden

- **KV-cache.** `run_block.py` kör med `use_kv_cache=False`. Med cachen på går ett fönster från 34,3 till 23,6 s på RTX 5070. Bilden är densamma (skillnad 1,2 av 255, mindre än mellan två körningar).
- **Uppdelad avkodning.** Kartan avkodades med `enable_tiling()`. Det ger inte bara ett svagt rutnät: bilden skiljer sig 9,4 av 255 i snitt från en avkodning i ett stycke, och konturerna blir mjukare. `SIMCITY_VAE_TILING=0` ryms på kortet (9,3 GB).

![Uppdelad mot hel avkodning, 3× förstoring](avkodning-uppdelad-mot-hel.jpg)

Av de 34 sekunderna är 30 själva brusreduceringen. Textkodning, VAE och modellflytt är tillsammans 4 s, så det finns inget mer att hämta där.

### 5. Tile-formatet

JPEG kvalitet 90 tar bort 40 % av de plana pixlarna. WebP kvalitet 90 är 35 % mindre. Ett palettfilter på 48 färger (som Tiny BH) gör inte bilden till pixelkonst: plan andel går från 0,07 till 0,14 med ett fel på 8 nivåer. Paletten måste komma ur modellen, inte läggas på efteråt.

## Vad de andra gör

| Projekt | Sammanfogning | Träningspar | Kontroll |
|---|---|---|---|
| tiny.london | En latent för hela duken, två förskjutna rutnät, färdiga delar låses | Cirka 2 500 bilder ritade av Gemini 3 Pro Image, 31 % bortsorterade automatiskt | Mot rendern och OpenStreetMap |
| SF (Apple-data) | Samma, plus båda rutnäten på de två sista stegen | Cirka 100 bilder från ChatGPT, 18 bortsorterade av skript | Kantmått |
| Isometric SF | Varje bild för sig, tunn övertoning och färgkorrigering | 45 bilder från Nano Banana, sedan 1 460 från den egna Qwen-läraren | Eget omdöme |
| Pixel Singapore | En latent, förskjutet rutnät | Egen LoRA, inte beskriven | – |

Tre saker är gemensamma. De som har sömlösa kartor brusreducerar hela duken som en bild. De som har en egen stil har låtit en dyr bildmodell rita några hundra bilder och tränat en billig modell på dem. Och alla matar modellen med enbart färgbilden, och får sedan laga vatten och påhittade hus i efterhand.

Isometric SF visar farten: eleven FLUX.2 klein 4B är enligt författaren nästan fyra gånger snabbare än Qwen-läraren.

## Experimenten, i ordning

| | Experiment | Kräver | Godkänt när |
|---|---|---|---|
| E0 | Slå på KV-cache och hel avkodning. Rendera om de trasiga bilderna och rita om de 36 fönstren. | Lokalt kort, några timmar | Kontrollen i E2 flaggar noll kända fel |
| E1 | Gemensam latent på en provduk om 3×3 fönster, med tiny.londons loop (den står i deras text) | Lokalt kort, 2–3 dagars arbete | Kantskärpan i de gamla övertoningszonerna är minst 0,98 av fönstermitten |
| E2 | Fast provuppsättning om cirka 24 fönster plus kontroll av hela kartan mot facit. Kontrollera färgbilderna innan de ritas. | Processor, 1–2 dagar | Varje ändring får ett tal inom 10 minuter |
| E3 | Egen LoRA. 100–300 lärarbilder med en prompt som säger hur man ritar, aldrig vad. Automatisk gallring med måtten ovan. Träning på Turbo. | Bildmodell via API, hyrt kort med minst 24 GB i cirka 2–4 timmar per körning, ditt val av utseende | Plan andel minst 0,35 och kantkorrelation minst 0,8 på provuppsättningen, inget påhittat på vattenfönstren |
| E4 | Rensa indata utan träning: måla vattnet slätt före modellen och se om påhitten försvinner. Prövat, se uppföljningen nedan | Lokalt kort, en timme | Påhittad andel noll på de flaggade vattenfönstren |
| E5 | Elevmodell: FLUX.2 klein 4B tränad på par ur E3 | Hyrt kort för träning | Högst 7 s per fönster på RTX 5070 med samma mått som E3 |
| E6 | Facit som indata, se nedan | 1–2 veckor, ansökan hos Lantmäteriet | Se nedan |

E1 har en kostnad: med en gemensam latent kan KV-cachen inte användas på 12 GB, så varje fönster tar ungefär som idag. SF-projektets knep (ett rutnät per steg, båda bara på de två sista) håller nere antalet modellanrop. E1 är kört; utfallet står under "E1, utfall natten 11–12 nov".

Tidsuppskattningarna är mina, inte uppmätta.

## E6: kartan från facit i stället för från ett foto

Alla kända fel har samma rot. Modellen får en fotogrammetribild med ingrodda skuggor, smälta träd, oladdade rutor och brusigt vatten, och ska själv förstå vad som är vad. Ni renderar redan ett höjdpass som omritningen aldrig använder.

Sverige har ovanligt bra öppna data för att vända på det. Lantmäteriets värdefulla datamängder är avgiftsfria sedan februari 2025, licens CC BY 4.0:

- Ortofoto 0,16 m med nära infrarött (centrala Stockholm flugen 31 maj 2025). Kräver godkänd ansökan.
- Laserdata 1–2 punkter per m² och markhöjdmodell 1 m. Skillnaden ger hushöjder och trädkronor.
- Byggnadsytor (kräver ansökan) och marktäcke med sjöar, skog och bebyggelse.

Stockholms stad har dessutom byggnadsblock i LOD1 som öppna data, men licensen gick inte att kontrollera (portalen låg nere).

Det ger exakta husformer, höjder och vatten för hela landet, inte bara Stockholm. Det som saknas är fasader: ortofotot ser bara tak. Fasaderna skulle modellen få rita själv utifrån form och höjd, vilket den redan gör i praktiken.

Försöket i tre steg, på en kvadratkilometer:

1. Projicera vatten- och byggnadsytor genom samma kamera som rendern (2,83 px per höjdmeter) och använd dem som facit i E2.
2. Använd dem för att rensa Google-rendern före modellen (E4 i full skala).
3. Rendera enbart öppna data (ortofoto draperat på hushöjder) och låt läraren rita från det.

Steg 3 är forskning och kan misslyckas på utseendet. Steg 1 och 2 är nyttiga oavsett.

Samma facit ger en karta som går att göra saker med: en osynlig buffert med byggnads-id gör varje hus klickbart, och när strukturen väl är ritad är årstider och natt en mycket lättare uppgift för modellen än foto till pixelkonst.

## Licenser

Det här är en läsning av publicerade villkor, gjord av en sökagent, och inte juridisk rådgivning. Kontrollera själv innan något beslut.

- Googles villkor för Maps Platform (ändrade 26 augusti 2026) säger enligt agentens citat att kunden inte får skapa innehåll baserat på Googles kartinnehåll, inte lagra det utanför tjänsten, och inte använda det för att träna eller finjustera AI-modeller. Cesium ions villkor har motsvarande förbud mot lokal lagring och AI-användning.
- Qwen-Image-2.1-Turbo ligger under Qwen Research License, som tiny.londons LoRA-kort beskriver som icke-kommersiell.

De andra projekten är publika på samma grund, så risken är en bedömning och den är din. För en sajt som heter OpenSverige är det ett skäl till att E6 är mer än ett kvalitetsspår.

## Redan motbevisat, kör inte om

- Olika brusstyrka per yta (hus 0,75, vatten och grönt 0,5): körloggen 10 november visar att brusinblandningen i sig var felet.
- Palettfilter som väg till pixelkonst: se punkt 5.
- Bildmodell som domare: tiny.london fann att de missade fotokopior, och att egna sömmått stämde med omdömena till bara 0,09–0,21.

## Osäkert

- LoRA-jämförelsen är tre fönster och ett frö.
- Måttet för plan andel är mitt, kalibrerat mot två av tiny.londons exempel (deras 0,34 och 0,55 blev 0,38 och 0,58 hos mig).
- Den gemensamma latenten är inte byggd eller provad här.
- Farten för FLUX.2 klein 4B på RTX 5070 är en uppgift från ett annat kort och en annan lärare.
- Lantmäteriets data är inte nedladdade eller provade. Laserdata över centrala Stockholm är från 2021.

## Uppföljning samma dag

**E0 är gjort.** Tre färgbilder renderades om och 30 fönster ritades om och ligger i tilesen. Flaggade fönster gick från 36 till 14. KV-cache och hel avkodning är nu standard i `run_block.py` och `dispatch.py`. Det suddade kvarteret lämnades orört enligt ditt beslut.

**E4 gav ett annat svar än väntat.** Att måla vattnet slätt före modellen botar inte fönster som är över 80 % vatten. Modellen flyttar land och hittar på lika mycket oavsett hur vattnet ser ut, och två fönster som var rätt blev fel. Felet följer hur stor del av fönstret som är vatten.

Det som fungerar ligger i blandningen, utan omritning:

1. Lägg vattenfyllningen ända in till strandlinjen med en mask i full upplösning (idag stannar den 24 m ut). Det tar bort allt som ritats på vatten i alla 13 provfönster.
2. Låt fönster som mest är vatten väga lätt där ett grannfönster täcker samma mark. I åtta av nio flaggade fönster ligger allt land i överlappen, så grannen kan stå för det.

![Google-render, dagens blandning, med fyllning till stranden, med båda ändringarna](e4/blandning-fore-och-efter.jpg)

Båda är nu inbyggda i `blend_map.py` och kartan är omblandad (`--old-water` ger det gamla beteendet). I de nya tilesen gick det som ritats på vatten i de nio flaggade ytorna från 0,049 till 0,001, och landet i kontrollytorna är oförändrat.

![Google-render, kartan före, kartan efter](e4/karta-render-fore-efter.jpg)

Skript och bilder ligger i `e4/`.

**Rättelse samma eftermiddag: fyllningen till stranden har ett fel.** Skuggad mark i vattennivå, till exempel en låg kaj under träd eller en bro, räknas som vatten och fylls. Det syntes i norr-provet över Gamla stan, där halva kajen väster om järnvägsbron blev blå och träden står i vattnet. Färg och höjd skiljer inte skuggan från vattnet i Googles bilder. Siffran 0,049 till 0,001 ovan mättes dessutom mot samma sorts mask som gör fyllningen, så den visar att fyllningen läggs där masken säger vatten, inte att masken har rätt.

![Google-render, gamla fyllningen, dagens fyllning, kandidaten](norr/kaj-fyra-versioner.jpg)

En kandidat som också kräver att renderingen är slät där (vatten är slätt, skuggad mark är det inte) behåller kajen, men lämnar en ljusare rand längs grunda stränder som dagens fyllning tar bort. På de 13 provytorna behåller den tre fjärdedelar av vinsten på de flaggade ytorna (0,049 till 0,012) och ingen på kontrollytorna (0,020 till 0,020). Ingen av de två är alltså klar. Kandidaten ligger i `norr/fine_candidate.py` och är inte inbyggd.

## Förberedelser för norr-upp-körningen, 11 nov eftermiddag

- **Kontroll av färgbilderna före ritning:** `scripts/check_shots.py`. På den gamla kartan hittar den exakt de tre oladdade bilderna från i morse och inga andra. På norr-bilderna flaggade den 16 av 1 266: tio oladdade och tre par med en smal felfärgad remsa i skarven. Bild: `renderer/output/shot-check-grid-north.jpg`.
- **Blandningen för norr-rutnätet** gjordes av den andra sessionen. Kontrollerat här: den gamla kartan blir byte för byte densamma (256 av 256 tiles), och norr-vägen fungerar på de nio provfönstren.

![Google-render och blandning, norr upp, Gamla stan](norr/gamla-stan-norr-prov.jpg)

- **KV-cachen på hyrda kort:** 11,6 s per fönster mot 15,3 s i morse (den andra sessionens mätning). 58 fönster mätta och fyra granskade här, inget ser fel ut. Inte jämfört mot samma fönster ritat lokalt.

## Vattentestet, andra omgången, 11 nov kväll

**Felet i morgonens fyllning är större än kajen vid Gamla stan.** All skuggad mark i vattennivå fylls: trädgårdar vid stranden, en skuggad strandpromenad bakom hus, stränder och klippor under skogsbryn, halva pirar. Det ligger i den första kartans tiles sedan i morse. Jag såg det inte då, för jag tittade på sju ställen och mätte mot en mask av samma sort som den som gör fyllningen.

![Google-render, modellens egen ritning, morgonens fyllning, ny](norr/vatten-fore-efter.jpg)

**Vad som skiljer skuggad mark från vatten** (mätt på 140 strandbilder och 72 uppmärkta ytor):

- Färgen gör det inte. Vattnets egen färg varierar mer mellan bilder än skillnaden mot skuggan.
- Höjden gör det inte. Googles höjd är densamma på låg kaj och vatten.
- Släthet gör det nästan: 99 % av säkert vatten är slätare än 99 % av mörkblå mark. Men vatten med näckrosor, grund över sten och vatten mellan båtar är också ojämnt, och det är mycket mer yta än den skuggade marken. Kandidaten från i eftermiddags, som bara litade på släthet, var därför sämre än morgonens test.
- En skugga behöver något som kastar den. Ojämnt vatten ute på sjön har inget högt intill sig.

**Regeln som nu är inbyggd i `blend_map.py`:**

1. Allt som klarar morgonens test och inte har något högt (minst 4 m över vattnet) inom 8 m är vatten, slätt eller inte.
2. Nära höga saker är släta pixlar vatten bara om de hänger ihop med det öppna vattnet genom släta pixlar. Skuggad gatsten är också slät, men mellan den och vattnet ligger en kant.
3. Resten kan bilderna inte avgöra. Där får modellens egen ritning bestämma: ritade den vatten läggs fyllningen in, ritade den mark står marken kvar. Modellens vatten har inget rött i sig, vilket skiljer det från allt annat den ritar.

Morgonens vinst står kvar. I sju av åtta granskade provytor finns inget dubblerat hus, ingen andra trädrad och inga träd längs bron. I en yta har en klunga påhittade träd kommit tillbaka i vattnet intill ett hus.

![Morgonens provytor: render, modellens ritning, morgonens fyllning, ny](norr/morgonens-ytor-ny-1.jpg)

Siffran för "ritat på vatten" i de nio flaggade ytorna är 0,039 med gamla fyllningen, 0,001 med morgonens och 0,007 med den nya. Den mäts mot en mask som räknar skuggad mark som vatten, så mark som kommit tillbaka räknas som fel. Kantkorrelationen på land är 0,71 i alla tre. Vinsten 0,68 till 0,71 från i morse kom alltså från att vattenfönster väger lätt, inte från fyllningen.

**Kvar:** en rak, hård kant i vattnet där fyllningen slutar inne i en smal vik som masken i 1/8 skala saknar; den kom också med morgonens fyllning. Blandningen tar längre tid: en kartbit med vatten tar 23 s mot 7 s, en hel karta 27 till 30 minuter.

**Båda kartorna är omblandade med den nya fyllningen** (ritsessionen, 20:05–21:02). Kontrollerat efteråt, 21:42–21:55:

- Kartornas tiles är byte för byte de jag kontrollerade före omblandningen (1 536 av 1 536), pyramiderna är hela, och 1 659 tiles ur de lägre zoomnivåerna blir byte för byte lika när de görs om från nivån över.
- 18 nya slumpade strandbitar ur båda kartorna, granskade i full storlek: mark som morgonens fyllning hade lagt under vatten är tillbaka i 13, ingen skillnad syns i 4, och i 1 ligger nu ett band av modellens ljusare grundvatten mellan träden och fyllningen. I ingen har något påhittat kommit tillbaka på vattnet.

![Googles render, morgonens fyllning, kartan nu](norr/kartan-nu-fore-efter.jpg)

**Nytt fel, hittat vid granskningen: tunna linjer i norr-kartan.** I 18 av norr-bildernas kanter saknar den yttersta kolumnen mark, 1 till 8 pixlar djupt. Modellen ritar det som en tunn mörk linje. Den syns tydligt på tre ställen (över en väg, i en åker, genom ett vitt hus) och svagt på två; i skog och vatten syns den inte. Linjerna är 18 till 150 m långa. Den första kartans bilder har inga sådana kanter. Se `norr/remsor-utan-mark-norr.jpg`.

**Lagat samma kväll, 21:56–22:52.** `scripts/fill_shot_edges.py` fyller kanterna från pixlarna intill (18 bilder). De 38 fönster som ligger på en fylld kant ritades om på det lokala kortet (15 minuter), och norr-kartan blandades om (30 minuter). Efteråt skiljer 457 av 161 280 tiles från kartan före, alla vid de lagade kanterna; övriga är byte för byte lika. Linjerna är borta på de tio ställen jag tittade på. På ett ställe, vid en brygga längst i sydost, går fyllningen nu längre in i det grunda vattnet och har fått en ojämn kant.

![Norr-kartan före och efter](norr/linjer-fore-efter.jpg)

Varför renderaren lämnar sådana kanter i norr-upp-bilderna är inte känt. `norr/edge_slivers.py` hittar dem; `scripts/check_shots.py` gör det inte när de är en eller två pixlar breda.

Skript och bilder ligger i `norr/`: `shore_stats.py` (mätningen), `disputed.py` och `rule_survey.py` (ytorna att märka upp), `fine_rule.py` (varianterna), `rule_blend.py` (blandade provbitar), `built_in_check.py` (den inbyggda koden), `verify_live.py` och `live_sheet.py` (kontrollen av de omblandade kartorna), `edge_slivers.py` och `sliver_check.py` (bildkanterna utan mark).

## Utvärdering, 11 nov sent

Båda kartorna är klara och ligger i visaren: Stockholm, Solna, Sundbyberg och Nacka i två riktningar, 16 023 ritade fönster. Alla fönster är mätta mot sina färgbilder (`norr/measure_map.py`, 3,5 minuter per karta).

| Axel | I morse | Nu | Mål |
|---|---|---|---|
| Yta som är en övertoning mellan fönster | 55,6 % | 55,6 % | 0 % |
| Skärpa mitt i övertoningen | 0,84 | 0,84 och 0,83 | 0,98 |
| Plan andel på land (hur ritad bilden är) | 0,12 | 0,11 och 0,13 | 0,35 |
| Kantkorrelation mot rendern, land | 0,67 | 0,65 och 0,64 | 0,8 |
| Maskinellt granskad andel av fönstren | under 1 % | 100 % för en sorts fel | 100 % |
| Tid per fönster, RTX 5070 | 34 s | 24 s | 7 s |
| Tid per fönster, hyrd RTX 4090 | 15 s | 11 s | – |
| Kostnad per fönster (hyrda kort och lokalt kort ihop) | inte uträknat | 0,0015 dollar | – |

**Det som har blivit bättre är produktionen, inte bilden.** Kedjan går från kommungräns till visare, den klarar två riktningar och fler kommuner, en lagningsrunda tar under en timme, och blandningen ger samma tiles byte för byte när inget har ändrats. Utseendet och skarvarna är där de var i morse: samma LoRA, samma övertoning.

**Kända synliga fel i kartorna nu:**

- Kvarteret som Google suddar på Kungsholmen: en blekgrön ruta med skuggformer, i båda kartorna (lämnat så efter ditt val).
- Småbåtshamnar: fyllningen möter modellens ljusare vatten längs raka linjer och täcker delar av bryggor.
- Smala vikar och grunt vatten: rak eller ojämn kant där fyllningen slutar.
- Ett kvarter vid vattnet i norr-kartan som ser urtvättat ut (orsak inte undersökt).

**Dolda fel:** 19 fönster i norr-kartan är ritade som skog på öppet hav, eftersom planeringen läste havet där som land. Vattenfyllningen täcker dem.

**Mätningens gräns:** den hittar ritad detalj där rendern är slät och inget annat. Den hittade varken de översvämmade stränderna eller de tunna linjerna; båda hittades med ögat.

![Det suddade kvarteret: färgbild, fönster, kartan](norr/flaggade-norr-suddat-kvarter.jpg)

## E1, utfall natten 11–12 nov

E1 kördes i en egen session på det lokala kortet. Inget hyrdes, och inget i kartan eller ritskripten ändrades. Hela utfallet står i `e1/resultat.md`.

Provduken är 3 × 3 fönster ur norr-kartan (Norrmalm kring Sveavägen, tät stad, inget vatten).

| | Som kartan ritas nu | Som nu, bruset fast i marken | Gemensam latent, samma brus |
|---|---|---|---|
| Skärpa i skarvzonen delat med fönstermitten (krav 0,98) | 0,83 | 0,96 | 1,01 |
| Skärpa där fyra fönster möts | 0,74 | 0,95 | 1,05 |
| Två fönster skiljer på samma mark, nivåer av 255 | 31 | 12 | 4 |
| Kantkorrelation mot färgbilden | 0,77 | 0,77 | 0,77 |
| Plan andel | 0,15 | 0,17 | 0,15 |
| Sekunder per fönster, RTX 5070 | 22 | 23 | 35 |

**Kravet är uppfyllt med gemensam latent.** Den kostar 1,6 gånger tiden, och KV-cachen går inte att använda (2,0 GB per fönster, och varje fönster behövs vid varje steg).

**Det mesta av vinsten går att få utan gemensam latent.** Idag börjar varje fönster från samma brus (frö 5074), så två grannar har olika brus på marken de delar och ritar den olika. Läggs receptets brus som ett upprepat mönster över kartan (period 1024 px) får grannar samma brus på delad mark. Det kostar ingen tid och ändrar inget annat i kedjan, men båda kartorna måste ritas om (16 023 fönster).

**Frö 5074 råkar vara skarpt.** Av åtta prövade frön ger det högst kantenergi (38,4 mot 27,3 till 34,2). Det som styr är brusets medelvärde per kanal. Ett nytt brusfält över duken gav därför en bild som var mjukare överallt (0,76 av dagens kantenergi).

**Kontrollerat i efterhand av forskningssessionen** (`e1/e1_recheck.py`, bara processorn):

- Parmåttet från `measure_baseline.py` på de sex paren sida vid sida ger 0,832, 0,965 och 0,998. E1-sessionen fick 0,834, 0,964 och 0,997 på tolv par.
- Den hopblandade dukens medelgradient mot dagens sätt: 0,99 och 0,99 där ett fönster ligger ensamt, 1,09 och 1,14 där två möts, 1,20 och 1,28 där fyra möts.
- Det första fönstret är bit för bit detsamma med det upprepade bruset som i kartan.
- Två platser sedda i full storlek (`e1/omkontroll-fyra-mots.png`, `e1/omkontroll-tva-mots.png`): med dagens sätt är taken utsmetade där fönstren möts, med de två andra är de skarpa.
- `run_block.py`, `run_fix.py`, `blend_map.py` och båda kartornas tiles är orörda.

**Inte kontrollerat:**

- En enda duk: tät stad, inget vatten, ingen skog.
- Inget för en hel karta är byggt. Tider och kostnad på hyrda kort är inte mätta.
- Med det upprepade bruset ritas de flesta fönster om med annat innehåll i det lilla (träd och bilar skiljer i urklippen).
- Det upprepade bruset ger en svag upprepning i fina detaljer var 1024:e px (korrelation 0,06 till 0,07; dagens karta har 0,05 var 768:e px). Den syns inte i urklippen.
- Varför kanalmedlen styr skärpan är inte undersökt.

**Vad det ändrar i utvärderingen ovan:** skärpan mitt i övertoningen kan gå från 0,84 till 0,96 utan ny metod. Andelen yta som är en övertoning (55,6 %) är densamma; övertoningen blir skarp i stället för att försvinna. Stilen (plan andel 0,15 mot målet 0,35) rörs inte av E1.

## Bruset fast i marken utanför tät stad, 12 nov morgon

Samma session provade bruset fast i marken på 61 fönster i norr-kartan: fyra dukar om 4 × 4 fönster på kartans eget rutnät. Varje nytt fönster jämförs med kartans fönster på samma mark, och båda versionerna är blandade med kartans egen kod, vattenfyllningen inräknad. Lokalt kort, inget hyrt, inget i kartan ändrat. Hela utfallet står i `e1/resultat-markbrus.md`.

| | Hamn, Djurgården | Brygga, öar öster om Nacka | Skog, Nackareservatet | Villor, Bromma |
|---|---|---|---|---|
| Skärpa där två fönster möts, idag → nytt | 0,82 → 0,97 | 0,82 → 0,97 | 0,82 → 0,98 | 0,85 → 0,97 |
| Skärpa där fyra fönster möts | 0,67 → 0,96 | 0,66 → 0,95 | 0,69 → 0,97 | 0,74 → 0,96 |
| Två fönster skiljer på samma mark, nivåer av 255 | 31 → 12 | 35 → 13 | 35 → 11 | 29 → 11 |
| Yta där vattenfyllningen byter sida | 300 m² | 853 m² | inget vatten | inget vatten |

**Det håller på alla fyra marktyper.** Störst skillnad syns i skogen och i småbåtshamnen: där fyra fönster möts har kartan idag utsmetade trädkronor och dubbla båtar och bryggor; de är borta.

**Vattnet:** fyllningens kant flyttar sig lite (0,06 och 0,17 % av duken) och bara i den zon där fyllningen ändå frågar modellen.

**Upprepningen:** bland träd upprepas fina detaljer med korrelation 0,36 till 0,38 var 1024:e px. Kartan har samma sak idag var 768:e px (0,33 till 0,35), eftersom varje fönster börjar från samma brus. Inget rutnät syns i kvarts eller åttondels storlek.

**Skärpan beror inte på hur bruset är förskjutet** (16 varianter, 0,95 till 1,04 av kartans fönster, inom slumpen för fyra fönster per variant).

**Kontrollerat i efterhand av forskningssessionen** (`e1/markbrus/ground_recheck.py`, bara processorn):

- Parmåttet på paren sida vid sida: hamn 0,824 → 0,968, brygga 0,840 → 0,967, skog 0,826 → 0,982, villor 0,846 → 0,973.
- Den blandade dukens medelgradient på land, nytt mot idag: 0,99 till 1,06 där ett fönster ligger ensamt, 1,09 till 1,18 där två möts, 1,18 till 1,35 där fyra möts.
- De fyra fönstren med oförändrat brus skiljer 0,00 till 1,68 nivåer från kartans.
- Provets "kartan idag" är kartan: mot visarens tiles skiljer den 2,8 till 4,2 nivåer (JPEG-komprimeringen).
- Sedda bilder: `skarvar-hamn.jpg`, `monster-skog.jpg`, `strand-brygga.jpg` och ett eget urklipp av en äng i hamnduken. Spökbåtarna är borta, inget rutnät syns i skogen, fyllningens ändringar är små och rimliga.
- Ritskripten, blandningen, kartans fönster och tiles är orörda.

**Skillnader i utseende som inte är fel men syns:**

- Skogen får fler synliga gläntor (gul mark mellan träden) än idag, där kartan har jämnat ut dem.
- En äng ritas med rader som en åker, där kartan idag är slät.
- Småbuskar ritas på en äng där kartan idag inte har några; färgbilden har svaga fläckar där.

**Inte kontrollerat:**

- 61 fönster av 16 023, alla i norr-kartan. Kartan i första riktningen är inte provad.
- Ingen duk med kajer i innerstan, broar, järnväg, industri, sjöar på egen höjd eller åkrar.
- Ändringen i `run_block.py` och `run_fix.py` är inte skriven. Hyrda kort är inte provade.
- Jag har sett tre av provets bildark, inte alla.

**Inför en omritning:** alla fönster utom vart sextonde blir nya bilder, så kända fel flyttar på sig och omritningen behöver samma kontroll och lagningsrunda som första gången. Lagningsfönster måste få platsens brus. 16 023 fönster kostar cirka 24 dollar med 0,0015 dollar per fönster.

## Bruset i ritskripten och en provregion per riktning, 12 nov förmiddag

Gustaf sade ja till att bygga in bruset i ritskripten och prova en region per riktning på det lokala kortet. Samma session gjorde det 08:45–10:40. Inget hyrdes, och inget i kartornas mappar, tiles eller visaren ändrades. Hela utfallet står i `e1/resultat-regionprov.md`.

**Ritskripten.** `diffusion/run_block.py` och `diffusion/run_fix.py` har valet `--ground-noise` (eller `SIMCITY_GROUND_NOISE=1`), avstängt från början. Skripten som de var ligger i `e1/regionprov/before/`. `dispatch.py` och blandningen är orörda.

**Provregionerna.** En hel region per riktning, ritad till `e1/regionprov/` där ingen plan eller blandning letar:

| | Norr upp: innerstaden, 124 fönster | Första riktningen: Västberga, 140 fönster |
|---|---|---|
| Skärpa där två fönster möts, idag → nytt | 0,83 → 0,96 | 0,84 → 0,96 |
| Skärpa där fyra fönster möts | 0,70 → 0,93 | 0,72 → 0,93 |
| Två fönster skiljer på samma mark, nivåer av 255 | 31 → 13 | 28 → 13 |
| Yta där vattenfyllningen byter sida | 0,08 % | 0,07 % |
| Ställen där det nya är tydligt sämre för ögat | 2 | 3 |

**Skarvarna blir skarpa också på kaj, bro, räls och industri.** Skillnaden syns bara i full storlek. I åttondels storlek ser regionerna likadana ut före och efter.

**Felen blir inte färre, de flyttar.** Fem ställen är tydligt sämre i det nya, och lika tydliga fall finns åt andra hållet:

- Dammen Isbladskärret på Djurgården ritas klarblå och vassen försvinner. I den blandade bilden står fyllningens mörka fyrkant med raka kanter mot det ljusa vattnet. Det är det värsta av de fem.
- En träddunge som inte finns på kajen framför Grand Hôtel.
- En häck över rostiga spår på bangården i Västberga.
- Två små: en bergskärning ritad som gräs, trappavsatser i en park ritade gröna.
- Åt andra hållet: kartan idag har hittat på en pir på en ö i Lilla Värtan och ritat ett grustag som odling. Det nya ritar båda rätt.

**Nytt med bruset:** fönster som delar mark hittar oftare på samma sak. Ett påhitt står då i full styrka, där det i dag tunnas ut till en svag skugga.

**Kontrollerat i efterhand av forskningssessionen** (`e1/regionprov/region_recheck.py`, bara processorn):

- Ändringen läst rad för rad mot kopiorna. Avstängt är anropet till modellen det gamla, och de inlagda filerna är byte för byte de som provades.
- De sparade fönstren från valprovet: som filen var och som den är med valet av ger samma bild, i båda skripten. Fönstret med oförändrat brus blir samma bild med valet på.
- Platsen i bruset räknad på två sätt för alla 16 023 planerade fönster och de 261 lagningsfönstren: lika för alla. 1 051 fönster har oförändrat brus.
- Parmåttet på paren sida vid sida: 0,836 → 0,961 (norr upp, 117 par) och 0,845 → 0,960 (första riktningen, 134 par). Under 0,90 ligger 110 och 130 par i dag och 1 par i vardera regionen med det nya.
- Den blandade regionens medelgradient på land, nytt mot idag: 1,00 och 0,98 där ett fönster ligger ensamt, 1,11 och 1,08 där två möts, 1,21 och 1,19 där fyra möts.
- Fönstren med oförändrat brus skiljer 0,7 till 2,0 nivåer från kartans i norr-regionen. I första riktningens region skiljer de 8 till 11, eftersom kartans fönster där ritades före bytet av avkodning den 11 november.
- Sedda bilder: `nya-samre.jpg`, `kartans-samre.jpg`, egna urklipp ur de blandade bilderna (`omkontroll-samre-blandat.jpg`, `omkontroll-egna-urklipp.jpg`) och båda regionerna i åttondels storlek.
- Lagningarna av bildrutornas kanter ligger kvar vid en omritning: `apply_fix.py` skrev in dem i regionernas färgbilder.

**Inte kontrollerat:**

- Två regioner av cirka 200. Ingen sjö på egen höjd, inga stora åkrar.
- Inget är kört på hyrt kort eller genom `dispatch.py`.
- Talen för påhittat grönt, fyllningens yta och upprepningen är lästa, inte omräknade. Kontrollprovet med 16 fönster är inte omräknat.
- De tolv listade fönster som sessionen bedömde som felfria är inte sedda härifrån, inte heller skarv- och strandarken.
- Jag ritade inget själv. Valprovet är kontrollerat på de sparade bilderna.

**Vad en omritning behöver som inte finns:**

1. `dispatch.py` ska skicka `SIMCITY_GROUND_NOISE` till korten, på raden där `SIMCITY_KV_CACHE` skickas.
2. En egen mapp för de nya fönstren. Dispatchern ritar bara fönster som saknas, och blandningen läser kartans egna mappar.
3. En granskning efteråt. Räkna med två till tre tydligt sämre fönster per region.
4. Ett sätt att rita om ett enstaka fönster med annat brus. Samma brus ger samma bild igen. Ett sådant fönster får mjuka skarvar som i dag.

**Bedömning:** ja till omritning, norr-upp-kartan först och till en egen mapp, så att dagens karta ligger kvar tills den nya är granskad. Skarvzonerna är 56 % av kartans yta, så vinsten i full storlek är stor. Antalet påhitt blir ungefär som i dag. 8 032 fönster kostar cirka 12 dollar med 0,0015 dollar per fönster, en uppskattning som inte är kollad mot en faktura. Första regionen på hyrt kort kontrolleras innan resten ritas. Beslutet är Gustafs.

## Filer

`measure_baseline.py` gjorde mätningen, `gpu_probe.py` provkörningarna. Resultaten ligger i `matning-resultat.json` och `gpu-prov-tider.json`.
