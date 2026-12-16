# Investment Signal Tracker 1.0

En enkel, regelbasert prototype for å analysere historiske priser på aksjer og råvareindikatorer.

## Dette inneholder versjon 1.0
- Henter historiske dagskurser fra Yahoo Finance via `yfinance`.
- Beregner 20- og 60-dagers momentum, 20-dagers annualisert volatilitet og glidende gjennomsnitt.
- Gir et forklarbart signal: Positivt, Nøytralt eller Negativt.
- Eksporterer resultatene til CSV.

## Viktige begrensninger
- Signalene er **ikke** sannsynligheter og er ikke dokumentert som lønnsomme.
- Ingen værdata, regnskapsdata, nyheter eller makrodata er koblet til.
- Yahoo Finance-data kan være forsinket, endres eller være utilgjengelig. Dette er en prototype, ikke en lisensiert markedsdatatjeneste.
- Futures-symboler som `GC=F` og `CL=F` er prisindikatorer. Appen handler ikke futures og modellerer ikke futuresrullering.
- Ikke bruk signalene alene til å ta investeringsbeslutninger.

## Publisering fra iPhone/iPad (uten lokal programmering)

1. Last ned og pakk ut ZIP-filen.
2. Opprett/logg inn på GitHub i Safari: https://github.com
3. Opprett et nytt repository med navnet `investment-signal-tracker`. Velg **Public** (nødvendig for enklest gratis publisering) og opprett repoet.
4. I repoet velger du **Add file → Upload files**. Last opp innholdet i prosjektmappen, slik at `app.py`, `requirements.txt`, `src/` og `tests/` ligger i roten av repoet. Ikke last opp ZIP-filen som én fil.
5. Åpne https://share.streamlit.io/ og logg inn med GitHub.
6. Velg **Create app**, velg repoet `investment-signal-tracker`, branch `main` og hovedfil `app.py`.
7. Trykk **Deploy**. Første oppstart kan ta noen minutter.

Hvis GitHub-opplasting av flere mapper er vanskelig i mobilnettleseren, kan vi ta det som et eget trinn. Ikke endre kode for hånd.

## Lokal test (valgfritt, ikke nødvendig for iPhone-bruk)
```bash
pip install -r requirements.txt
streamlit run app.py
pytest -q
```

## Prosjektstruktur
```text
investment_signal_tracker/
├── app.py
├── requirements.txt
├── README.md
├── src/
│   ├── __init__.py
│   └── signal_engine.py
└── tests/
    └── test_signal_engine.py
```

## Neste utviklingstrinn
1. Kontrollere at appen publiseres og at datainnhenting fungerer.
2. Legge til værdata via Open-Meteo for en avgrenset råvare.
3. Lagre historiske observasjoner og bygge en enkel backtest uten fremtidslekkasje.
4. Først deretter utvide universet og teste om signalene gir merverdi etter kostnader.
