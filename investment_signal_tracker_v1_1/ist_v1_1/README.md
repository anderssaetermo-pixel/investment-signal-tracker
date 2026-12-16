# Investment Signal Tracker 3.0

Personlig forskningsapp i Streamlit. Ingen ordre, giring, short eller betalt OpenAI-API. Kursene oppdateres på forespørsel og caches i én time.

## Bruk
- Trykk **Kun Oslo Børs** for å skanne 48 kuraterte Oslo-noterte selskaper, eller **Skann valgte markeder** for opptil 146 forhåndsdefinerte instrumenter og egne tickere.
- **Markedsoversikt / Oslo Børs**: kandidatkort, kjøp/avvent/salg, risikofarge, relative signaler, filtre, sortering og CSV. OSEBX (Yahoo-symbol OSEBX.OL) brukes som norsk lokal referanse.
- **Instrument**: kurs/SMA50/SMA200, trendstemmer, RSI, relativ styrke, 55-dagers sluttkursbrudd, volummultiplikator, risiko og på forespørsel regnskap, EPS-revisjoner, resultatkalender og nyheter.
- **Risiko**: utfordre rangeringen mot historisk markedsrisiko, se 21-dagers empirisk 10-persentil og hypotetisk kroneutfall. Velg 2 000 eller annet beløp. Ingen tapsgrense.
- **Selskaper**: finansielle øyeblikksbilder og separat kombinert forskningsscore. Nøkkeltall ikke point-in-time.
- **Datadrivere**: SSBs offisielle ukentlige kilopris og eksportvolum for fersk oppdrettslaks (tabell 03024, siste 104 uker); forslag til videre datakilder med kildelenker.
- **Vær og lag**: Open-Meteo og utforskende korrelasjonsanalyse mellom vær, råvare og aksjer.
- **Portefølje**: månedlig rebalansering, 10 000 kr startverdi, juster kurtasje og spread/valutakostnad. Brøkdeler av aksjer antas mulig. Futures ekskludert.
- **Modellkontroll**: logistisk regresjon med walk-forward og historisk basisrate; sannsynlighet skjules når Brier-score ikke slår basisraten. **Papirlogg**: eksporter og importer tidsstemplet CSV.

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
- Gratisnivåer og lisensvilkår kan endres; personlig forskning, ikke kommersiell redistribusjon.

## Viktige begrensninger
Kurert utvalg, ikke alle aksjer. Ingen dokumentert meravkastning. Historiske tester har seleksjons- og overlevelsesbias, manglende skatt, reell likviditet, minstekurtasjeavvik og eventuelle praktiske handelshindre. Fundamental-/vær-/sektordata er ikke del av historisk signalmodell. SSB-referanseuke er ikke publiseringsdato. Futures er indikatorer uten kontraktrullering, og produktspesifikk giring/risiko er ikke modellert. Ingen bakgrunnsscheduler og ingen vedvarende lagring av papirlogg på server.

## Kjør og test
```bash
pip install -r requirements.txt
streamlit run app.py
python -m unittest discover -s tests -p test_tracker.py
python -m unittest discover -s tests -p test_risk_engine.py
```
