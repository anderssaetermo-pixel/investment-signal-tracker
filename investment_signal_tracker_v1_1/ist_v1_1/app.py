import streamlit as st
import yfinance as yf
import pandas as pd
from datetime import date

from src.universe import UNIVERSE, all_symbols
from src.signal_engine import rank_universe
from src.backtest import backtest_long_only

st.set_page_config(page_title="Investment Signal Tracker", page_icon="📈", layout="wide")
st.title("Investment Signal Tracker")
st.caption("Versjon 1.1 · Global kandidatoversikt · Regelbasert analyse")
st.warning("Dette er et eksperimentelt analyseverktøy. Score er ikke sannsynlighet for oppgang, og signalene er ikke dokumentert lønnsomme. Ikke bruk dem alene til investeringer.")

@st.cache_data(ttl=3600, show_spinner=False)
def load_prices(symbols: tuple, period: str = "2y"):
    data = yf.download(list(symbols), period=period, interval="1d", auto_adjust=True,
                       progress=False, group_by="ticker", threads=True)
    if data is None or data.empty:
        return pd.DataFrame()
    if isinstance(data.columns, pd.MultiIndex):
        pieces = {}
        for sym in symbols:
            try:
                frame = data[sym]
                if "Close" in frame:
                    pieces[sym] = frame["Close"]
            except Exception:
                continue
        return pd.DataFrame(pieces).dropna(how="all")
    # Single-symbol fallback
    if "Close" in data:
        return data[["Close"]].rename(columns={"Close": symbols[0]})
    return pd.DataFrame()

with st.sidebar:
    st.header("Univers")
    groups = st.multiselect("Markeder og aktivaklasser", list(UNIVERSE), default=list(UNIVERSE))
    custom = st.text_input("Legg til tickere (valgfritt)", placeholder="f.eks. OR.PA, MAERSK-B.CO")
    period = st.selectbox("Historikk", ["1y", "2y", "5y"], index=1)
    refresh = st.button("Oppdater data og ranger", type="primary", use_container_width=True)
    st.caption("Data: Yahoo Finance via yfinance. Kan være forsinket, ufullstendig eller utilgjengelig.")

names = {}
for group in groups:
    names.update(UNIVERSE[group])
for sym in [x.strip().upper() for x in custom.split(",") if x.strip()]:
    names[sym] = sym
symbols = tuple(names.keys())

if "ranking" not in st.session_state:
    st.session_state.ranking = None
    st.session_state.prices = None
    st.session_state.errors = {}

if refresh:
    if not symbols:
        st.error("Velg minst ett univers eller legg inn tickere.")
    else:
        with st.spinner(f"Henter data for {len(symbols)} instrumenter …"):
            prices = load_prices(symbols, period)
            if prices.empty:
                st.error("Fikk ingen kursdata. Prøv igjen senere eller reduser antall tickere.")
            else:
                ranking, errors = rank_universe(prices, names)
                st.session_state.ranking = ranking
                st.session_state.prices = prices
                st.session_state.errors = errors

ranking = st.session_state.ranking
prices = st.session_state.prices
if ranking is None:
    st.info("Velg markeder i menyen og trykk «Oppdater data og ranger». Første nedlasting kan ta litt tid.")
    st.subheader("Hva appen rangerer")
    st.markdown("- Trend over 50 og 200 handelsdager\n- Momentum over 20, 63 og 126 handelsdager\n- Historisk volatilitet\n- Risikojustert momentum som rangeringsmål\n- Enkel historisk test mot kjøp-og-hold")
else:
    st.caption(f"Sist tilgjengelige datadato: {pd.to_datetime(ranking['Dato']).max().date()} · {len(ranking)} instrumenter med tilstrekkelige data")
    top = ranking.head(10)
    c1, c2, c3 = st.columns(3)
    c1.metric("Instrumenter analysert", len(ranking))
    c2.metric("Kjøpskandidater", int((ranking.Signal == "KJØPSKANDIDAT").sum()))
    c3.metric("Unngå / vurder salg", int((ranking.Signal == "UNNGÅ / VURDER SALG").sum()))

    st.subheader("Høyest rangerte kandidater")
    display = ranking.copy()
    for col in ["Momentum 20d", "Momentum 63d", "Momentum 126d", "Volatilitet 63d"]:
        display[col] = display[col].map(lambda x: f"{x:.1%}")
    display["Rangeringsscore"] = display["Rangeringsscore"].map(lambda x: f"{x:.3f}")
    display["Siste kurs"] = display["Siste kurs"].map(lambda x: f"{x:,.2f}")
    st.dataframe(display[["Ticker", "Navn", "Signal", "Score", "Rangeringsscore", "Momentum 63d", "Momentum 126d", "Volatilitet 63d", "Dato"]],
                 use_container_width=True, hide_index=True)

    st.subheader("Undersøk et instrument")
    selected = st.selectbox("Velg ticker", ranking.Ticker.tolist())
    row = ranking.loc[ranking.Ticker == selected].iloc[0]
    st.write(f"**{row['Navn']} ({selected})** — {row['Signal']}")
    a, b, c, d = st.columns(4)
    a.metric("Score", f"{int(row['Score'])}/4")
    b.metric("Momentum 126d", f"{row['Momentum 126d']:.1%}")
    c.metric("Volatilitet 63d", f"{row['Volatilitet 63d']:.1%}")
    d.metric("Kurs", f"{row['Siste kurs']:,.2f}")
    if prices is not None and selected in prices:
        st.line_chart(prices[selected].dropna().rename("Justert sluttkurs"))
        try:
            bt = backtest_long_only(prices[selected].dropna())
            st.subheader("Historisk test – enkel trendstrategi")
            st.caption(f"Periode {bt['Start']} til {bt['Slutt']}. Signal fra dagslutt brukes først fra neste handelsdag. Antatt kostnad: 0,10 % ved posisjonsendring.")
            metrics = []
            for label in ["Strategi", "Kjøp og hold"]:
                for metric, value in bt[label].items():
                    metrics.append({"Måltall": metric, label: f"{value:.1%}" if metric in ["Totalavkastning", "Årlig avkastning (CAGR)", "Årlig volatilitet", "Maks. fall"] else f"{value:.2f}"})
            st.write("Strategi og referanse er beregnet på samme periode; historisk test er ikke en garanti for fremtidig resultat.")
            st.json(bt)
        except Exception as exc:
            st.info(f"Historisk test ikke tilgjengelig: {exc}")

    if st.session_state.errors:
        with st.expander(f"Tickere uten analyseresultat ({len(st.session_state.errors)})"):
            st.write(st.session_state.errors)
    csv = ranking.to_csv(index=False).encode("utf-8")
    st.download_button("Last ned rangeringen (CSV)", csv, "investment_signal_ranking.csv", "text/csv")

st.divider()
st.caption("Begrensninger: Kurert startunivers, ikke hele verdensmarkedet. Ingen værdata, regnskapsdata, nyheter eller sannsynlighetskalibrering i denne versjonen. Råvaresymboler er futuresprisindikatorer; appen modellerer ikke rullering av futureskontrakter.")
