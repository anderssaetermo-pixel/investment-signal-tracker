# Investment Signal Tracker 4.1

Personlig forskningsapp i Streamlit. Ingen ordre, giring, short eller betalt OpenAI-API. Kursene oppdateres på forespørsel og caches i én time.

## Bruk
- Trykk **Kun Oslo Børs** for å skanne 48 kuraterte Oslo-noterte selskaper, eller **Skann valgte markeder** for opptil 146 forhåndsdefinerte instrumenter og egne tickere.
- **Markedsoversikt / Oslo Børs**: kandidatkort, kjøp/avvent/salg, risikofarge, relative signaler, filtre, sortering og CSV. OSEBX (Yahoo-symbol OSEBX.OL) brukes som norsk lokal referanse.
- **Instrument**: kurs/SMA50/SMA200, trendstemmer, RSI, relativ styrke, 55-dagers sluttkursbrudd, volummultiplikator, risiko og på forespørsel regnskap, EPS-revisjoner, resultatkalender og nyheter.
- **Risiko**: utfordre rangeringen mot historisk markedsrisiko, se 21-dagers empirisk 10-persentil og hypotetisk kroneutfall. Velg 2 000 eller annet beløp. Ingen tapsgrense.
- **Selskaper**: finansielle øyeblikksbilder og separat kombinert forskningsscore. Nøkkeltall ikke point-in-time.
- **Datadrivere**: SSBs offisielle ukentlige kilopris og eksportvolum for fersk oppdrettslaks (tabell 03024, siste 104 uker); forslag til videre datakilder med kildelenker.
- **Vær og lag**: Open-Meteo og utforskende korrelasjonsanalyse mellom vær, råvare og aksjer.
- **Porteføljebygger**: foreslåtte kjøp fra siste skann, justerbar investeringskapital, risikogrense, risikofradrag, sektorgrense, kontantreserve, antall posisjoner, minimumssannsynlighet og tidshorisonter. NOK-estimater, hele enheter, kjøpskostnad, forklaring og CSV per handel.
- **Historisk simulering**: månedlig rebalansering, 10 000 kr startverdi, juster kurtasje og spread/valutakostnad. Brøkdeler av aksjer antas mulig. Futures ekskludert.
- **Modellkontroll**: logistisk regresjon med walk-forward og historisk basisrate; sannsynlighet skjules når Brier-score ikke slår basisraten. **Papirlogg**: eksporter og importer tidsstemplet CSV.

## Porteføljebygger – v4.1
1. Velg Oslo Børs eller ønskede markeder og helst 5–10 års historikk. Skann markedet.
2. Trykk **Bygg portefølje**. Sett ønsket kapital i NOK, maks antall posisjoner og øvrige filtre.
3. Trykk **Beregn oppside og bygg portefølje**. For hver tekniske kjøpskandidat testes logistisk regresjon med walk-forward separat i 5, 21 og 63 handelsdager. Kursene konverteres til NOK; bare modeller som slår historisk basisrate på Brier-score, har minst 100 testobservasjoner og når valgt minimumssannsynlighet, brukes. Ingen ekstern AI-tjeneste.
4. Endre kapital, tidshorisont, risikogrense, risikofradrag, vektingsstyrke, maksvekt per posisjon og øvrige filtre uten ny modelltrening. Siste skann må være fersk; reskanning nullstiller modellene.
5. Les risikomomenter per handel og eksporter en hypotetisk kjøpsliste til CSV.

Horisonttagger: kort (5 handelsdager), mellomlang (21 handelsdager), lang relativt til de øvrige (63 handelsdager). Sannsynlighet er modellestimat for positiv NOK-avkastning før kostnader, ikke forventet avkastning, og sier ikke hvor stor gevinsten/tapet blir. Rangscore = estimert sannsynlighet minus valgt risikofradrag multiplisert med gjennomsnittet av historisk risikograd/3 og absolutt negativ 10-persentil for valgt horisont delt på 30 % (avgrenset til 0–1). Dette er en eksplisitt, justerbar heuristikk, ikke en validert optimal porteføljemodell. Høyest rangscore blant tillatte horisonter per instrument brukes; teknisk score bryter likhet. Risikokorrigert posisjonsvekting er standard i v4.1: kjøpsbudsjett fordeles proporsjonalt etter max(0,01, rangscore)^k, der k=2 som standard (0=lik vekting, 1=proporsjonal, 3=sterkere konsentrasjon mot høy rangscore). Maksvekt per posisjon er justerbar (30 % av totalkapital som standard, inklusive estimerte kostnader). Budsjett fordeles videre til øvrige posisjoner frem til deres individuelle grenser, og ved færre kvalifiserte posisjoner reduseres investeringsrammen proporsjonalt med fyllingsgraden. Ubrukt beløp forblir i kontanter. Målvekt er tildelt budsjettandel av total kapital inkl. estimerte kjøpskostnader; estimert vekt er faktisk referanseverdi for hele antall enheter dividert på total kapital. CSV viser begge vektene og parametrene. Vektingen er en heuristikk uten historisk dokumentert meravkastning eller porteføljeoptimering med korrelasjon. Estimert beløp baseres på siste rå sluttkurs, historisk valutakurs og hele enheter (markedsplassens faktiske lotstørrelser og meglerens produktutvalg må kontrolleres). Futures, ukjent valuta og manglende ferske råkurser/NOK-risiko utelates.

Ulike horisontmodeller og kandidatutvalg kan gi seleksjonsbias. Brier-fordelen kan være tilfeldig; utfall overlapper og er ikke uavhengige. En portefølje kan bli tom. Historisk risiko og sannsynlighetsestimater er ikke personlig egnethetsvurdering, eller garantier. Kjøpsforslag er papirforslag. Nye datadrivere (f.eks. shortregister, selskapsmeldinger, regnskap og sektorstatistikk) vises som forskningskontekst, ikke modellfaktorer før historisk validering.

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
- Open-Meteo: https://open-meteo.com/en/docs
- Finanstilsynets offentlige shortsalgregister (delvis dekning, publisert terskel 0,5 %): https://ssr.finanstilsynet.no/
- Gratisnivåer og lisensvilkår kan endres; personlig forskning, ikke kommersiell redistribusjon.

## Viktige begrensninger
Kurert utvalg, ikke alle aksjer. Ingen dokumentert meravkastning. Historiske tester har seleksjons- og overlevelsesbias, manglende skatt, reell likviditet, minstekurtasjeavvik og eventuelle praktiske handelshindre. Fundamental-/vær-/sektordata er ikke del av historisk signalmodell. SSB-referanseuke er ikke publiseringsdato. Futures er indikatorer uten kontraktrullering, og produktspesifikk giring/risiko er ikke modellert. Ingen bakgrunnsscheduler og ingen vedvarende lagring av papirlogg på server.

## Kjør og test

Python 3.11 eller nyere. Streamlit 1.68.0 er versjonen som er låst og testet i denne utgaven.
```bash
pip install -r requirements.txt
streamlit run app.py
python -m unittest discover -s tests -p test_tracker.py
python -m unittest discover -s tests -p test_risk_engine.py
python -m unittest discover -s tests -p test_portfolio_builder.py
```
