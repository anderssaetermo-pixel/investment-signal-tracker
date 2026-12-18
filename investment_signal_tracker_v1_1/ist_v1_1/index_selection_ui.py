"""Index-first long-term research, isolated from the trading signals."""
import json
import pandas as pd
import streamlit as st
from index_selection import run,MONTHS
from predictive import gain_ci
from tracker import ASSETS


def render(snap):
    cfg=st.session_state.get("plan5_saved",{})
    st.subheader("Er aksjevalgene bedre enn indeks?")
    st.caption("Oslo Børs · OSEBX før fondskostnader · en egen test av langsiktige aksjevalg")
    members=snap.get("members")
    if members:
        st.caption(f"Historisk medlemsfil · {len(members)} selskaper · medlemskap vurderes på hver signaldato.")
    else:
        st.caption("Dagens utvalg. Avnoterte selskaper og tidligere indeksmedlemmer kan mangle.")
    prices=snap["prices"]
    if "OSEBX.OL" in prices:
        idx=prices["OSEBX.OL"].dropna()
        if len(idx):
            st.caption(f"OSEBX · {idx.index[0]:%d.%m.%Y} – {idx.index[-1]:%d.%m.%Y} · {len(idx):,} kurser. Velg opptil 30 år i Skannerinnstillinger og trykk Oppdater kurser.")
    with st.expander("Datadekning og manglende kursdager"):
        if st.button("Vis dekningsrapport"):
            snap["_coverage56"]=True
        if snap.get("_coverage56"):
            from oslo_history import coverage
            series,holes=coverage(snap)
            if not series.empty:
                internal=holes[holes.Dekning=="Innenfor indeksserien"]
                st.write(f"**{len(series)} instrumenter** · {int(series['Justerte kurser'].gt(0).sum())} med justert historikk · {len(internal)} mulige hull innenfor OSEBX-serien")
                st.caption("En mulig mangeldag har minst én Oslo-kurs og mangler OSEBX. Noteringspauser, særskilte handelsdager og kildefeil kan gi avvik. Aksjehull telles fra første til siste tilgjengelige kurs.")
                st.dataframe(series,hide_index=True)
                st.download_button("Last ned dekning per selskap",series.to_csv(index=False,sep=";").encode("utf-8-sig"),"dekning.csv")
                if not holes.empty:
                    st.dataframe(internal,hide_index=True)
                    st.download_button("Last ned manglende indeksdager",holes.to_csv(index=False,sep=";").encode("utf-8-sig"),"indeksdager.csv")
    a,b,c=st.columns(3)
    h=a.selectbox("Horisont",list(MONTHS),index=2,format_func=lambda n:f"{MONTHS[n]} måneder",key="long_h")
    active=b.slider("Maks i enkeltaksjer (%)",5,100,30,5,key="long_share")
    slots=c.number_input("Antall plasser",1,10,3,key="long_slots")
    st.caption(f"Testbeløp {cfg.get('capital',25000):,.0f} kr · kurtasje minst {cfg.get('fee',29):.2f} kr eller {cfg.get('rate',0):.3f} % · spread {cfg.get('spread',.15):.3f} %. Endres i Nytt forslag.")
    from market_controls import render as controls
    if not snap["demo"]:
        controls(h,cfg,active,slots)
    if snap["demo"]:
        st.warning("Syntetiske kurser. Ingen konklusjon om faktisk lønnsomhet.")
    key=json.dumps(["5.6.3",h,active,slots,cfg],sort_keys=True,default=str)
    cached=snap.get("_long55")
    if not cached or cached[0]!=key:
        with st.spinner("Tester aksjevalgene mot OSEBX på senere kursdata …"):
            try:
                cached=(key,run(snap,h,cfg,active,slots))
            except ValueError as error:
                st.info(str(error))
                return
            snap["_long55"]=cached
    result=cached[1]
    d=result["log"]
    live=result["live"]
    picked=live[live.picked]
    n=len(d)
    count=int(d.picks.sum())
    invested=int(d.picks.gt(0).sum())
    wins=int(d.delta.gt(0).sum())
    stale=not 1<=(pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()-result["date"]).days<=4
    if stale and not snap["demo"]:
        st.warning("Kursene er utdaterte eller kursdagen er uavsluttet. Oppdater før du vurderer kandidatene.")
    if not result["passed"] or stale:
        st.info("Indeks er utgangspunktet. Testen gir ikke tilstrekkelig grunnlag for å anbefale enkeltaksjer nå.")
    elif picked.empty:
        st.info("Ingen aksjer passerer begge kravene nå. Hele testbeløpet følger indeks.")
    else:
        st.success("Aksjevalgene passerte den historiske kontrollen. Se usikkerheten før du vurderer å avvike fra indeks.")
    a,b,c=st.columns(3)
    a.metric("Slo indeks",f"{wins} av {n}")
    b.metric("Snitt mot indeks",f"{100*d.delta.mean():+.2f} pp")
    c.metric("Svakest mot indeks",f"{100*d.delta.min():+.2f} pp")
    st.write(f"**{int(d.combined.gt(0).sum())} av {n} perioder i pluss** · {int(d.wins.sum())} av {count} aksjevalg slo indeks etter kostnader.")
    st.caption(f"{d.entry.min():%d.%m.%Y} – {d.exit.max():%d.%m.%Y} · {invested} perioder med aksjevalg · {n-invested} med kun indeks · {result['missing']} utelatt etter oppvarming. Hver periode måles separat.")
    st.write(f"Snitt per periode · indeks med aksjevalg **{d.combined.mean():+.2%}** · kun OSEBX **{d.index_return.mean():+.2%}**")
    extra=result["extra"]
    if not extra.empty:
        with st.expander(f"Kontroll med observerte kjøps- og sluttkurser · {len(extra)} ekstra "+("periode" if len(extra)==1 else "perioder")):
            combined=pd.concat([d,extra],ignore_index=True)
            st.write(f"**{int(combined.delta.gt(0).sum())} av {len(combined)} slo indeks** · snitt {100*combined.delta.mean():+.2f} pp mot OSEBX.")
            st.caption("Samme valg og trening. Kun kravet om mellomliggende indekskurser er fjernet i denne kontrollen. Ingen kurser er fylt inn. Resultatet endrer ikke hovedtesten.")
            st.dataframe(extra,hide_index=True,column_config={"day":"Signal","entry":"Kjøp","exit":"Slutt","names":"Aksjer",
                "index_return":st.column_config.NumberColumn("OSEBX",format="percent"),
                "combined":st.column_config.NumberColumn("Kombinert",format="percent"),
                "delta":st.column_config.NumberColumn("Forskjell",format="percent")})
    if result["missing"]:
        st.caption(f"Kontrollen stopper fordi {result['missing']} perioder mangler. Se årsakene under «Kontroller hvert aksjevalg og resultat».")
    if n>=12:
        low,high=gain_ci(d.delta)
        bl,bh=gain_ci(d.gain)
        st.caption(f"Omtrentlig 95 % intervall · meravkastning [{low*100:+.2f}, {high*100:+.2f}] pp · forbedring i Brier-feil [{bl:+.4f}, {bh:+.4f}].")
        if low<=0 or bl<=0:
            st.caption("Begge intervallene må ligge helt over null for at modellen skal ha støtte for både utvalget og sannsynlighetene.")
    if invested<12:
        st.caption("Kravet er minst 12 separate perioder med aktive valg."+
                   (" Ti års historikk er for kort til dette på ett års horisont." if h==252 else ""))
    if not stale or snap["demo"]:
        st.markdown(f"#### Kandidater til vurdering · {result['date']:%d.%m.%Y}")
        share=result["share"]
        st.write(f"**Simulering** · {1-share*len(picked):.1%} indeks · {len(picked)} av {slots} plasser à {share:.1%} · {result['amount']:,.0f} kr per plass")
        st.caption(f"Modellanslag etter {result['cost']:.2%} samlet kjøps- og salgskostnad. Krever over 50 % anslått sjanse til å slå OSEBX og positiv anslått meravkastning. Sannsynlighetene er usikre.")
        def show(frame):
            table=frame[["Ticker","beat","edge","up","sector"]].copy()
            table.insert(1,"Selskap",table.Ticker.map(lambda s:members[s]["name"] if members else ASSETS[s][0]))
            table["edge"]*=100
            st.dataframe(table,hide_index=True,column_config={
                "beat":st.column_config.NumberColumn("Slå OSEBX",format="percent"),
                "edge":st.column_config.NumberColumn("Mot indeks (pp)",format="%.2f"),
                "up":st.column_config.NumberColumn("Gevinst",format="percent"),"sector":"Sektor"})
        if picked.empty:
            st.write("Ingen kvalifiserte kandidater.")
        else:
            show(picked)
        with st.expander("Se hele rangeringen"):
            show(live)
    with st.expander("Kontroller hvert aksjevalg og resultat"):
        if result["skipped"]:
            st.caption("Utelatte perioder etter oppvarming")
            st.dataframe(pd.DataFrame(result["skipped"],columns=["Signal","Årsak"]),hide_index=True)
        log=d[["day","entry","exit","names","combined","index_return","delta"]].copy()
        log.columns=["Signal","Kjøp","Slutt","Aksjer","Kombinert","OSEBX","Forskjell"]
        st.dataframe(log,hide_index=True,column_config={s:st.column_config.NumberColumn(format="percent") for s in log.columns[-3:]})
        st.download_button("Last ned historiske valg",d.to_csv(index=False,sep=";",decimal=",").encode("utf-8-sig"),f"indeks_{h}d.csv")
    with st.expander("Krav og begrensninger"):
        st.write("Hver test starter ved neste sluttkurs. Treningen bruker minst 24 månedlige startdatoer med avsluttede utfall. Treningsperiodene kan overlappe. Testperiodene overlapper ikke. Ingen fasit brukes til å erstatte valgte aksjer med manglende utfall.")
        st.write("Kontrollen krever minst 12 perioder med aksjevalg, ingen utelatte testperioder og positiv nedre grense både for gjennomsnittlig meravkastning og forbedring i Brier-feil mot historisk grunnrate. Grensene er omtrentlige 95 % blokkbootstrapintervaller med tre perioder per blokk. Flere forsøk og endrede innstillinger kan gi tilfeldige treff.")
        st.caption("Kjøpskurs og sluttkurs må finnes. Opptil to manglende mellomkurser tillates uten utfylling. Kalenderhull over sju dager forkastes.")
        st.caption(f"Datadekning · {int(d.missing.sum())} manglende enkeltutfall i brukte perioder. Dagens selskapsliste kan overvurdere historiske resultater. Avnoterte selskaper kan mangle.")
        st.write("Aksjene rangeres etter modellens sannsynlighet for å slå indeks. Krever median dagsomsetning på minst én million kroner og plass til minst én aksje på signaldagen. Sektorgrense, maksvekt og utelatelser fra Nytt forslag brukes. Øvrige signalfiltre, risikogrense, nyheter og kontantreserve inngår ikke.")
        st.write("Faste beløp, brøkdeler av aksjer og lik vekt per plass. Kjøp og salg beregnes ved samme beløp hver periode. Indeksdelen er en teoretisk referanse uten gebyrer. Skatt, fondskostnader og ASK-tilgang er ikke vurdert.")
