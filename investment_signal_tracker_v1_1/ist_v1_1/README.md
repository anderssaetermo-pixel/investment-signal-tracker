# Investment Signal Tracker 2.0

Personlig, gratis forskningsapp for Streamlit Community Cloud. Ingen API-nøkler eller ordre. Dagskurser oppdateres på forespørsel, caches i én time. Demo har tydelig merking og syntetiske priser.

## Bruk
1. Åpne den eksisterende Streamlit-appen. Velg markeder i sidepanelet og hent markedsdata.
2. Markedsoversikt rangerer et kurert globalt univers på teknisk trend/momentum/risiko. Score er ikke sannsynlighet, avkastning eller personlig investeringsråd.
3. Instrument viser kurs/trend og kan hente nyhetslenker. Ingen automatisk sentiment.
4. Selskaper henter inntil 12 finansielle øyeblikksbilder per klikk. Krever minst tre av fem nøkkeltall for separat heuristisk kombinert score. Regnskap er ikke point-in-time og brukes ikke i historiske tester.
5. Vær og lag henter Open-Meteo-prognoser og historisk vær for representative koordinater. Historisk lagkorrelasjon (vær/råvare og råvare/aksje) er utforskende; ingen integrert værbasert handelsscore.
6. Portefølje simulerer valgt aksje-/ETF-univers i NOK, månedlig rebalansering og kontantandel. Ekskluderer futures, ukjente valutakurser, skatt og short. Kostnader kan justeres. Referansen er likt vektet kjøp-og-hold før kostnader.
7. Modellkontroll trener en enkel logistisk modell på prisindikatorer (5, 21 eller 63 handelsdager). Historiske testvinduer har horisontbuffer; sammenlignes med historisk basisrate via Brier-feil. Sannsynlighet skjules når Brier ikke slår basisrate. Ikke en verifisert eller kalibrert handelsprognose.

8. Papirlogg eksporterer tidsstemplede signaler som CSV, og kan importere dem senere for måling av faktiske prisutfall. Ingen konto eller lagring av porteføljedata på server.

## Kilder
- Yahoo Finance via uoffisiell yfinance, https://ranaroussi.github.io/yfinance/
- Open-Meteo https://open-meteo.com/en/docs og https://open-meteo.com/en/docs/historical-weather-api
- Personlig forskning: kontroller leverandørens lisensvilkår. Ikke kommersiell redistribusjon uten rettigheter.

## Begrensninger
Kurert univers, ikke skann av alle børser. Kurs- og valutadekning kan variere; gamle data utelates fra rangeringen. Markedskalendere varierer; simulering bruker felles sluttdatoer. Brøkdeler av aksjer antas mulig. Fremtidig lønnsomhet er ukjent; modell- og strategivalg, overlevelsesbias, endrede markedsregimer og manglende kostnader kan gi misvisende resultater. Futures-serier er indikatorer uten modellert rullering. Historiske værdata er ikke historiske prognoser. Vær og fundamentale data er separate forskningsmoduler. Ingen bakgrunnsscheduler, automatisk handel eller betalt AI-API.

## Kjør lokalt
```bash
pip install -r requirements.txt
streamlit run app.py
python -m unittest discover -s tests -p 'test_tracker.py'
```
