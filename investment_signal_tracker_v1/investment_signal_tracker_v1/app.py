import streamlit as st
import yfinance as yf
import pandas as pd
from src.signal_engine import calculate_signal

st.set_page_config(page_title="Investment Signal Tracker", page_icon="📊", layout="wide")

st.title("Investment Signal Tracker")
st.caption("Versjon 1.0 · Regelbasert analyse · Kun til testing og læring")

st.warning(
    "Dette er et analyseverktøy under utvikling, ikke investeringsrådgivning. "
    "Signalene er enkle historiske indikatorer og er ikke dokumentert som lønnsomme."
)

PRESETS = {
    "Aksjer – USA": ["AAPL", "MSFT", "NVDA", "AMZN", "TSLA"],
    "Aksjer – Europa": ["ASML.AS", "NOVO-B.CO", "SAP.DE", "NESN.SW"],
    "Råvarer – futuresindikatorer": ["GC=F", "SI=F", "HG=F", "CL=F", "NG=F", "ZC=F", "KC=F"],
}

with st.sidebar:
    st.header("Analyse")
    category = st.selectbox("Velg marked", list(PRESETS.keys()))
    defaults = PRESETS[category]
    tickers_text = st.text_area(
        "Ticker-symboler (kommaseparert)",
        value=", ".join(defaults),
        help="Eksempler: AAPL, MSFT, GC=F, CL=F. Symbolene følger Yahoo Finance-format."
    )
    period = st.selectbox("Historikk", ["6mo", "1y", "2y", "5y"], index=1)
    run = st.button("Hent data og beregn signaler", type="primary", use_container_width=True)

tickers = list(dict.fromkeys(t.strip().upper() for t in tickers_text.split(",") if t.strip()))

st.subheader("Oversikt")
st.write(
    "Første modul analyserer prisutvikling alene. Værdata og selskapsregnskap er ikke koblet til ennå."
)

if run:
    if not tickers:
        st.error("Legg inn minst ett ticker-symbol.")
        st.stop()

    rows = []
    details = {}
    progress = st.progress(0, text="Henter markedsdata …")

    for i, ticker in enumerate(tickers):
        try:
            raw = yf.download(
                ticker,
                period=period,
                interval="1d",
                auto_adjust=True,
                progress=False,
                threads=False,
            )
            if raw is None or raw.empty:
                rows.append({"Ticker": ticker, "Status": "Ingen data"})
            else:
                # yfinance kan returnere MultiIndex-kolonner også for én ticker.
                close = raw["Close"]
                if isinstance(close, pd.DataFrame):
                    close = close.iloc[:, 0]
                close = close.dropna()
                result = calculate_signal(close)
                result["Ticker"] = ticker
                result["Status"] = "OK"
                rows.append(result)
                details[ticker] = close
        except Exception as exc:
            rows.append({"Ticker": ticker, "Status": f"Feil ved henting: {str(exc)[:100]}"})
        progress.progress((i + 1) / len(tickers), text=f"Behandler {ticker} …")

    progress.empty()
    results = pd.DataFrame(rows)

    if not results.empty:
        preferred = ["Ticker", "Signal", "Score", "Avkastning 20d", "Avkastning 60d",
                     "Volatilitet 20d", "Over/under SMA50", "Status"]
        results = results[[c for c in preferred if c in results.columns]]
        st.subheader("Signaler")
        st.dataframe(results, use_container_width=True, hide_index=True)

        st.subheader("Hva betyr signalet?")
        st.markdown(
            "- **Positivt:** positiv trend og/eller positivt momentum.\n"
            "- **Nøytralt:** indikatorene gir ikke et tydelig samlet utslag.\n"
            "- **Negativt:** svak trend og/eller negativt momentum.\n\n"
            "Score går fra -4 til +4. Den er en regelbasert oppsummering, ikke en sannsynlighet."
        )

        available = list(details.keys())
        if available:
            selected = st.selectbox("Se prisutvikling", available)
            chart = details[selected].rename("Justert sluttkurs").to_frame()
            st.line_chart(chart)
            st.caption(f"Siste tilgjengelige observasjon for {selected}: {details[selected].index[-1].date()}")

        csv = results.to_csv(index=False).encode("utf-8")
        st.download_button("Last ned resultater (CSV)", csv, "investment_signals.csv", "text/csv")
else:
    st.info("Velg marked og trykk «Hent data og beregn signaler» for å starte.")
    st.subheader("Ticker-eksempler")
    st.markdown(
        "- **Aksjer USA:** AAPL (Apple), MSFT (Microsoft), NVDA (Nvidia)\n"
        "- **Aksjer Europa:** ASML.AS, NOVO-B.CO, SAP.DE\n"
        "- **Råvareindikatorer:** GC=F (gull), CL=F (WTI-olje), HG=F (kobber), "
        "NG=F (naturgass), ZC=F (mais), KC=F (kaffe)"
    )
