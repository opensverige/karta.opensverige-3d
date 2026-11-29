# E1: hela duken som en bild (gemensam latent)

Prov natten 11–12 november 2026 på den lokala RTX 5070. Inget hyrdes, inget i kartan eller i ritskripten ändrades.

Provduken är 3 × 3 fönster (2560 × 2560 px) ur norr-upp-kartan: Norrmalm kring Sveavägen och Adolf Fredriks kyrka, inget vatten. Det är samma nio fönster som kartan har där.

## Svar

**Ja, mjukheten i skarvarna försvinner.** Med gemensam latent är de gamla övertoningszonerna lika skarpa som fönstermitten: kvoten är 1,01 (kravet var 0,98).

**Men det mesta av vinsten går att få utan gemensam latent.** Det räcker att bruset sitter fast i marken, så att två fönster som delar mark börjar från samma brus där. Det är en liten ändring i ritskriptet och kostar ingen tid.

| | Som kartan ritas nu | Som nu, bruset fast i marken | Gemensam latent, samma brus |
|---|---|---|---|
| Kantenergi där två fönster möts | 0,83 | 0,96 | 1,03 |
| Kantenergi där fyra fönster möts | 0,74 | 0,95 | 1,05 |
| Kantenergi i fönstermitten | 1,00 | 1,00 | 1,01 |
| Skarvzon delat med fönstermitt (krav 0,98) | 0,83 | 0,96 | 1,01 |
| Två fönster skiljer på samma mark, nivåer av 255 | 31 | 12 | 4 |
| Kantkorrelation mot färgbilden | 0,77 | 0,77 | 0,77 |
| Plan andel | 0,15 | 0,17 | 0,15 |
| Sekunder per fönster, RTX 5070 | 22 | 23 | 35 |

Kantenergin är mätt mot fönster ritade var för sig från samma brus, på samma mark (1,00 = lika skarpt). Skillnaden mellan två fönster är vägd efter hur mycket det svagare fönstret räknas i blandningen. Påhittade och tappade celler är noll i alla tre.

![Kantenergi tvärs över duken](kantenergi-profil.png)

Den röda linjen är dagens karta: skärpan faller till 0,80 mitt i varje skarv. De andra håller sig kring 1,0.

![Färgbilden, som nu, bruset fast i marken, gemensam latent](skarvar-fyra-vagar.jpg)

Övre raden är en plats där fyra fönster möts mitt i bilden, undre raden där två möts. Hela duken i full storlek, som nu bredvid gemensam latent: `par-full.jpg`.

## Varför bruset spelar roll

Idag börjar varje fönster från exakt samma brus (frö 5074). Två grannar har då olika brus på den mark de delar, ritar den olika (31 nivåer isär) och blir suddiga när de tonas ihop.

Mitt första försök med gemensam latent använde ett nytt brusfält över hela duken. Skarvarna blev bra, men hela bilden blev mjukare: 0,76 av dagens kantenergi. Det var inte metodens fel. Ett fönster ritat helt ensamt från samma brus blev lika mjukt.

Det visade sig att frö 5074 råkar ge en skarp bild:

![Samma fönster från fyra frön](fron.jpg)

Av åtta prövade frön ger 5074 högst kantenergi (38,4 mot 27,3 till 34,2 för de andra). Orsaken är brusets medelvärde per kanal, 64 tal. Byter jag in receptets kanalmedel i ett annat brus blir bilden lika skarp som idag (29,2 blir 38,8), och tvärtom (38,4 blir 28,5). Se `brus-kanalmedel.jpg`.

Lösningen i tabellen ovan är därför att lägga receptets eget brus som ett upprepat mönster över duken (period 1024 px). Varje fönster får då samma brusvärden som idag, bara förskjutna, och grannar får samma brus på delad mark. Fönster ritade så har samma kantenergi som dagens (0,99).

## Vad det kostar

- **Gemensam latent: 35 s per fönster mot 22 s idag**, alltså 1,6 gånger. På en stor karta blir det 10 modellanrop per fönster i stället för 8 (ett rutnät per steg, båda på de två sista), cirka 36 s.
- **KV-cachen går inte att använda.** Den är uppmätt till 2,0 GB per fönster, och varje fönster behövs igen vid varje steg. De 13 fönstren här skulle ta 26 GB. Utan cache tar ett modellanrop 3,3 s.
- Att köra båda rutnäten på de två sista stegen gav ingen mätbar skillnad på den här duken. Utan dem blir det 8 anrop och cirka 29 s per fönster på en stor karta.
- **Bruset fast i marken kostar ingenting**: samma 22 s, samma KV-cache.

## Vad en hel karta kräver

**Vägen med bruset fast i marken:** en ändring i `run_block.py` och `run_fix.py` (bruset väljs efter fönstrets plats i kartan). Allt annat är som idag: valfritt kort tar valfritt fönster, samma blandning, samma lagningsrundor. Båda kartorna måste ritas om, 16 023 fönster, ungefär samma kostnad som första gången (cirka 24 dollar med 0,0015 dollar per fönster; min uppskattning).

**Vägen med gemensam latent** kräver mer, och inget av det är byggt:

1. En kartbit blir ett jobb för ett kort. Idag kan korten dela på fönstren i en region; det går inte när fönstren ritas ihop steg för steg.
2. Skarvarna mellan kartbitarna måste låsas mot färdiga grannar (så gör tiny.london). Annars flyttar problemet bara dit.
3. En lagningsrunda måste rita om fönster med grannarna låsta.
4. Fönster med vatten, som idag hoppas över eller väger lätt, måste hanteras. Provduken hade inget vatten.
5. Blandningen (`blend_map.py`) kan vara kvar som den är: fönstren avkodas ett i taget ur den gemensamma latenten.

Kostnaden på hyrda kort blir ungefär 1,6 gånger dagens. Det är uppskattat, inte mätt.

**Min rekommendation:** prova först bruset fast i marken på en större bit med vatten och skog. Det ger 0,96 av 1,00 gratis. Gemensam latent ger de sista procenten och är värd bygget först om 0,96 inte räcker för ögat.

## Inte kontrollerat

- En enda duk, tät stad, inget vatten, ingen skog, ett brus.
- Bilderna är granskade som urklipp i full storlek på fem ställen, inte hela duken.
- Det upprepade bruset ger en svag upprepning i fina detaljer var 1024:e px (korrelation 0,06 till 0,07). Dagens karta har samma sak var 768:e px (0,05). Jag ser den inte i bilderna. Ett brus med rätt kanalmedel utan upprepning är inte provat.
- Varför kanalmedlen styr skärpan är inte undersökt, och bytet är gjort på ett fönster med två frön. Plan andel är oftast högre med andra frön (0,15 med frö 5074 mot 0,16 till 0,20 på mittfönstret), så kanalmedlen kan vara en ratt för utseendet inför E3.
- Varianterna av rutnät är bara jämförda med måtten, inte med ögat.
- Fönster avkodade ur den gemensamma latenten skiljer sig i sina yttersta 32 px (22 nivåer). Blandningens vikter döljer det. Avkodning med marginal är inte provad.
- Tider och kostnad på hyrda kort.

## Filer

Skript: `e1_joint.py` (gemensam latent), `e1_baseline.py` (som nu), `e1_noise.py` (frön, och som nu med annat brus), `e1_noise_dc.py` (kanalmedel), `e1_control.py` (ett fönster ensamt med dukens brus), `e1_measure.py` (mätningen), `e1_sheet.py` (bilderna), `e1_lib.py`.

Tal: `matning-e1.json` (tabellen ovan), `matning-e1-mot-nu.json` (allt mot dagens fönster), `matning-e1-varianter.json` (fem rutnätsvarianter). Fönster, dukar och loggar ligger i `data/` (cirka 400 MB).

`e1_joint.py --selfcheck` ritar ett fönster med den vanliga pipelinen och med den nya loopen. De är lika bit för bit.
