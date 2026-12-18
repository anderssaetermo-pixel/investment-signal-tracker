"""Experimental forecasts stay separate from portfolio selection."""
import numpy as np
import pandas as pd
import streamlit as st
from tracker import ASSETS
from predictive import run,roundtrip


def panel(snap,expanded=False):
    with st.expander("Prediksjon · Kan aksjen slå OSEBX på 21 handelsdager?",expanded=expanded):
        amount,hurdle=roundtrip(st.session_state.get("plan5_saved",{}))
        if hurdle is None or hurdle>=1:
            st.info("Velg et positivt beløp per plass som dekker kostnadene under Nytt forslag.")
            return
        st.caption(f"Nettogevinst betyr at avkastningen overstiger {hurdle:.2%} ved {amount:,.0f} kr per aksjeposisjon. "
                   "Kjøp og salg beregnes ved samme beløp før skatt. Endre satser under Nytt forslag. Øvrige anslag er før kostnader.")
        if snap["demo"]:
            st.warning("Syntetiske kurser. Resultatene sier ingenting om faktisk lønnsomhet.")
        if snap.get("_pred_cost")!=hurdle:
            snap.pop("_pred52",None)
        if "_pred52" not in snap:
            if not expanded and not st.button("Tren og test på historiske kurser"):
                return
            with st.spinner("Trener på tidligere perioder og tester på senere kurser …"):
                try:
                    snap["_pred52"]=run(snap["prices"],snap["symbols"],snap["unadjusted"],hurdle=hurdle)
                    snap["_pred_cost"]=hurdle
                except ValueError as exc:
                    st.info(str(exc))
                    return
        result=snap["_pred52"]
        log=result["log"]
        ci=result["ci"]
        m=log.mean(numeric_only=True)
        st.write(f"**{len(log)} separate testperioder** · {log.day.min():%d.%m.%Y} – {log.exit.max():%d.%m.%Y} · {int(m['n']*len(log)+.5):,} sammenligninger")
        st.caption(f"Siste trening per {result['date']:%d.%m.%Y} · {result['train']} perioder · {result['observations']:,} aksjeobservasjoner. Flere aksjer på samme dato er ikke uavhengige tester.")
        st.markdown("**Dekket gevinsten kjøp og salg?**")
        st.write(f"I gjennomsnitt anslo modellen {m.net_mean:.1%} sannsynlighet for nettogevinst. Faktisk andel var {m.net_actual:.1%}. Hver testdato teller likt.")
        low,high=result["net_ci"]
        st.caption(f"Brier-feil for nettogevinst · modell {m.net_error:.4f} · historisk grunnrate {m.net_base:.4f} · 95 % intervall for forbedring [{low:+.4f}, {high:+.4f}].")
        if low<=0 or len(log)<24:
            st.warning("Nettoprognosen har ikke vist en klar fordel mot historisk grunnrate. Høy treffandel alene kan skjule store tap.")
        else:
            st.info("Lavere feil for nettogevinst i denne testen. Gevinstens størrelse og tapsrisiko må vurderes separat.")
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
            current=current.sort_values("Nettogevinst",ascending=False)
            st.dataframe(current.round(4),hide_index=True,width="stretch",column_config={
                "Nettogevinst":st.column_config.NumberColumn(format="percent"),
                "Oppgang":st.column_config.NumberColumn(format="percent"),
                "Slå OSEBX":st.column_config.NumberColumn(format="percent"),
                "Mot indeks (pp)":st.column_config.NumberColumn(format="%.2f"),
                "Dagens metode (pp)":st.column_config.NumberColumn(format="%.2f")})
            st.caption("Oppgang og å slå indeks er separate sannsynligheter. En aksje kan falle mindre enn indeksen. Anslått meravkastning beregnes separat og kan ha motsatt fortegn.")
            current["Kostnadsgrense (%)"]=100*hurdle
            current["Kursdato"]=str(result["date"].date())
            current["Demo"]=snap["demo"]
            st.download_button("Last ned prognosene",current.to_csv(index=False).encode("utf-8-sig"),"oslo_21d.csv")
        with st.expander("Hvor godt traff sannsynlighetene?"):
            cal=result["calibration"]
            target=st.radio("Sjekk treffsikkerhet",["Nettogevinst","Slå OSEBX"],horizontal=True,key="pred_check")
            if target=="Nettogevinst":
                cal=cal.assign(p=cal.net,actual=cal.profit)
            bins=pd.cut(cal.p,[0,.4,.45,.5,.55,.6,1],include_lowest=True)
            rows=[]
            for band,d in cal.groupby(bins,observed=True):
                rows.append({"Anslag":str(band),"Perioder":d.day.nunique(),"Observasjoner":len(d),
                    "Anslått (%)":100*np.average(d.p,weights=d.weight),
                    "Faktisk (%)":100*np.average(d.actual,weights=d.weight)})
            st.dataframe(pd.DataFrame(rows).round(1),hide_index=True)
            st.caption("Sammenlign modellens anslag med andelen som oppfylte valgt mål. Hver testdato har samlet lik vekt.")
            st.write("Tre logistiske regresjoner estimerer oppgang, nettogevinst og overprestasjon. Nettosannsynlighet begrenses til sannsynligheten for oppgang. En egen lineær regresjon med regularisering estimerer meravkastning. Modellen bruker relativt momentum, volatilitet, fall fra topp og avstand til trend. Ekstrem meravkastning begrenses til ±50 prosentpoeng ved trening.")
            st.write("Minst 24 tidligere perioder før første test. Fra neste sluttkurs til 21 handelsdager senere. Hele markedet holdes utenfor treningen på hver testdato. Bare avsluttede utfall brukes. Grunnraten er historisk treffandel uten aksjespesifikke signaler.")
            st.caption(f"Sammenligningen gjelder felles datadekning. {result['skipped']} testperioder utelatt etter oppvarming og {int(log.missing.sum())} manglende eller usikre utfall i de brukte periodene. Dagens selskapsutvalg, manglende avnoteringer og utelatte kurshopp over 60 % kan gi skjevheter. Intervallet er et omtrentlig blokkbootstrap med tre perioder per blokk. Nyheter og regnskap er utelatt. Kostnadsgrensen er fast gjennom testen og tar ikke hensyn til individuelle posisjonsvekter.")
            st.download_button("Last ned testhistorikk",log.to_csv(index=False).encode('utf-8-sig'),"oslo_test_21d.csv")
