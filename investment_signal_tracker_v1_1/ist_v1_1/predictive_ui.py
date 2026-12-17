"""Experimental forecasts stay separate from portfolio selection."""
import numpy as np
import pandas as pd
import streamlit as st
from tracker import ASSETS
from predictive import run


def panel(snap,expanded=False):
    with st.expander("Prediksjon · Kan aksjen slå OSEBX på 21 handelsdager?",expanded=expanded):
        st.caption("Modellen lærer fra kursene i Oslo-utvalget ditt. Anslagene er før kostnader og påvirker ikke kjøpssignalene.")
        if "_pred52" not in snap:
            if not expanded and not st.button("Tren og test på historiske kurser"):
                return
            with st.spinner("Trener på tidligere perioder og tester på senere kurser …"):
                try:
                    snap["_pred52"]=run(snap["prices"],snap["symbols"],snap["unadjusted"])
                except ValueError as exc:
                    st.info(str(exc))
                    return
        result=snap["_pred52"]
        log=result["log"]
        ci=result["ci"]
        m=log.mean(numeric_only=True)
        st.write(f"**{len(log)} separate testperioder** · {log.day.min():%d.%m.%Y} – {log.exit.max():%d.%m.%Y} · {int(m['n']*len(log)+.5):,} sammenligninger")
        st.caption(f"Siste trening per {result['date']:%d.%m.%Y} · {result['train']} perioder · {result['observations']:,} aksjeobservasjoner. Flere aksjer på samme dato er ikke uavhengige tester.")
        if ci[0]<=0 or len(log)<24:
            st.warning("Ingen klar forbedring mot grunnraten for å slå indeks. Bruk prognosene som en ekstra kontroll.")
        else:
            st.info("Modellen hadde lavere Brier-feil enn grunnraten i denne testen. Dette dokumenterer ikke lønnsomhet etter kostnader.")
        st.markdown("**Historisk feil · lavere er bedre**")
        st.write(f"Slå OSEBX · modell {m.beat:.4f} · historisk grunnrate {m.base:.4f}")
        st.write(f"Oppgang · modell {m.up:.4f} · dagens metode {m.old:.4f} · historisk grunnrate {m.naive:.4f}")
        st.write(f"Avvik i meravkastning · modell {100*m.mae:.2f} pp · dagens metode {100*m.old_mae:.2f} pp · nullestimat {100*m.zero_mae:.2f} pp")
        st.caption(f"95 % intervall for reduksjon i Brier-feil mot grunnraten for å slå OSEBX [{ci[0]:+.4f}, {ci[1]:+.4f}]. Avvik i meravkastning er gjennomsnittlig absoluttfeil i prosentpoeng.")
        current=result["live"].copy()
        if not snap["demo"] and not 1<=(pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()-result["date"]).days<=4:
            st.warning("Utdatert eller uavsluttet kursdag. Oppdater kursene for å vise nye prognoser.")
        else:
            st.markdown("**Anslag per aksje · neste 21 handelsdager**")
            current.insert(1,"Selskap",current.Ticker.map(lambda s:ASSETS[s][0]))
            current=current.sort_values("Slå OSEBX",ascending=False)
            st.dataframe(current.round(4),hide_index=True,width="stretch",column_config={
                "Oppgang":st.column_config.NumberColumn(format="percent"),
                "Slå OSEBX":st.column_config.NumberColumn(format="percent"),
                "Mot indeks (pp)":st.column_config.NumberColumn(format="%.2f"),
                "Dagens metode (pp)":st.column_config.NumberColumn(format="%.2f")})
            st.caption("Oppgang og å slå indeks er separate sannsynligheter. En aksje kan falle mindre enn indeksen. Anslått meravkastning beregnes separat og kan ha motsatt fortegn.")
            current["Kursdato"]=str(result["date"].date())
            current["Demo"]=snap["demo"]
            st.download_button("Last ned prognosene",current.to_csv(index=False).encode("utf-8-sig"),"oslo_21d.csv")
        with st.expander("Hvor godt traff sannsynlighetene?"):
            cal=result["calibration"]
            bins=pd.cut(cal.p,[0,.4,.45,.5,.55,.6,1],include_lowest=True)
            rows=[]
            for band,d in cal.groupby(bins,observed=True):
                rows.append({"Anslag":str(band),"Perioder":d.day.nunique(),"Observasjoner":len(d),
                    "Anslått (%)":100*np.average(d.p,weights=d.weight),
                    "Slo OSEBX (%)":100*np.average(d.actual,weights=d.weight)})
            st.dataframe(pd.DataFrame(rows).round(1),hide_index=True)
            st.caption("Sammenlign modellens anslag med andelen som faktisk slo OSEBX. Hver testdato har samlet lik vekt.")
            st.write("To logistiske regresjoner estimerer oppgang og overprestasjon. En egen lineær regresjon med regularisering estimerer meravkastning. Modellen bruker relativt momentum, volatilitet, fall fra topp og avstand til trend. Ekstrem meravkastning begrenses til ±50 prosentpoeng ved trening.")
            st.write("Minst 24 tidligere perioder før første test. Fra neste sluttkurs til 21 handelsdager senere. Hele markedet holdes utenfor treningen på hver testdato. Bare avsluttede utfall brukes. Grunnraten er historisk treffandel uten aksjespesifikke signaler.")
            st.caption(f"Sammenligningen gjelder felles datadekning. {result['skipped']} testperioder utelatt etter oppvarming og {int(log.missing.sum())} manglende eller usikre utfall i de brukte periodene. Dagens selskapsutvalg, manglende avnoteringer og utelatte kurshopp over 60 % kan gi skjevheter. Intervallet er et omtrentlig blokkbootstrap med tre perioder per blokk. Nyheter, regnskap og kostnader er utelatt.")
            st.download_button("Last ned testhistorikk",log.to_csv(index=False).encode('utf-8-sig'),"oslo_test_21d.csv")
