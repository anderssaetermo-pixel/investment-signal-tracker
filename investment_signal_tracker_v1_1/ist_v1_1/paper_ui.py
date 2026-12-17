"""Streamlit presentation for ranked and trend portfolios."""
import pandas as pd
from paper_builder import paper, ranked_paper


def show_paper(snap,capital,markets,cfg,rank=None,signal_area=None,details=None):
    import streamlit as st
    from portfolio_tracking import render_proposal_save
    from research_ui import show_risk
    ranked=rank is not None
    if ranked:
        st.subheader("Rangert papirforslag")
        st.caption("Tekniske kjøpskandidater med minst 10 samlede poeng og målt medianomsetning på minst 1 mill. NOK. "
                   "Høyest samlet poengsum velges først. Ledige plasser forblir kontanter. Ingen modellgodkjenning eller ordre.")
        if not markets:
            st.info("Velg minst ett aksjemarked eller ETF.")
            return
    else:
        st.subheader("Trendbasert papirportefølje · Oslo Børs")
        st.warning("Trendregelen har ligget bak kjøp og hold i Oslo-testen. Ingen modellgodkjenning eller automatisk handel.")
        if 'Oslo Børs' not in markets:
            st.info("Ta med Oslo Børs i skanningen og i byggerens markedsvalg.")
            return
    try:
        today=pd.Timestamp.now(tz='UTC').date()
        trades,excluded,cash,count,budget=(ranked_paper(snap,rank,markets,capital,cfg,today) if ranked
                                           else paper(snap,capital,cfg,today))
    except ValueError as exc:
        st.warning(str(exc))
        return
    if ranked and signal_area is not None:
        from decisions import show_decisions
        from relative import candidate_costs
        with signal_area:
            st.caption(f"Papirportefølje · {capital:,.0f} kr · maks {cfg['max_positions']} aksjer · {cfg['cash_pct']} % reserve")
            show_decisions(snap,rank,markets,cfg['max_risk'],(trades,excluded),details,costs=candidate_costs(trades,cfg,snap,rank,budget))
    a,b,c,d=st.columns(4)
    a.metric("Tekniske kjøpssignaler",count)
    b.metric("Papirposisjoner",len(trades))
    c.metric("Ramme per plass",f"{budget:,.0f} kr")
    d.metric("Kontanter igjen",f"{cash:,.2f} kr")
    if trades.empty:
        if not count:
            st.info("Ingen tekniske kjøpssignaler i valgt marked.")
        else:
            st.info("Ingen posisjoner. " + " · ".join(f"{reason} ({n})" for reason,n in excluded["Årsak"].value_counts().items()))
    else:
        if ranked:
            st.caption("Prøveforslag basert på poeng, uten dokumentert meravkastning. Vurder på nytt etter fem handelsdager.")
        dates=trades["Kursdato"].value_counts()
        st.write("**Kursdato per forslag**  " + " · ".join(f"{day} ({n} stk.)" for day,n in dates.items()))
        table=trades.drop(columns=["Demo","Regel","Tidshorisont"])
        if ranked:
            cols=["Ticker","Navn","Antall","Referansekurs NOK","Beløp NOK","Vekt","Kursdato","Samlet","Nyhetspoeng"]
            table=table[cols+[c for c in table if c not in cols]].round({"Samlet":2,"Teknisk":2,"Nyhetspoeng":2})
        st.dataframe(table,hide_index=True,column_config={"Vekt":st.column_config.NumberColumn(format="percent")})
        if ranked:
            with st.expander("Hvorfor akkurat disse?"):
                for t in trades.itertuples():
                    st.write(f"**{t.Navn}** · {t.Teknisk:.2f} tekniske poeng · {t.Nyhetspoeng:+.2f} nyhetspoeng · risiko {t.Risiko.lower()}")
        st.caption(f"Estimert kjøpskostnad {trades['Kostnad NOK'].sum():.2f} kr. Hele aksjer til siste sluttkurs. Faktisk neste handelspris kan avvike. Følg opp under Kjøp og salg.")
        show_risk(snap['prices'],trades)
        st.download_button("Eksporter papirforslag",trades.to_csv(index=False).encode('utf-8-sig'),"papirforslag.csv")
        render_proposal_save(trades,capital,snap['demo'])
    if not excluded.empty:
        with st.expander("Utelatte kandidater",expanded=trades.empty):
            st.dataframe(excluded,hide_index=True)
