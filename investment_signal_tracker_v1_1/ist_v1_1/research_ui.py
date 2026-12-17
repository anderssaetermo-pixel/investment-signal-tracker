"""Streamlit views for local paper research."""
import json
import streamlit as st
import pandas as pd
from research import VERSION, replay, BUILDER, portfolio_risk, snapshot_archive


def show_risk(prices,trades):
    if len(trades)<2:
        return
    risk=portfolio_risk(prices,dict(zip(trades.Ticker,trades.Vekt)))
    if risk is None:
        st.caption("For få felles observasjoner for korrelasjonsanalyse.")
        return
    vol,corr,parts=risk
    with st.expander(f"Korrelasjon og risikobidrag · estimert årlig volatilitet {vol:.1%}"):
        st.caption("Inntil 252 felles NOK-avkastninger. Utvalgskorrelasjon og Ledoit–Wolf-kovarians. Kontanter har null modellert risiko.")
        st.dataframe(corr.round(2))
        st.dataframe((parts/vol*100).rename("Andel av risiko (%)").round(1))


def show_replay(snap,rank):
    st.subheader("Historisk test av porteføljebyggeren")
    st.write("Velg Oslo-aksjer med sammenhengende historikk. Hvert forslag beregnes med data til og med beslutningsdagen. Handler skjer ved neste sluttkurs.")
    from research import RANKED
    ranked=st.radio("Testmetode",[RANKED,BUILDER],horizontal=True)==RANKED
    if ranked:
        st.caption("Bruker det rangerte papirforslaget med omsetningsgrense, risiko, sektortak og gebyrer. Historiske nyheter er ikke tilgjengelige. Dagens nyheter holdes utenfor.")
    opts=sorted(rank.loc[rank.Marked.eq("Oslo Børs"),"Ticker"])
    if not opts:
        st.info("Skann Oslo Børs med 5–10 års historikk først.")
        return
    broad=ranked and st.checkbox("Test hele det skannede Oslo-utvalget med sammenhengende data")
    test_prices=snap["prices"]
    excluded={}
    selected=opts if broad else st.multiselect("Oslo-aksjer",opts,default=[s for s in ["DNB.OL","EQNR.OL","MOWI.OL","KOG.OL"] if s in opts],max_selections=len(opts) if ranked else 8)
    settings=st.session_state.get("ranked_settings" if ranked else "research_settings",{})
    cfg=dict(max_positions=5,cash_pct=10,max_risk=2,commission=29.,commission_bps=0.,
             spread_bps=15.,sectors_limit=2,risk_weight=.2,min_probability=.5,
             max_position_pct=30,weight_exponent=2)
    cfg.update(settings)
    with st.expander("Innstillinger fra porteføljebyggeren" if settings else "Standardinnstillinger"):
        st.json(cfg)
        st.caption("Velg innstillinger i porteføljebyggeren først for å bruke andre filtre. Historisk univers velges her.")
    a,b,c=st.columns(3)
    capital=a.number_input("Startkapital (NOK)",100,10000000,st.session_state.get("ranked_capital" if ranked else "research_capital",25000))
    step=b.selectbox("Handelsdager mellom forslag",[5,21,63] if ranked else [21,63])
    periods=c.selectbox("Antall perioder",[3,6,8,12,24],index=1)
    if broad:
        from research import comparable_oslo
        try:
            test_prices,selected,excluded=comparable_oslo(snap["prices"],snap["quotes"],opts,step*periods,snap.get("unadjusted",[]))
        except ValueError as exc:
            st.info(str(exc))
            return
        st.write(f"{len(selected)} av {len(opts)} analyserte Oslo-aksjer med i testen · {step*periods} handelsdager")
        st.caption("Utvalget krever sammenhengende kurser gjennom hele perioden og 261 tidligere kursdager. Dette gir seleksjonsskjevhet. Resultater er utforskende.")
        if excluded:
            st.dataframe(pd.DataFrame(list(excluded.items()),columns=["Utelatt","Årsak"]),hide_index=True)
        if not selected:
            return
    a,b,c=st.columns(3)
    cfg["commission"]=a.number_input("Minstekurtasje (kr)",0.,10000.,float(cfg["commission"]))
    cfg["commission_bps"]=b.number_input("Kurtasje (bps)",0.,1000.,float(cfg["commission_bps"]))
    cfg["spread_bps"]=c.number_input("Spread per handel (bps)",0.,1000.,float(cfg["spread_bps"]))
    rate=st.number_input("Effektiv årlig kontantrente (%)",0.,50.,0.,step=.25)/100
    if not ranked: st.caption("Med 63 dagers prognose krever filteret minst 12 blokker à 126 testdager. Velg 10 års data for å kunne oppfylle kravet.")
    if snap.get('demo'):
        st.warning("Syntetisk test. Resultatene sier ingenting om markedet.")
    if set(selected)&set(snap.get("unadjusted",[])):
        st.error("Justerte kurser mangler. Fjern instrumenter uten justert serie.")
        return
    st.caption("Kurtasje er høyeste av minstebeløp og prosentsats. 15 bps = 0,15 %. Samme kostnader gjelder alle handlede strategier. Kjøp og hold har kun inngangskostnad.")
    key=json.dumps([VERSION,ranked,broad,rate,snap['time'],selected,capital,step,periods,cfg,snap['demo']],sort_keys=True)
    if st.button("Kjør historisk test",type="primary"):
        st.session_state.pop("replay_result",None)
        bar=st.progress(0,text="Beregner historiske forslag …")
        try:
            result=replay(test_prices,snap["quotes"],selected,capital,cfg,periods,step,bar.progress,snap.get("volumes"),annual_cash=rate,ranked=ranked)
            result[-1].update(complete_case=broad,excluded_symbols=excluded,synthetic=bool(snap["demo"]),retrieved=snap["time"])
            st.session_state.replay_result=(key,result)
        except (KeyError,ValueError) as exc:
            st.error(f"Kan ikke kjøre testen. {exc}")
        finally:
            bar.empty()
    saved=st.session_state.get("replay_result")
    if not saved or saved[0]!=key:
        return
    curve,summary,log,manifest=saved[1]
    if ranked:
        from research import HOLD
        net=curve[RANKED].iloc[-1]/capital-1
        index=manifest["index_return"]
        hold=curve[HOLD].iloc[-1]/capital-1
        a,b,c=st.columns(3)
        a.metric("Rangert etter kostnader",f"{net:.2%}")
        b.metric("Kjøp og hold etter kostnader",f"{hold:.2%}")
        c.metric("OSEBX brutto","–" if index is None else f"{index:.2%}")
        st.write(f"**Differanse mot kjøp og hold**  {100*(net-hold):+.2f} prosentpoeng" +
                 (f" · **Mot OSEBX**  {100*(net-index):+.2f} prosentpoeng" if index is not None else ""))
        st.caption(f"Første mulige handel {manifest['entry']} · siste kurs {manifest['end']} · {len(selected)} aksjer. "
                   "Kjøp og hold fordeler den investerbare kapitalen på hele utvalget. Rangeringen kan ha flere ledige plasser.")
        if index is None:
            st.warning("Mangler indekskurs ved start eller slutt. OSEBX-sammenligning er utelatt.")
        elif "OSEBX (brutto)" not in curve:
            st.info("Hull i OSEBX-serien. Bare samlet avkastning fra faktisk start- og sluttkurs vises. Ingen interpolering eller risikomål for indeksen.")
        from research import BUFFER,SLOW,FILLED,MOM63,MOM
        st.subheader("Hva kostet det å handle?")
        indexed=summary.set_index("Strategi")
        focus=indexed.loc[[RANKED,BUFFER,SLOW,FILLED,MOM63,MOM,HOLD],
            ["Totalavkastning","Handler","Kostnader","Snitt kontanter","Maksimalt verdifall","Første halvdel","Siste halvdel"]]
        st.dataframe(focus,column_config={col:st.column_config.NumberColumn(format="percent") for col in focus if col not in ("Handler","Kostnader")})
        original=focus.loc[RANKED]
        for variant in (BUFFER,SLOW,FILLED):
            alt=focus.loc[variant]
            st.caption(f"{variant} · {int(alt.Handler-original.Handler):+d} handler · "
                       f"{alt.Kostnader-original.Kostnader:+.0f} kr i kostnadsendring · "
                       f"{100*(alt.Totalavkastning-original.Totalavkastning):+.2f} prosentpoeng mot rangert")
        with st.expander("Slik tolkes alternativene"):
            st.write("Lavere handelsaktivitet gir eksisterende kvalifiserte posisjoner fem ekstra rangeringspoeng. "
                     "Små justeringer under 3 % av kapitalen hoppes over innenfor beløpsgrensene. Fullt salg utsettes ikke av denne regelen.")
            st.write(f"Hver tredje periode vurderer hele porteføljen hver {3*step}. handelsdag. "
                     "Fordel ledige plasser fordeler kapitalen på de allerede valgte aksjene opp til maksimal posisjonsvekt.")
            st.write("Snitt kontanter måles ved hver sluttkurs fra første mulige handel. Halvperiodene er beskrivende. "
                     "Flere varianter testes på samme utvalg, og beste resultat kan skyldes tilfeldigheter.")
    if not (log.Strategi.eq(RANKED if ranked else BUILDER)&log.Antall.ne(0)).any():
        st.warning("Byggeren gjennomførte ingen handler. Kontantresultatet dokumenterer ingen prognoseevne.")
    if ranked:
        st.line_chart(curve[[s for s in [RANKED,BUFFER,SLOW,FILLED,HOLD,"OSEBX (brutto)"] if s in curve]])
    else:
        st.line_chart(curve)
    st.dataframe(summary.set_index("Strategi").style.format({k:"{:.1%}" for k in ["Totalavkastning","Årlig avkastning","Årlig volatilitet","Maksimalt verdifall"]}).format({"Sluttverdi":"{:,.0f}","Kostnader":"{:,.0f}","Sharpe (0 % rente)":"{:.2f}"},na_rep="–"))
    st.caption("Hele enheter. Salg før kjøp. Utbytte tilnærmes fra justeringsfaktorer. Ingen skatt eller sluttsalg. Kontantrente beregnes per kalenderdag. Referansene bruker samme reserve, men egne utvalgsregler. OSEBX og VT i NOK er brutto sammenligninger når tilgjengelig. VT bruker amerikansk sluttkurs og siste tilgjengelige valutakurs, inntil fire dager gamle. Dagens aksjeutvalg gir seleksjons- og overlevelsesskjevhet.")
    st.caption("Minste varians og lik risiko bruker 252 dagers Ledoit–Wolf-kovarians uten shortsalg. Handlet beløp inkluderer kjøp og salg. Doble kostnader viser samme handler med ekstra gebyr og tapt rente. Endret dekning og nye ordre simuleres ikke.")
    with st.expander("Beslutninger og modellforsøk"):
        st.json(manifest["decisions"],expanded=False)
        st.dataframe(pd.DataFrame(manifest["models"]))
        st.dataframe(log)
    st.download_button("Lagre kursgrunnlag lokalt",snapshot_archive(snap,selected),"kursgrunnlag.zip")
    a,b,c=st.columns(3)
    a.download_button("Kjøringslogg",json.dumps(manifest,ensure_ascii=False,indent=2,default=str),"revision.json")
    b.download_button("Verdier",curve.to_csv(),"kurver.csv")
    c.download_button("Handler",log.to_csv(index=False),"handler.csv")


def show_forward(snap):
    if snap.get("demo"):
        st.info("Hent markedskurser før kontroll av prognoser.")
        return
    from forward import score_file
    st.subheader("Følg opp lagrede Oslo-prognoser")
    st.caption("Måler prognosen fra modellens kursdato til h økter senere, før kostnader. Kun utfall etter registreringsdato telles. Filene kan redigeres og er ikke uavhengig tidsstemplet.")
    file=st.file_uploader("Prognosearkiv fra porteføljebyggeren",type="json",max_upload_size=1)
    if file is None:
        return
    try:
        frame=score_file(file.getvalue(),snap["prices"],snap.get("unadjusted",[]))
    except (ValueError,TypeError,KeyError,IndexError,OverflowError,RecursionError):
        st.error("Ugyldig prognosefil. Velg en uendret JSON-fil fra byggeren.")
        return
    if frame.empty:
        st.info("Ingen prognoser i arkivet.")
        return
    if "Gevinst" in frame:
        st.dataframe(frame.groupby(["Dager","Bestått"])["Gevinst"].agg(["count","mean"]).dropna())
        st.caption("Positiv gjennomsnittlig Brier-gevinst betyr lavere feil enn den lagrede basisraten. Et enkelt arkiv er utilstrekkelig for validering.")
    st.dataframe(frame)
    st.download_button("Eksporter kontroll",frame.to_csv(index=False),"kontroll.csv")


def show_study(snap,rank):
    from forward import factor_study
    with st.expander("Test teknisk rangering og markedsregimer"):
        from trials import read_reports
        from tracker import ASSETS
        candidates=set(rank.Ticker)-set(snap.get("unadjusted",[]))
        groups={"Oslo Børs":".OL","USA":"","London":".L","Tyskland":".DE","Tokyo":".T","Stockholm":".ST","Australia":".AX","Hongkong":".HK","Paris":".PA"}
        pools={m:sorted(s for s in candidates if s in ASSETS and
                       (ASSETS[s][1]=="USA" if m=="USA" else s.endswith(end)))
               for m,end in groups.items()}
        available=[m for m in pools if len(pools[m])>=5]
        if not available:
            st.info("Skann minst fem aksjer fra samme børsgruppe.")
            return
        market=st.selectbox("Marked for faktortest",available)
        opts=pools[market]
        benchmark={"Oslo Børs":"OSEBX.OL","USA":"SPY"}.get(market)
        defaults=[s for s in ["DNB.OL","EQNR.OL","MOWI.OL","KOG.OL","TOM.OL","STB.OL"] if s in opts]
        selected=st.multiselect("Univers for faktortest",opts,default=defaults if len(defaults)>=5 else opts[:6],key="study_"+market)
        st.caption("Hver 21. økt sammenlignes rangeringen med de neste 21 øktenes avkastning fra neste sluttkurs. IC er rangkorrelasjon. Differanse er beste femtedel minus hele utvalget før kostnader. Lokal valuta. Regime etter 200-dagerssnitt for OSEBX eller SPY, ellers ukjent. Utforskende og påvirket av dagens utvalg.")
        if snap.get("demo"):
            st.warning("Syntetisk faktortest.")
        file=st.file_uploader("Valgfritt regnskapsarkiv for egenkapitalavkastning",type="csv",max_upload_size=2,disabled=bool(snap.get("demo")))
        st.caption("CSV med Ticker,PeriodEnd,Published,ROE,Source i denne rekkefølgen. ISO-datoer, ROE siste 12 måneder som desimaltall og HTTPS-lenke til originalrapport. Kun publiseringer før måledagen, høyst 450 dager fra periodeslutt. Krever dekning for alle valgte aksjer per måling. Kilder verifiseres ikke automatisk.")
        if st.button("Beregn rangkorrelasjon"):
            try:
                reports=read_reports(file.getvalue(),opts) if file is not None and not snap.get("demo") else None
            except (ValueError,TypeError,OverflowError):
                st.warning("Kontroller CSV-format, rapportdatoer, kilde og tickere mot markedet.")
                return
            try:
                rows=factor_study(snap["prices"],selected,reports=reports,benchmark=benchmark)
            except ValueError as exc:
                st.warning(str(exc))
                return
            if rows.empty:
                st.warning("Ingen komplette perioder.")
                return
            if reports is not None and "ROE" not in set(rows.Faktor):
                st.warning("Ingen perioder med komplett og varierende ROE.")
            rows["Marked"]=market
            rows["Univers"]=" ".join(selected)
            rows["Demo"]=bool(snap.get("demo"))
            st.dataframe(rows.groupby(["Faktor","Regime"]).agg(Perioder=("IC","size"),IC=("IC","mean"),Differanse=("Differanse","mean")))
            st.download_button("Eksporter faktortest",rows.to_csv(index=False),"faktortest.csv")
