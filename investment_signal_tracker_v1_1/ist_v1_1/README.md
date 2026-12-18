# Investment Signal Tracker 5.6.4

Under Langsiktig kan samme regel prøves på separate utvalg i USA, Sverige, Danmark og Finland. Referansene er SPY, EWD, EDEN og EFNL. Bruker justerte fondskurser i NOK på felles handelsdager. Valuta hentes fra siste kjente dag innen fire kalenderdager. Ulike stengetider, fondskostnader, utvalg basert på dagens selskaper og forenklet kurtasje gjør sammenligningen usikker. Ingen data fra kontrollene trener Oslo-modellen.

## Dagshistorikk og medlemskap

Velg opptil 30 år ved netthenting. Leverandøren kan ha kortere serier. Oppdater kurser sjekker et overlapp på 45 kalenderdager og henter hele serien på nytt ved avvik. Den lokale Parquet-bufferen på høyst 128 MiB inneholder bare offentlige symboler og forsvinner ved omstart. Ingen endring i Neon-grensene. Oppdateringen skjer ved skanning etter at timebufferen utløper. Det er ingen separat nattjobb.

CSV eller Parquet med Ticker, Date, Open, Close, Adj Close og Volume kan lastes inn under Skannerinnstillinger. Dato er ÅÅÅÅ-MM-DD. CSV støtter semikolon med desimalkomma eller komma med desimalpunkt. Maks 200 MB og fem millioner rader. Ingen automatisk justering av råkurser. Bruk en konsistent serie med utbytte og splitt hensyntatt i Adj Close. En separat OSEBX GR-fil med Date og Last eller Close må ha minst 20 felles datoer med høyst 0,1 % avvik per dag. Velg dag/måned/år. Bare manglende verdier suppleres i økten.

En valgfri CSV med Ticker,From,To,Name,Sector,ExitDate,ExitAdjClose avgrenser universet i Langsiktig. From og To er inklusive, tom To betyr fortsatt medlem. Bruk én rad per historisk periode og en unik ticker per verdipapir. Dagskursfilen må inneholde alle medlemmene og OSEBX.OL. Markedsutvalget må også ha ferske kurser for skanneren. Avnotering og uttreden fra indeks er forskjellige hendelser. Fyll kun ut de to siste feltene sammen ved dokumentert sluttoppgjør på samme justerte skala som prisene. Null betyr bekreftet totaltap. Oppgjøret holdes uten rente til sluttdato. Manglende utfall fører til utelatelse i hovedtesten. Dagens univers brukes hvis ingen medlemsfil er lastet opp.

## Langsiktig sammenligning mot OSEBX

Porteføljebygger → Langsiktig viser egne modeller for 63, 126 og 252 handelsdager. De bruker prisbaserte forklaringsvariabler og trener på nettoavkastning relativt til OSEBX. For hver dato rangeres aksjene før periodens avkastning måles. Ledige plasser følger indeks. Standardeksempelet har tre plasser på ti prosent hver. Sannsynlighet over 50 prosent og positiv predikert meravkastning kreves samtidig. Verdiene er modellanslag og kan være feilkalibrerte.

Kontrollen krever positiv nedre intervallgrense for både meravkastning og reduksjon i Brier-feil, samt minst 12 perioder med aktive valg. Det er en intern forsiktighetsregel. Årsmodellen får for få perioder med ti års historikk. Testen tar utgangspunkt i dagens utvalg, og er følsom for utelatte selskaper, modellvalg og gjentatte tester. Resultatene er separate perioder med fast nominelt beløp uten skatt eller forvaltningskostnader. De er ikke en sammenhengende simulering av en faktisk fondskonto.

## Kostnader og lønnsomhet

Under Nytt forslag kan du fylle inn kurtasje for Oslo fra [Nordnet](https://www.nordnet.no/kundeservice/prisliste) eller bruke egne verdier. Mini og Normal er eksempler kontrollert 18.12.2026. Null kurtasje er et separat scenario. Spread kommer i tillegg. Beregningene tar ikke stilling til skatt eller hvilke papirer som er godkjent på ASK.

For fem års historisk sammenligning velger du ti års historikk, 20 perioder og 63 handelsdager mellom justeringer. Hver strategi har én sammenhengende simulering. Avkastning måles i separate intervaller på 21, 63 eller 252 handelsdager fra slutten. Ufullstendige perioder i starten droppes fra periodetabellen. Treffandeler fra disse intervallene er beskrivende. De gir ingen sikker sannsynlighet for fremtidig gevinst.

## Porteføljebygger og vekting

Nytt forslag husker risikogrenser, filtre og utelatelser gjennom sidebytter i samme økt. Gjenopprett standardvalg nullstiller innstillingene. Kjente parallelle noteringer og aksjeklasser i issuer.py regnes som samme selskap i de rangerte forslagene. Listen er manuell og kan være ufullstendig.

På Oslo Børs kan du sammenligne lik fordeling, risikobalansering og risikobalansering med signalstyrke. Hver strategi har separat beholdning og kontantsaldo. En ekstra simulering viser hva det betydde å gi eksisterende kvalifiserte aksjer fem ekstra rangpoeng og hoppe over enkelte små justeringer. Dette kan både øke og redusere kostnadene. Ved tomt utvalg går simuleringen til kontanter mens Juster beholdning ber om manuell vurdering.

Handel skjer tidligst ved neste sluttkurs. Historiske nyheter og prognosefilter inngår ikke. Sammenhengende historikk og dagens selskapsliste gir seleksjonsrisiko. Perioden er valgt av brukeren og bør ikke brukes både til å velge og validere en metode.

## Prediksjon mot OSEBX

Under Porteføljebygger → Prediksjon estimerer tre regulariserte logistiske modeller oppgang, positiv avkastning etter kostnader og meravkastning over 21 handelsdager. Ridge-regresjon estimerer størrelsen på meravkastningen. Treningsdata er historiske, justerte sluttkurser i Oslo-utvalget. Resultatene ligger i økten og påvirker ikke porteføljevalget.

Testdatoene ligger 21 handelsdager fra hverandre. Observasjonene går fra neste sluttkurs til sluttkurs 21 handelsdager senere. Treningen bruker bare utfall som er kjent på beslutningsdatoen. Vektene summerer til én per dato. Standardisering utføres på nytt i hver treningsperiode. Referansen fra Signaler beregnes på tilsvarende historisk skjæringsdato. Sammenligningen omfatter bare observasjoner med tilgjengelige utfall og referanse. Seleksjon av selskaper som finnes i dag og filtrering av kurshopp gir risiko for skjevhet. Kun nettogevinst inkluderer en kostnadsgrense. Den bruker to handler til samme nominelle beløp per plass, med gjeldende satser gjennom hele historikken. Endelig vekting og avrunding til hele aksjer kan gi andre kostnader.

## Porteføljebygger

Nytt forslag fordeler kontanter etter samme poengregler som tidligere. Grunnrammen per plass er det laveste av tilgjengelig beløp delt på antall plasser og valgt vekttak. Kurtasje inngår i denne rammen. Risikobalansert vekting søker like risikobidrag med Ledoit–Wolf-kovarians på inntil 252 dagsavkastninger i NOK. Ved færre enn 100 felles observasjoner brukes lik ramme. Valget Risiko og signalstyrke justerer risikovektene med en faktor mellom 0,8 og 1,2. Hver ramme begrenses til 50–150 % av grunnrammen og valgt enkelttak. Kostnadsfilteret kontrolleres igjen etter avrunding til hele aksjer. Hele aksjer og ubrukte plasser gir ekstra kontanter. Juster beholdning er en egen Oslo-simulering. Flere modellvalg finnes i Avansert.

Prognosen hentes fra Signaler. Estimert netto og forskjell mot lokal indeks trekker fra to handler ved uendret handelsbeløp og valuta. Det valgfrie filteret krever begge estimater over null før fordeling. Det kan inkludere usikre gruppeestimater. Historisk simulering av rangering gjenskaper ikke dette filteret, manuelt utelatte selskaper eller tidligere nyhetspoeng. Scenarioene regner kurtasje på det endrede salgsbeløpet. Kontantrente og skatt er utelatt.


## Signaler

Første besøk analyserer 48 aksjer. Under Oslo-utvalg kan du bytte til hele Oslo og trykke Oppdater signaler. Katalogen fra [Euronext](https://live.euronext.com/en/markets/oslo/equities/list) per 17. desember 2026 inneholder 194 instrumenter på hovedmarkedet, 85 på Growth og 9 på Expand. Listen er et øyeblikksbilde og kan inneholde flere aksjeklasser. Nye symboler bruker ikke plass i Neon. Manglende Yahoo-kurser, ferske noteringer og gamle kurser kan begrense dekningen.

Signalene viser den eksisterende regelen med standardrisiko. Prognosevelgeren endrer kun estimatene før kostnader. Porteføljebyggerens separate indeksfilter bruker andre perioder og en annen metode. Fundamentale data kan hentes i selskapsanalysen og påvirker ikke historiske resultater.

Modulen outlook.py bruker 5, 21, 63, 126 eller 252 handelsdager, med inngang ved neste sluttkurs. Aksjer med felles referanseindeks deles i tredeler etter risikojustert momentum, trend, sektorstyrke og RSI. Hver dato vektes likt. Gruppens utfall trekkes mot markedsutvalget med fem perioders vekt. Fra seks egne utfall i gruppen kombineres estimatet med egen historikk med vekt min(0,5, n/(n+18)). Tidligere utfall som fortsatt er ukjente på beslutningsdatoen utelates.

Oppgang vurderes med Brier-score mot utvalgets historiske oppgangsandel og gjennomsnittlig prognoseavvik. Fargemarkeringen sier ingenting om avkastningsestimatets presisjon. Testene er utforskende og omfatter dagens instrumentutvalg. Det finnes ingen garanti for kalibrering eller meravkastning. Endret utvalg eller periode kan endre estimatene.


## Kjøp, hold og selg

Porteføljebygger og Kjøp og salg viser samme grunnregel før kapital- og sektorgrenser. Uten beholdning vises en generell indikasjon per aksje. Hold og Selg gjelder kun eiere. Ved valgt beholdning får eide aksjer Hold eller Selg, og øvrige aksjer Kjøp eller Avvent. Ufullstendige eller gamle kursdata gir ingen handling. En ny papirportefølje antar tom startbeholdning. Justering av en eksisterende papirportefølje er et eget valg.

Kjøp krever positiv trend etter den tekniske regelen, minst ti samlede poeng, målt likviditet og risiko innenfor grensen. Selg krever negativ trend og høyst minus ti samlede poeng. Disse forsøksgrensene gir ingen garanti for meravkastning. Det separate modellfilteret måler positiv NOK-avkastning.

Indekskontrollen sammenligner samme historiske trendkategori med relevant lokal indeks. Den måler fra første sluttkurs etter signalet og fem handelsdager frem, i ikke-overlappende perioder forankret i siste kursdato. Hull i kursvinduet utelates, uten interpolering. Minst 20 observasjoner kreves. Median og treffandel beskriver historikken før kostnader. Historiske nyheter, risiko og likviditet er ikke med i denne kontrollen.

## Handelsaktivitet og kapitalbruk

Under Rangert papirforslag med bare Oslo Børs valgt kan du simulere endringer i en eksisterende papirportefølje. Oppgi total verdi inklusive kontanter og alle antall. Ved mangelfulle data for beholdningen skal simuleringen stoppes. Beholdningen skrives ikke til Neon. Prisene er siste tilgjengelige sluttkurser.

I historisk test kan du velge hele det skannede Oslo-utvalget. Dette er en følsomhetstest på dagens utvalg. Den utelater serier med manglende kurser gjennom testperioden og 261 dager forut, samt justeringsavvik over 20 % i testperioden. Filtreringen bruker også fremtidig datadekning og kan skape seleksjonsskjevhet. Utelatte instrumenter vises og logges. Sammenlign 24 × 21 og 8 × 63 handelsdager for samme periode.

Tre varianter sammenlignes med den uendrede rangeringen. Lavere handelsaktivitet prioriterer eksisterende kvalifiserte aksjer med fem tilleggspoeng og undertrykker små justeringer under tre prosent av totalverdien innenfor grensene. Hver tredje periode venter med alle nyvurderinger, også salg. Fordel ledige plasser gir større budsjett til samme valgte aksjer innenfor vekttaket. Momentum 63 og 126 gir enkle referanser. Snitt kontanter bygger på daglige sluttverdier fra første mulige handel. Resultatene er etter simulerte handelskostnader, uten skatt, nyheter og sluttlikvidasjon. Ingen av variantene velges automatisk etter resultatene.

## Begrenset kursarkiv

Kjør quote_cache.sql én gang i samme database ved ny installasjon. Streamlit bruker den eksisterende TLS-tilkoblingen. Dersom arkivet er utilgjengelig fortsetter skanningen med nettkilden.

Ved ordinær nettskanning oppdateres arkivet for forespurte, forhåndsdefinerte instrumenter med nyere dagskurs. Ingen jobb holder databasen våken mellom skanninger. Demodata, opplastinger, nyhetsartikler, porteføljer og simuleringer inngår aldri i kursarkivet. Hvert instrument har én komprimert binær serie med inntil 1 300 datoer. En dato er int32 i døgn fra Unix-epoken, fulgt av fire float64-felt i rekkefølgen Open, Close, Adj Close og Volume. Tall lagres i little-endian og komprimeres med zlib.

SQL begrenser antallet nøkler til 169 inkludert valutaer og indekser. Maksimal nyttelast er 48 KiB per nøkkel og 7,93 MiB totalt. Indekser, eldre radversjoner og andre databaseressurser kommer i tillegg. Appen sjekker plass før skriving og pauser nye kursoppdateringer ved 24 MiB tabellstørrelse eller 100 MiB databasestørrelse. Grensene gjelder ikke hele Neon-prosjektets forbruk. Ingen automatisk sletting av porteføljer.

Samme eller eldre sluttdato gir ingen skriving. En serie mer enn fem prosent kortere enn den lagrede erstatter ikke denne. Bruk derfor helst samme historikklengde ved oppdatering. Ved mangelfulle svar kan en hel lagret serie på høyst fire kalenderdager brukes. Appen varsler om dette, og blander aldri justeringsfaktorer fra to nedlastinger i samme serie. Dette er et reservearkiv fra Yahoo, ingen uavhengig datakilde.

## Test av rangert papirforslag

Velg Test rangeringen mot OSEBX i byggeren. Velg selv Oslo-utvalget. Standardutvalget av fire aksjer er et eksempel. Rangering, likviditet, risiko og beløpsgrenser beregnes på historiske data til og med beslutningsdagen. Simuleringen handler ved neste sluttkurs etter gebyrer. Nyheter holdes utenfor fordi historiske publiseringstidspunkter ikke er arkivert. OSEBX vises brutto når start og slutt er kjent. Full kurve krever komplett indeksserie. Den valgfrie grensen for positiv korrelasjon krever minst 100 felles dagsavkastninger i NOK av 126 mulige. Samme grense brukes i historisk rangering når den er valgt i byggeren. Testen er utforskende med dagens univers og kan ha overlevelsesskjevhet.

## Rangert papirforslag

Velg **Bygg portefølje**. Standardmetoden bruker tekniske kjøpskandidater rangert etter samlet poengsum, inkludert aktive nyheter. Det kreves minst 10 poeng, justerte kurser, sluttkurs fra en av de fire siste kalenderdagene før i dag, NOK-risiko og medianomsetning på minst 1 mill. NOK (minst 15 av de siste 20 observasjonene). Dette er valgte grenser for papirtesting. Metoden er ikke historisk validert og estimerer ingen gevinstsannsynlighet.

Kapital etter reserve deles på maksimalt antall posisjoner. Hver plass begrenses i tillegg av maksimal posisjonsvekt, kurtasje, valutakostnad og spread. Hele enheter, sektorgrense og risikogrense gjelder. Referanseprisen er siste tilgjengelige sluttkurs omregnet til NOK. Vurder på nytt etter fem handelsdager. Ingen automatisk handel.

Trend følger den separate Oslo-regelen fra Kjøp og salg. Modellen med usikkerhetsfilter beholder statistikkravene og kan gi null forslag. Demokurser er tilfeldig generert med fast startverdi og kan ikke brukes til å lagre en reell portefølje.

## Åpning og slutt

Appen og skriptet bruker samme uoffisielle Yahoo Finance-kilde via yfinance. Det gjøres ett nytt forsøk i mindre grupper for manglende eller ufullstendige serier. Dagens dato i UTC er utelatt. Åpning og slutt er leverandørens Open og Close i noteringsenheten. Adj Close brukes til avkastning og signaler. En manglende åpningskurs erstattes aldri med forrige sluttkurs.

Fra mappen med app.py etter installasjon av requirements.txt kan du kjøre

```bash
python daily_prices.py --market "Oslo Børs" --period 5y --output oslo.csv
```

Under Dagskurser kan du eksportere en tilsvarende CSV fra appen. Velg samme marked og last inn CSV under Skannerinnstillinger før du skanner på nytt. Fjern filen for å gå tilbake til nettdata. Siste kursdag kan variere. En gammel fil gir ingen ferske signaler. Oppbevar filene privat. Filene er ikke signert. Ingen permanent serverlagring eller tidsstyrt kjøring er nødvendig.

## Nyhetsvektet vurdering

Skann valgte markeder med «Vekt inn nyheter» aktivert. Samlet poengsum rangerer kandidatene og vises sammen med trendregelen. Detaljsøk er til kildekontroll. Teoretiske og historiske porteføljer, modellgodkjenning og tekniske signaler bruker fortsatt bare den opprinnelige modellen.

Grunnlaget er 100 × tanh(teknisk score). Nyhetsbidraget er maksimalt 15 poeng som standard, justerbart fra 0 til 25. Direkte overskrifter får ±1 eller ±0,5 og indirekte eksponering ±0,35. Vekten halveres per døgn og utløper ved 72 timer. Første treff per kategori og fortegn brukes, med null ved motstrid innen kategorien. Divisor er 1 pluss summen av absolutte råvekter. Summen av teknisk bidrag og nyheter avgrenses til ±100. Utsikt opp fra +10 og ned fra −10 over fem handelsdager er en hypotese. Grensene er ikke estimert på utfallsdata.

Markedssøk bruker Google News RSS og GDELT ved feil, med 15 minutters mellomlagring og én times øktgyldighet. Ved treffgrensen deles grupper i to én gang. Manglende navnetreff, uklar retning og kildefeil vises separat. Norsk og engelsk ordliste, ufullstendig kildedekning, narrativ tolkning og manuelt valgte råvareeksponeringer begrenser presisjonen. GDELT-tid gjelder observasjon, RSS-tid er rapportert publiseringstid.

Lagre en lokal JSON-fil i markedsoversikten for Oslo Børs. Sammenlign teknisk og samlet rangkorrelasjon med fem dagers fremtidig avkastning etter neste registrerte børsdag. Testen bruker samme utvalg i begge beregninger, uten handelsgebyrer. Den er beskrivende og avhenger av komplett OSEBX-historikk. Behold alle målinger, også de negative. Unngå overlappende perioder og etterjustering av vekten på testdata.

Personlig forskningsapp i Streamlit. Ingen ordre, giring, short eller betalt OpenAI-API. Kursene oppdateres på forespørsel og caches i én time.

## 4.6 og 4.7 – referanser og risiko

Historisk simulering viser årlig kontantrente (standard 0 %), Sharpe mot kontanter, brutto handelsbeløp i forhold til gjennomsnittsverdi og doble kostnader ved faste handler. VT i NOK og OSEBX vises brutto ved datadekning. Minste varians og lik risiko beregnes uten shortsalg og med krympet kovarians. Disse referansene har egne vekter uten byggerens posisjonstak.

## 4.5 – prospektiv kontroll og faktortest

1. Skann Oslo Børs, kjør porteføljebyggeren og lagre JSON-filen med prognoser. Denne inkluderer forkastede, beregnede modeller og basisrater. Ikke endre filen. Lagre filen på beregningsdagen. Den er ikke signert og dokumenterer ikke uavhengig tidspunkt.
2. Last inn filen fra Papirlogg etter en ny skann. Prognoseutfall måles fra modellens kursdato i NOK, før kostnader. Faktisk strategi vurderes separat. Det lagres ingenting automatisk på serveren. Manuell utvelgelse av prognosefiler kan gi seleksjonsskjevhet.
3. Under Historisk simulering kan du teste tre faste faktorer på minst fem Oslo-aksjer og se gjennomsnittlig rangkorrelasjon og brutto differanse etter indeksregime. Ikke bruk regimet som handelssignal uten en ny uavhengig test.

## 4.4 – historisk test og modellkontroll

Skann Oslo Børs med 5 eller 10 års historikk, sett filtre i Porteføljebygger og velg Avansert analyse → Historisk simulering. Velg samme verdipapirer i begge kjøringer for sammenlignbarhet. Valg av historisk utvalg styrer testfamilien. Det kan derfor endre hvilke modeller som godtas. Ingen test krever tilgang til private porteføljer. Den gamle tekniske simulatoren finnes separat.

- Historiske forslag bruker screen, enrich, evaluate_candidates og build_proposal på prefikset frem til beslutningsdagen. Testvinduet telles bakover fra siste kurs. Hele målbeholdningen erstattes hver 21. eller 63. økt. Prognosehorisonten er ikke en salgsfrist. Salg før kjøp neste økt, ingen lån, små ulønnsomme salg hoppes over. Kurshopp kan gi avvik fra mål. Kurtasje er maks(minimum, sats × beløp) pluss spread. Bruk egen prisprofil.
- Referansene følger egne utvalgsregler med samme priser og handelsgebyrer. Teknisk rangering velger inntil k positive scorer. Kontanter gir 0 %. OSEBX er en brutto kontekstserie med fremføring på manglende indeksdager, ikke en verifisert investerbar totalavkastning.
- Brier-gevinst = referansefeil minus modellfeil. Sirkulær blokkbootstrap, 2 000 trekk, lengde maks(21, 2h), 95 % punktvis intervall. Minst 12 hele blokker, positiv gevinst i begge halvperioder og ved hvert h-te testpunkt. Ensidig normaltilnærming med bootstrap-standardfeil og Bonferroni 0,05/(3 × antall instrumenter). Filteret er utforskende og dekker ikke gjentatte skann eller tidligere modellvalg. 63 dager krever normalt 10-årsvalget. 2 år er utilstrekkelig. Tom portefølje er mulig.
- Lagre kjøringslogg, kurver, handler og kursgrunnlag lokalt. Loggen omfatter versjon, data- og kodehash, parametere, beslutninger og modellforsøk. CSV-ene representerer leverandørens nåværende historikk. Kurser er splittjustert, utbetalinger er tilnærmet med endringer i justeringsfaktor. Ingen korreksjon for avnoteringer, senere datavask eller faktisk historisk univers. Ikke publiser rådata.
- Korrelasjonsvisningen bruker inntil 252 felles observasjoner i NOK og Ledoit–Wolf-kovarians. Bidragene er diagnostikk. Eksisterende vekter endres ikke av disse.
- Rapportér resultatene som utforskende. Ingen uavhengig sluttest, prospektiv validering eller dokumentert meravkastning foreligger.

## Bruk
- Trykk **Kun Oslo Børs** for å skanne det valgte Oslo-utvalget, eller **Skann valgte markeder** for valgte markeder og egne tickere.
- **Markedsoversikt / Oslo Børs**: kandidatkort, kjøp/avvent/salg, risikofarge, relative signaler, filtre, sortering og CSV. OSEBX (Yahoo-symbol OSEBX.OL) brukes som norsk lokal referanse.
- **Instrument**: kurs/SMA50/SMA200, trendstemmer, RSI, relativ styrke, 55-dagers sluttkursbrudd, volummultiplikator, risiko og på forespørsel regnskap, EPS-revisjoner, resultatkalender og nyheter.
- **Risiko**: utfordre rangeringen mot historisk markedsrisiko, se 21-dagers empirisk 10-persentil og hypotetisk kroneutfall. Velg 2 000 eller annet beløp. Ingen tapsgrense.
- **Selskaper**: finansielle øyeblikksbilder og separat kombinert forskningsscore. Nøkkeltall ikke point-in-time.
- **Datadrivere**: SSBs offisielle ukentlige kilopris og eksportvolum for fersk oppdrettslaks (tabell 03024, siste 104 uker); forslag til videre datakilder med kildelenker.
- **Nyheter og hendelser**: GDELT og Yahoo Finance, regelbasert klassifisering, kildehelse, tidsstempel, nyhetsscore, lenke til original og CSV. Ingen markedsskann kreves.
- **Værradar**: kartlagt væreksponering per instrument, prognose og sesongreferanse for representative regioner. Ingen markedsskann kreves.
- **Vær og lag** (avansert): Open-Meteo og utforskende korrelasjonsanalyse mellom vær, råvare og aksjer.
- **Porteføljebygger**: foreslåtte kjøp fra siste skann, justerbar investeringskapital, risikogrense, risikofradrag, sektorgrense, kontantreserve, antall posisjoner, minimumssannsynlighet og tidshorisonter. NOK-estimater, hele enheter, kjøpskostnad, forklaring og CSV per handel.
- **Historisk simulering**: månedlig rebalansering, 10 000 kr startverdi, juster kurtasje og spread/valutakostnad. Brøkdeler av aksjer antas mulig. Futures ekskludert.
- **Modellkontroll**: logistisk regresjon med walk-forward og historisk basisrate; sannsynlighet skjules når Brier-score ikke slår basisraten. **Papirlogg**: eksporter og importer tidsstemplet CSV.

## Porteføljebygger med usikkerhetsfilter
1. Velg Oslo Børs eller ønskede markeder og helst 5–10 års historikk. Skann markedet.
2. Trykk **Bygg portefølje** og velg **Modell med usikkerhetsfilter**. Sett ønsket kapital i NOK, maks antall posisjoner og øvrige filtre.
3. Trykk **Beregn oppside og bygg portefølje**. For hver tekniske kjøpskandidat testes logistisk regresjon med walk-forward separat i 5, 21 og 63 handelsdager. Kursene konverteres til NOK; bare modeller som slår historisk basisrate på Brier-score, har minst 100 testobservasjoner og når valgt minimumssannsynlighet, brukes. Ingen ekstern AI-tjeneste.
4. Endre kapital, tidshorisont, risikogrense, risikofradrag, vektingsstyrke, maksvekt per posisjon og øvrige filtre uten ny modelltrening. Siste skann må være fersk; reskanning nullstiller modellene.
5. Les risikomomenter per handel og eksporter en hypotetisk kjøpsliste til CSV.

Horisonttagger: kort (5 handelsdager), mellomlang (21 handelsdager), lang relativt til de øvrige (63 handelsdager). Sannsynlighet er modellestimat for positiv NOK-avkastning før kostnader, ikke forventet avkastning, og sier ikke hvor stor gevinsten/tapet blir. Rangscore = estimert sannsynlighet minus valgt risikofradrag multiplisert med gjennomsnittet av historisk risikograd/3 og absolutt negativ 10-persentil for valgt horisont delt på 30 % (avgrenset til 0–1). Dette er en eksplisitt, justerbar heuristikk, ikke en validert optimal porteføljemodell. Høyest rangscore blant tillatte horisonter per instrument brukes; teknisk score bryter likhet. Risikokorrigert posisjonsvekting er standard i v4.1: kjøpsbudsjett fordeles proporsjonalt etter max(0,01, rangscore)^k, der k=2 som standard (0=lik vekting, 1=proporsjonal, 3=sterkere konsentrasjon mot høy rangscore). Maksvekt per posisjon er justerbar (30 % av totalkapital som standard, inklusive estimerte kostnader). Budsjett fordeles videre til øvrige posisjoner frem til deres individuelle grenser, og ved færre kvalifiserte posisjoner reduseres investeringsrammen proporsjonalt med fyllingsgraden. Ubrukt beløp forblir i kontanter. Målvekt er tildelt budsjettandel av total kapital inkl. estimerte kjøpskostnader; estimert vekt er faktisk referanseverdi for hele antall enheter dividert på total kapital. CSV viser begge vektene og parametrene. Vektingen er en heuristikk uten historisk dokumentert meravkastning eller porteføljeoptimering med korrelasjon. Estimert beløp baseres på siste rå sluttkurs, historisk valutakurs og hele enheter (markedsplassens faktiske lotstørrelser og meglerens produktutvalg må kontrolleres). Futures, ukjent valuta og manglende ferske råkurser/NOK-risiko utelates.

Ulike horisontmodeller og kandidatutvalg kan gi seleksjonsbias. Brier-fordelen kan være tilfeldig; utfall overlapper og er ikke uavhengige. En portefølje kan bli tom. Historisk risiko og sannsynlighetsestimater er ikke personlig egnethetsvurdering, eller garantier. Kjøpsforslag er papirforslag. Nye datadrivere (f.eks. shortregister, selskapsmeldinger, regnskap og sektorstatistikk) vises som forskningskontekst, ikke modellfaktorer før historisk validering.

## Min portefølje (nytt i v4.2)

- Private porteføljer på tvers av enheter ved hjelp av Google OIDC og Neon PostgreSQL.
- Opprett flere porteføljer for faktisk handel eller papirhandel. Lagre et ikke-syntetisk kjøpsforslag direkte fra porteføljebyggeren som **papirportefølje**; ingen reell ordre.
- Registrer kjøp, salg, innskudd, uttak, utbytte og splitt manuelt. Alle priser, gebyrer og kontantstrømmer føres i NOK. Ingen short/giring; det må være tilstrekkelig antall aksjer og kontanter.
- Trykk **Oppdater porteføljekurser og lagre verdi** for en ny verdioppdatering. Kurser hentes uten applikasjonscache fra Yahoo Finance; siste avsluttede dagskurs (dato før dagens dato), omregnet til NOK. Ved manglende eller foreldede priser/valuta lagres ingen delvis totalverdi.
- Historikken består av målinger lagret ved oppdatering, ikke daglige verdier for perioder du ikke har oppdatert. Resultat i NOK = samlet porteføljeverdi − netto innskudd. Prosenten som vises er resultat delt på positivt netto innskudd, ikke tidsvektet avkastning. Utbytte, splitt og kontantstrømmer må registreres manuelt, og skattemessig FIFO, kurtasjeavvik, alle corporate actions og skatt er ikke automatisk modellert.
- Tilgang begrenses både med verifisert Google-konto i en e-post-allowlist og med brukerens OIDC-identitet i alle databaseoperasjoner. TLS med sertifikatverifisering kreves. Porteføljen oppdateres med versjonskontroll, så endringer fra andre enheter ikke overskriver hverandre uten varsel.
- Ingen personlig porteføljedata lagres i GitHub. Databasen inneholder handlene, innskudd og verdimålinger. Ta vare på egen JSON-eksport som sikkerhetskopi.

### Aktiver privat lagring på den eksisterende Streamlit-appen

Menyen er utilgjengelig for porteføljedata til både Google og Neon er konfigurert. Det gamle analysegrensesnittet kan brukes som før. Krever tilgang til Streamlit Community Cloud-appen, Google Auth Platform og et Neon-prosjekt. Ikke send nøkler eller passord til ChatGPT eller GitHub.

**1. Google OIDC**
- Følg https://docs.streamlit.io/develop/tutorials/authentication/google. Åpne Google Auth Platform i https://console.cloud.google.com/, opprett en OAuth-klient av typen Web application og legg din egen Google-konto i testbrukerlisten (Audience).
- Authorized redirect URI (nøyaktig): https://investment-signal-tracker-andnyygj5qzcezlxjzto6m.streamlit.app/oauth2callback
- Ta vare på Client ID og Client Secret privat.

**2. Neon**
- Opprett et dedikert PostgreSQL-prosjekt på https://console.neon.tech/ (velg ønsket region, f.eks. EU, og passende plan). Ta vare på tilkoblings-URL fra **Connect**, helst med pooling. Databaserollen må kunne opprette og endre tabellen i dedikert database.
- Appen oppretter tabellen ist_portfolios_v1 automatisk ved første godkjente innlogging. Den bruker TLS med full sertifikat- og vertsnavnsjekk; Neon-URL skal peke til riktig Neon-host.

**3. Streamlit Secrets**
- Åpne https://share.streamlit.io/ → appens **Settings → Secrets**.
- Lim inn innholdet fra .streamlit/secrets.example.toml som mal og erstatt alle plassholdere med faktiske verdier. Ikke overskriv eventuelle andre eksisterende secrets-innstillinger.
- Generer en egen sterk cookie-secret lokalt, for eksempel `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
- Bruk den eksakte e-postadressen din som allowed_emails (en TOML-liste). Bare de godkjente Google-kontoene kan se og lagre sine egne data.
- Lagre endringene. Gå tilbake til appen, velg Min portefølje og test Google-innlogging, opprett portefølje og oppdatering. Aktuelt Google-oppsett og databasen kan ikke testes ende-til-ende uten dine private konfigurasjonsverdier.

## Nyheter og værradar – v4.3
- Detaljsøk støtter flere instrumenter. GDELT DOC og eksisterende uoffisiell Yahoo Finance er kildene; score beregnes bare av tidsstemplet, relevant og entydig klassifisert tittel. GDELTs sett-tid er ikke en verifisert publiseringsdato. Score fra −100 til +100 er en deskriptiv heuristikk (3 dagers halveringstid), ikke en modell for avkastning eller gevinstsannsynlighet. Dubletter fjernes etter tittel/URL, ikke etter underliggende hendelse.
- Værradaren viser sju komplette kommende UTC-døgn og et gjennomsnitt av tilsvarende kalenderperioder i de fem foregående årene (minst tre komplette referanseperioder). For hav benyttes seks kommende UTC-døgn, uten historisk marin sesongreferanse. Råvare- og selskapseksponeringer er representative geografiske proxyer, ikke faktiske produksjonssteder, kontrakter eller lokalitetsmålinger.
- Omfatter korn, kaffe, kakao, sukker, naturgass, olje/offshore, shipping, sjømat og kraftintensiv industri. Årsakssammenhenger og retning på kursen er ikke validerte. Nyheter påvirker samlet vurdering fra versjon 4.13.
- Ingen ny API-nøkkel, betalt reservekilde, abonnement eller bakgrunnsoppdatering. Henting er eksplisitt, med cache (detaljsøk 1 time, værprognose 3 timer, historisk vær 24 timer), moderate forespørsler og synlig kildehelse. Open-Meteo gratis API er for ikke-kommersiell bruk innen leverandørens grenser. Lenker til NewsWeb, EDGAR og NVE er manuelle kilder, ikke automatiske integrasjoner.

## Signal og risiko
Hovedrangeringen er uendret: 65 % risikojustert 126-dagers momentum, 35 % trendstemmer. Supplerende RSI, relativ styrke, kursbrudd og volum vises separat; de er ikke validerte modellvekter. Lokal referanseindeks kan mangle, er ikke nødvendigvis totalavkastningsmessig identisk med aksjedata og brukes ikke for futures/ETF-er. Relative styrker måles over 63 felles observasjonsperioder, samme lokale valuta.

Historisk markedsrisiko graderes etter strengeste av:
- Annualisert 63-dagers volatilitet: 15/25/40 %.
- Største kursfall i siste opptil 252 observasjoner: 10/20/35 %.
- Gjennomsnittlig tap i verste 5 % av siste opptil 252 dagsutfall: 1,8/3/5 %.

Fire klasser: relativt lav, moderat, høy, svært høy. NOK-konvertering når tilgjengelig; ellers merkes lokal pris. Empirisk 10-persentil av overlappende 21-dagers utfall er et historisk scenario (ikke prognose); større tap er mulig. Likviditetsindikator er median daglig rå sluttkurs × volum × NOK-vekslingskurs over 20 dager, ikke faktiske spread-/ordrebokdata. Manglende volum eller historisk valuta oppgis. Gjeld, kontantstrøm, margin, likviditetsgrad, verdsettelse og resultatdato vises ved forespørsel, med sektorspesifikke forbehold. Ikke en total kredittrisiko eller personlig egnethetsvurdering.

## Kilder
- Yahoo Finance via uoffisiell yfinance: https://ranaroussi.github.io/yfinance/
- Euronext Oslo: https://live.euronext.com/en/markets/oslo/equities/list
- SSB, tabell 03024: https://www.ssb.no/en/statbank1/table/03024
- Open-Meteo: https://open-meteo.com/en/docs, https://open-meteo.com/en/docs/historical-weather-api, https://open-meteo.com/en/docs/marine-weather-api, https://open-meteo.com/en/pricing
- GDELT: https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/
- Offisielle manuelle kilder: https://newsweb.oslobors.no/, https://www.sec.gov/edgar/search/, https://www.nve.no/energi/analyser-og-statistikk/magasinstatistikk/
- Finanstilsynets offentlige shortsalgregister (delvis dekning, publisert terskel 0,5 %): https://ssr.finanstilsynet.no/
- Gratisnivåer og lisensvilkår kan endres; personlig forskning, ikke kommersiell redistribusjon.

## Viktige begrensninger
Kurert utvalg, ikke alle aksjer. Ingen dokumentert meravkastning. Historiske tester har seleksjons- og overlevelsesbias, manglende skatt, reell likviditet, minstekurtasjeavvik og eventuelle praktiske handelshindre. Fundamental-/vær-/sektordata er ikke del av historisk signalmodell. SSB-referanseuke er ikke publiseringsdato. Futures er indikatorer uten kontraktrullering, og produktspesifikk giring/risiko er ikke modellert. Ingen bakgrunnsscheduler. Den gamle papirloggen er ikke persistent på server; Min portefølje lagres privat i Neon når Google og database er konfigurert.

## Kjør og test

Python 3.11 eller nyere. Streamlit 1.68.0 er versjonen som er låst og testet i denne utgaven.
```bash
pip install -r requirements.txt
streamlit run app.py
python -m unittest discover -s tests -p test_tracker.py
python -m unittest discover -s tests -p test_risk_engine.py
python -m unittest discover -s tests -p test_portfolio_builder.py
python -m unittest discover -s tests -p test_portfolio_journal.py
python -m unittest discover -s tests -p test_portfolio_store.py
python -m unittest discover -s tests -p test_radars.py
# Eller alle tester:
python -m unittest discover -s tests -q
```

## 4.8 og 4.9 – tidsfestede regnskap og uavhengige testvinduer

Historisk simulering støtter markedsvise faktortester i lokal valuta. Valgfritt CSV-arkiv har kolonnene Ticker,PeriodEnd,Published,ROE,Source. Legg inn original publiseringsdato og hver revisjon som egen rad. Bruk samme definisjon av 12 måneders ROE og positive egenkapitalgrunnlag gjennom hele utvalget. Første tillatte bruk er etter publiseringsdato. Arkivet er manuelt og uverifisert. Testen utelater ufullstendige tverrsnitt og korrigerer ikke for avnoteringer.

Modellkontroll tester kalibrering adskilt fra handel. Logistisk kalibrering trenes på tidligere testprognoser der måldato ligger strengt før neste blokk. Original, halvveis mot basis, kalibrert og basis sammenlignes på de samme ytre datoene. Ingen modell velges automatisk.

Kjør eksempelvis `python market_audit.py USA prices.csv 2026-12-15 > audit.csv` på en eksport med dato i første kolonne og justerte sluttkurser i de øvrige. Kommandoen rapporterer også utelatte instrumenter. Markedsgrupper er Oslo, USA, London, Tyskland og Tokyo. Testene er eksplorative, med korreksjon innen marked, ikke på tvers av alle forsøk.

Kontroll per 15. desember 2026 med opptil ti års Yahoo Finance-data og dagens utvalg ga 33, 31, 7, 3 og 5 brukbare serier i nevnte rekkefølge. 4 av 237 tester slo basisraten, ingen besto hele filteret. Blant 77 serier med nok data til ytre 21-dagerskontroll slo 10 kalibrerte og ingen opprinnelige modeller basisraten på de felles datoene. Nedlastingsfeil, overlappende utfall, felles markedseksponering og overlevelsesskjevhet begrenser tolkningen.

Før 5.0 bør et fast univers og en forhåndsdefinert strategi følges prospektivt med alle forkastelser, tidsstemplede arkiver, kostnader og uendrede referanser. 6–12 måneder er et første kontrollpunkt, ikke tilstrekkelig bevis for langsiktige prognoser.

## 4.10 – Kjøp og salg

Skann markedet og velg Kjøp og salg. Bruk manuelle posisjoner eller velg en eksisterende portefølje via innlogging. Databasetilgangen på signalsiden er skrivebeskyttet. Signalfilen kan inneholde private beholdningsopplysninger. Oppbevar den privat.

RS63-SMA200-v1 er en separat eksperimentell trendregel for Oslo, USA, London og Tokyo. Den krever 200 sammenhengende positive justerte kurser for minst fem aksjer og 60 % av utvalget i markedet. Aldersgrensen er fire kalenderdager og samme dags kurser utelates. OSEBX og SPY brukes som ekstra kalenderkontroll når de finnes. Lokal valuta. Datarapporteringsfeil, selskapshendelser og hull i markedskalenderen kan påvirke resultatene.

- Kjøp ved positiv 63-dagers utvikling, rang i sterkeste tredel og kurs over SMA200, hvis ikke eid.
- Selg ved kurs under SMA200 eller rang i svakeste tredel, hvis eid.
- Ellers behold eide aksjer og avvent øvrige. Endring viser gårsdagens og dagens regel med samme beholdningsvalg.
- Ingen automatisk handel. Regelutfall er ikke kalibrerte sannsynligheter. Porteføljebyggerens modellkrav og den eldre tekniske markedsoversikten er separate.

Simuleringen fordeler kapitalen likt mellom aksjer med full testdekning. Hver andel veksler mellom kontanter og aksje fra neste sluttkurs. Kostnad per side er 30 basispunkter som standard. Testen tillater brøkdeler. Den viser også doble kostnader og en daglig likt vektet bruttoreferanse med samme aksjeandel ved forrige sluttkurs. Rangeringen bruker alle tilgjengelige kvalifiserte serier på beslutningsdatoen. Utvalg av komplette testserier er kjent først i ettertid og innebærer seleksjonsskjevhet. Ingen påstand om meravkastning.

## 4.11 – tomme modellforslag og papirportefølje

Porteføljebygger viser årsakene til avslag ved tomt modellforslag for valgte markeder og horisonter. Modellkravene er uendret. Valget Trend · papirportefølje (Oslo) bruker RS63-SMA200-v1 uten eksisterende beholdning, rangerer på 63-dagers utvikling og begrenser risiko og sektorer. Lik budsjettramme per plass med tak og hele aksjer inklusive kjøpskostnader. Overflødig kapital blir kontanter. Papirforslaget kan lagres eksplisitt. Historikken for hele signaluniverset gjelder ikke dette avgrensede utvalget.
