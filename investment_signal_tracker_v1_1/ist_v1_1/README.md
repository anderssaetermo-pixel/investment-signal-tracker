# Investment Signal Tracker 1.1

## Hva er nytt?
- Kurert startunivers med aksjer fra USA, Europa og Asia samt råvare-futuresindikatorer.
- Rangering på tvers av valgte markeder basert på trend, momentum og volatilitet.
- Forklarbare signaler: KJØPSKANDIDAT, AVVENT og UNNGÅ / VURDER SALG.
- Enkel historisk test mot kjøp-og-hold. Signal ved dagslutt flyttes én dag frem før avkastning beregnes, for å unngå at signalet tjener på samme dags kursbevegelse.
- CSV-eksport og mulighet for egne tickere.

## Viktige presiseringer
- Dette er **ikke** en skanner av alle verdens børsnoterte instrumenter. Universet er en kurert startliste.
- Rangeringsscore er ikke forventet avkastning og ikke sannsynlighet for kursoppgang.
- Signalet er en teknisk screening, ikke en full fundamental kjøp/salg-anbefaling.
- Yahoo Finance via yfinance er en uoffisiell datatilgang. Data kan være forsinket, mangelfull, endret eller utilgjengelig. Kontroller lisensvilkår og egnethet før eventuell kommersiell bruk.
- Råvarefutures må håndteres med rullering/contango/backwardation før seriøs historisk analyse. Denne versjonen gjør ikke dette.
- Backtest er enkel og har begrensninger: ingen skatt, valuta, finansieringskostnad, markedsimpact eller fullstendig håndtering av corporate actions/universendringer. Ikke bruk resultatet som lønnsomhetsbevis.

## Oppdater appen fra iPhone/iPad
1. Last ned ZIP-filen og pakk den ut i Filer-appen.
2. Åpne GitHub i Safari og gå til repositoryet der den nåværende appen ligger.
3. For å unngå blandede gamle og nye filer: åpne **Add file → Upload files** og last opp de nye filene med samme mappestruktur. Overskriv `app.py`, `requirements.txt`, `README.md`, og innholdet i `src/` og `tests/`.
4. Kontroller at `app.py` ligger i roten av repositoryet, og at `src/` inneholder `__init__.py`, `universe.py`, `signal_engine.py` og `backtest.py`.
5. Commit endringene. Streamlit Cloud skal starte en ny deploy automatisk. Hvis ikke, åpne appens Manage app / Reboot.
6. Test ved å velge markeder og trykke «Oppdater data og ranger».

## Struktur
```text
app.py
requirements.txt
README.md
src/
  __init__.py
  universe.py
  signal_engine.py
  backtest.py
tests/
  test_signal_engine.py
```

## Lokal test (valgfritt)
```bash
pip install -r requirements.txt
pytest -q
```

## Videre prioritering
1. Kontroller live datadekning og feil for hvert instrument.
2. Legg til fundamentale data med tydelig datadato.
3. Legg til vær-/produksjonsdata for relevante råvarer.
4. Lag ekte walk-forward-validering og sammenlign med relevante benchmarks.
5. Først etter validering: kalibrer sannsynligheter og eventuelt kjøps-/salgsgrenser.
