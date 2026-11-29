# Plan: pixelkartan in i karta.opensverige.se

Skriven 15 november 2026. Utgår från prototypen på `pixelkarta-prototyp.vercel.app` som den ser ut i dag: tre städer, trafik, företag på hus, konturprickar i vattnet, signatur.

## Läget 15 november 11:55

Bygget i sajtens repo har börjat. Det ligger på grenen `feat/pixelkarta-grund` i `C:\Users\<user>\Documents\ai-kartan`, inte sparat och inte uppskickat.

Upplägget blev enklare än i del 3 nedan. Sajtens egen karta leder hela tiden, och pixelstaden ritas under den och syns genom en glugg längs stadens kant. Det finns ingen andra karta med eget läge. Därför fungerar sajtens sök, lista, prickar, grupper och flygningar ovanpå pixelstaden utan att byggas om, och organisationerna syns redan på staden.

| Del | Läge |
|---|---|
| Inställningen `PUBLIC_PIXELKARTA_URL`, öarna, lutningen, pixelstaden, djupare zoom över en stad | Byggt och provat lokalt |
| Av-knappen och reserven när bildtjänsten inte svarar | Byggt och provat lokalt |
| Kartfilen, öarna och kanterna hos Cloudflare | Klart |
| Tända hus, prickar i vattnet, raden "Tänd ert hus" | Kvar |
| Trafik och rörelse i staden | Kvar |
| Signaturen och källraden på sajten | Kvar |
| Vercels förhandsadresser på bildtjänstens lista | Kvar, behöver projektets och teamets namn hos Vercel |
| Formuläret för adress utan konto | Kvar |

## Målet

Pixelkartan ska ligga på den riktiga sajten (`karta.opensverige.se`, som `techembassy.se` redan pekar till), byggd i samma repo (`opensverige/ai-kartan`). Koden blir öppen som resten av sajten. Kartbilderna och pipelinen förblir stängda. Allt ska gå att stänga av på en minut.

## Del 0. Det som kan ge dig trubbel

Det här löser planen inte åt dig, men den gör skadan liten om något händer.

**Googles och Cesiums villkor.** Kartorna är gjorda av renderingar ur Googles 3D-data via Cesium. Villkoren jag läste den 14 november förbjuder innehåll som bygger på det datat, och Cesium-kontot är spärrat. Du har valt att köra vidare. Det planen gör:

1. **Nödstopp.** Pixelkartan slås på med en enda inställning i Vercel. Tas den bort är sajten exakt dagens platta karta, utan kodändring och utan ny publicering av kod. Cloudflare-tjänsten kan dessutom stängas för sig. Får du ett brev kan allt vara nere samma minut.
2. **Källan står kvar synlig.** Raden "Google 3D Tiles" i kartans hörn tas inte bort.
3. **Inga nya renderingar** från det spärrade kontot, och inget nytt konto för att komma runt spärren.
4. **Erbjudandet "din stad i pixlar"** är den del som ökar risken mest. Att göra kartor åt andra mot betalning ur Googles data är kommersiellt bruk av gratisplanen. Innan första beställda stad behövs antingen en licens från Cesium eller Google, eller en annan källa (Lantmäteriets öppna data, som får användas kommersiellt). Frågan på kartan är formulerad som "hör av dig", inte som ett pris.
5. **Blogginlägget** gör kartan känd, och då ökar chansen att Google eller Cesium tittar. Bestäm punkt 4 innan du publicerar internationellt.

**Sajtens egna regler.** Repot förbjuder gatuadresser och personuppgifter i datan. Pixelkartan lagrar bara koordinater och husens former, och enskilda firmor tas inte med.

## Del 1. Så att ingen snor pixelkartan

Ärligt först: det en webbläsare visar går alltid att kopiera för den som anstränger sig. Målet är att det ska vara dyrt, långsamt och tydligt otillåtet.

| Skydd | Läge |
|---|---|
| Lagringen hos Cloudflare är privat, bara tjänsten når den | Klart |
| Tjänsten svarar bara dina sajter (kontroll av avsändande sida) | Klart |
| Pipelinen ligger i ett privat repo | Repot är privat, men projektet är inte uppladdat dit |
| Allt som är gjort av kartorna flyttas till Cloudflare (öar, kanter, husformer, vägnät, lagerfil) | Att göra. I dag ligger det i prototypens mapp hos Vercel |
| Gräns per besökare för antal bildrutor per minut, så att ett skript inte kan dammsuga 209 000 rutor | Att göra |
| Vercels förhandsadresser läggs till på tjänstens lista | Att göra, behövs för pull requests |
| Licensrad i repot och på sajten: kartbilderna omfattas inte av AGPL eller CC BY | Att göra |
| Nyckeln med full behörighet tas bort, en smal nyckel skapas för uppdateringsjobbet | Att göra (du tar bort, jag skapar inget åt dig) |
| Egen domän hos Cloudflare, med brandväggsregler och botskydd | Senare. Krävs också om trafiken går över 100 000 bildrutor per dygn |

**Säkerhetskopia.** Projektmappen med pipelinen finns bara på din dator och är inte i git. Går disken sönder är pipelinen borta. Den bör upp i det privata repot (utan kartbilder, som är för stora) innan något annat.

## Del 2. Uppdateringsjobbet

När ett företag lägger till sin adress på sajten måste någon räkna ut vilket hus det är. Det kräver höjdbilderna, som är stängda.

- Ett jobb varje natt på din dator läser sajtens data, matchar nya adresser mot hus, ger nya adresslösa en plats i vattnet och laddar upp en lagerfil till Cloudflare.
- Fram till nästa körning visar sajten en vanlig fylld prick på adressen. Huset tänds inom ett dygn.
- Svaghet: datorn måste vara på. Jobbet kan senare flyttas till det privata repot.

## Del 3. Inbyggnaden i `ai-kartan`

Sajtens karta är en komponent på 4 180 rader (`KartApp.astro`) med nyare kartbibliotek än prototypen. Det blir en riktig inbyggnad, inte en flytt. Fem pull requests, var och en med en förhandsvisning hos Vercel som du tittar på och slår ihop själv. Repots regler säger att en agent aldrig slår ihop.

| PR | Innehåll | Syns för besökare |
|---|---|---|
| 1. Grunden | Inställningen `PUBLIC_PIXELKARTA_URL`. Pixelvisaren och vägen in som egen modul som laddas först när den behövs. Sajtens egen platta karta får öarna och lutningen. | Nej, avstängt |
| 2. Företagen | Prickar, grupper, tända hus, konturprickar i vattnet, raden "Tänd ert hus", byte mellan städer. Läser sajtens levande data och lagerfilen. | Nej, avstängt |
| 3. Telefon | Arket halvt uppe, nypning, lägre kvalitet på svaga telefoner. | Nej, avstängt |
| 4. Signatur och licens | Ballongen, märket, frågan om egen stad, licensfilen, en sida om hur kartan är gjord. | Nej, avstängt |
| 5. Adress utan konto | Ett kort formulär på sajten i stället för GitHub. Se nedan. | Ja, även utan pixelkartan |

Först när 1 till 4 är sammanslagna sätts inställningen i Vercels produktion. Då är pixelkartan live. Ångra är att ta bort inställningen.

### Flödet för att lägga till adress

I dag är det för omständligt för den som bara blev nyfiken:

1. Trycka på länken och hamna på organisationens sida.
2. Välja Discord eller GitHub. Båda kräver konto.
3. Fylla i ett allmänt rättelseformulär med åtta fält och välja rätt fält i en lista.
4. Länka en källa.
5. Vänta upp till 14 dagar på att en människa ändrar datafilen.
6. Vänta på nattjobbet.

Prototypen hoppar redan över steg 1 och fyller i organisation och fält åt besökaren. Om GitHub tar emot förifyllningen av listan har jag inte kunnat kontrollera utan inloggning.

Förslaget i PR 5: ett formulär på sajten med två fält, besöksadress och en länk som styrker den. Inget konto. Sajten skapar ärendet åt besökaren, och adressen görs om till en koordinat innan något sparas. Granskningen av en människa finns kvar, eftersom den är sajtens metod.

## Del 4. Lansering

1. Projektet säkerhetskopieras till det privata repot.
2. Härledda filer flyttas till Cloudflare, tjänsten får gräns per besökare.
3. PR 1 till 4, en i taget.
4. Du provar förhandsvisningen på dator och telefon.
5. Inställningen sätts i produktion.
6. Första veckan: jag följer antalet anrop hos Cloudflare. Närmar det sig 100 000 per dygn behövs betalplanen (5 dollar i månaden) eller en egen domän.
7. Prototypen med lösenord stängs eller får ligga kvar som provbänk.

## Vad jag behöver från dig

- En inloggning på GitHub på datorn (Git öppnar ett fönster), för säkerhetskopian och pull requesterna.
- Ja eller nej till nattjobbet på datorn.
- Ett beslut om Cesium och Google före första beställda stad och före blogginlägget.
- Att du tar bort nyckeln med full behörighet hos Cloudflare.

## Det som inte ingår

- Nya städer. De kräver renderingar, och därmed frågan i del 0.
- En andra vinkel för Göteborg och Malmö.
- Att göra om kartorna från öppna data.
