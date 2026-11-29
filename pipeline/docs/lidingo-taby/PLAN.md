# Lidingö och Täby i pixelkartan: estimat och plan

18 november 2026. Allt nedan bygger på det som är mätt i Stockholms, Göteborgs och Malmös kartor.

## Det som redan finns

Lidingö och Täby läggs till i Stockholms karta med norr upp, på samma rutnät. Då blir det en enda
sammanhängande karta, och skarven mot Stockholm försvinner.

En del av Lidingö är redan ritad. De 85 bildrutor från 3D-modellen som ligger närmast
Stockholmsgränsen renderades med Stockholm. På dem finns 114 ritade rutor av Lidingös sydvästra
strand, i exakt samma stil: Torsvik, Lidingöbron och stranden mot Värtahamnen. De syns inte på
sajten, eftersom kartan klipps vid Stockholms gräns.

- `lidingo-idag.png`: hela Lidingö. Det mörka är det som saknas, och linjen är kommungränsen.
- `lidingo-ritat-1m.jpg` och `lidingo-ritat-full.jpg`: den ritade delen, på nära håll.

## Hur stort det är

| | Nya bildrutor att rendera | Rutor att rita (uppskattat) |
|---|---|---|
| Lidingö | 137 (85 finns redan) | cirka 700 (550–850) |
| Täby | 272 | cirka 1 650 (1 450–1 800) |
| Danderyd, mellan Stockholm och Täby | 72 | cirka 430 (350–500) |
| **Totalt** | **481** | **cirka 2 800** |

Utan Danderyd blir Täby en ö för sig, med ett glapp mot Stockholm.

Bildrutorna är räknade exakt ur kommungränserna i OpenStreetMap, med samma skript som för
Stockholm. Rutorna att rita är uppskattade med hjälp av de tre färdiga kartorna, som har 5,6–6,1
landrutor per bildruta. Lidingö har mer vatten, så där räknar jag lägre.

## Tid och kostnad

| Steg | På ditt 5070 | Med hyrda 4090 |
|---|---|---|
| Rendera 481 bildrutor | cirka 50 minuter (6,4 s styck) | inte aktuellt |
| Rita 2 800 rutor | cirka 18 timmar (23 s styck), två nätter | cirka 9 korttimmar, med 5 kort runt 2 timmar |
| Kostnad | runt 7 kronor i el, nattpris | cirka 4–6 dollar |
| Blanda och skära plattor | cirka 1 timme | |

GPU-tiden är alltså inget hinder. Siffrorna för ritandet håller på ungefär ±25 procent.

## Det som stoppar: färgbilderna

Det här är skälet till att provbatchen inte kunde ritas i kväll. Utanför de 85 bildrutorna finns
inga färgbilder att rita om.

Varje bildruta är en rendering av Googles 3D-modell via ditt Cesium-konto. Kontot är låst sedan
13 november, och Googles villkor förbjuder bilder som görs av deras 3D-data. Därför finns två vägar:

- **A. Samma källa som Stockholm.** Det är det enda sättet att få exakt samma stil och ingen
  synlig skarv mot den ritade kartan. Det kräver att Cesium låser upp kontot eller att du köper en
  plan. Med dagens renderare blir det cirka 480 sessioner, en per bildruta. Jag kan ändra den så att
  det blir några få. Risken med villkoren är din, och den har vi pratat om.
- **B. Öppen data, som Mac-spåret.** Det är flygfoto och höjder från Lantmäteriet, som kräver ditt
  Geotorget-konto, och byggnader från OpenStreetMap. Stilen blir lik men inte exakt samma, och
  skarven mot Stockholm syns troligen där källan byter. Koden finns på din Mac.

## Beslut 18 november: samma källa som Stockholm

- **Kontot fungerar inte.** Cesium svarade "Invalid access token" kl. 23:55. Ingen rendering kan
  göras förrän du har fått tillgång igen och lagt in en ny nyckel i `.env` själv.
- **Vad Cesium tar betalt**, enligt deras prissida 18 november:
  - Community: gratis, 1 000 rotplattor från Google i månaden, för personligt och icke-kommersiellt bruk.
  - Commercial: 149 dollar i månaden för en person, 5 000 rotplattor, kommersiellt bruk inom den egna organisationen.
  - Premium: 499 dollar i månaden, 10 000 rotplattor.
  - Prissidan säger inget om Googles villkor för bilder gjorda av deras data. Det problemet finns kvar oavsett plan.
- **460 bildrutor ska renderas.** Listan står i `att-rendera.txt`, och hela den nya listan i
  `stockholm-shots-north-med-lidingo-taby.json`. Dagens lista är orörd.
- **Med dagens renderare** kostar varje bildruta en rotplatta, alltså 460. Det ryms i en plan.
  Innan körningen gör jag ändå renderaren snål, så att den laddar Googles modell en gång per process.
  Jag provar ändringen genom att rendera tre redan renderade bildrutor och jämföra dem med de gamla.
- **Kartan växer uppåt** med elva rader bildrutor, eftersom Täby ligger norr om allt som finns.
  Då flyttas hela Stockholmskartans hörn. Alla dess plattor måste skäras om och laddas upp igen, cirka
  300 000 stycken, och sajtens placering av kartan uppdateras. Det ingår i steg 5 och 6 nedan.

## Prov med öppen data, natten till 19 november

- **Gjort:** en enkel renderare (`oppen/oppen_render.py`) ritar en bit av kartan från bara
  OpenStreetMap och Copernicus höjdmodell, med samma kamera som Stockholmskartan. Bitarna ritades
  sedan om på ditt 5070 med samma recept som Stockholm, på 21 sekunder per ruta.
- **Torsvik**, där kartan redan är ritad från Google: hus och gator hamnar exakt rätt när bilderna
  läggs på varandra. Jämförelsen finns i `oppen/resultat/A-torsvik-jamforelse.jpg`.
- **Lidingö centrum**, som inte är ritat i dag: `oppen/resultat/B-centrum-jamforelse.jpg`.
- **Omdöme:** gatunätet och husen stämmer, men stilen är inte densamma. Det blir en renare,
  leksaksaktig stad med lådhus, slät gräsmatta och träd på gissade platser. Google-versionen har
  riktiga taktyper, fasader, berg i dagen och träd där träden faktiskt står. Skarven mot Stockholm
  skulle synas.
- **Det som saknas för att komma närmare är ett flygfoto** som marken och taken kan ta sina färger
  från, och laserdata för träd och tak. Båda finns hos Lantmäteriet och kräver ditt Geotorget-konto.

## Prov med flygfoto, natten till 19 november

- **Gjort:** `oppen/ortofoto_render.py` drapera ett flygfoto över terrängen och ställer upp husen
  från OpenStreetMap på det. Taken får färg från fotot, och väggarna får fönster på sidorna som vetter
  mot kameran. Träd ritas där kartan har skog, park eller enskilda träd.
- **Provat i Göteborg** (Landala), med stadens öppna flygfoto (CC0, 25 cm, ingen inloggning), mot
  Göteborgskartan som redan är ritad från Google. Jämförelsen finns i `oppen/resultat/G3-landala-jamforelse.jpg`.
- **Omdöme:** stilen ligger nu nära Google-versionen. Kvarteren, taken med solpaneler och gatorna
  blir likadana. Det som skiljer är att taken är blekare, eftersom Göteborgs foton tas på våren, och
  att fasaderna är mer enhetliga än Googles.
- **För Lidingö och Täby** behövs Lantmäteriets flygfoto. Deras tjänst svarade 401, alltså krävs
  inloggning. Lantmäteriet räknar flygfoto som personuppgifter, så man ansöker om behörighet i Geotorget
  och anger vad bilderna ska användas till. Villkoret är CC BY 4.0, med källa angiven.
- **Färgerna kan kalibreras mot Stockholm.** Lidingös redan ritade strand finns i båda källorna, så
  flygfotots färger kan matchas mot Googles där. Då blir skarven mindre.

## Ordningen när källan är bestämd

1. Lägg in de tre gränserna i `renderer/boundary/` och gör en ny lista över bildrutor. Det är gratis och tar några minuter.
2. Rendera de 481 bildrutorna och kör kontrollen som hittar suddiga och trasiga bildrutor.
3. Planera regionerna. Vattenmasken måste granskas med ögat efter varje utvidgning, och här finns mycket vatten och många bryggor.
4. Rita på natten, på ditt 5070 eller på hyrda kort. Att hyra kräver att du först säger ja till ett belopp.
5. Blanda kartan, titta på en brygga och en bro i full skärpa, skär plattor och ladda upp.
6. På sajten: ny mjuk kant runt staden, och hus till organisationerna i Lidingö, Täby och Danderyd.
