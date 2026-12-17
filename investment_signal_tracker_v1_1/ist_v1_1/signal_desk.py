"""Market desk. Only public quotes and computed metrics cross into the component."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import streamlit as st
from decisions import decisions
from tracker import ASSETS
from oslo_list import VENUE
from outlook import forecasts,WINDOWS

ROOT=Path(__file__).parent
desk=st.components.v2.component("ist_market_desk",html='<div id="desk"></div>',
    js=(ROOT/"desk.js").read_text(encoding="utf8"),css=(ROOT/"desk.css").read_text(encoding="utf8"))


def payload(snap,rank,details,today):
    prices=snap["prices"]
    if "_outlook501" not in snap:
        snap["_outlook501"]=forecasts(prices,snap["symbols"],snap["unadjusted"])
    estimates=snap["_outlook501"]
    markets=list({ASSETS[s][1] for s in snap["symbols"] if s in ASSETS})
    board=decisions(snap,rank,markets,today)
    rows=[]
    for r in board.to_dict("records"):
        s=r["Ticker"]
        name,market,ccy,sector=ASSETS[s]
        valid=r["Handling"]!="Mangler data"
        action="Kjøp" if r["Hvis du ikke eier"]=="Kjøp" else r["Hvis du eier"]
        risk=snap["risk"].get(s,{})
        line=prices[s].dropna().tail(63).tolist() if valid else []
        estimate=estimates.get(s,{}) if valid else {}
        rows.append(dict(s=s,name=name,venue=VENUE.get(s,market),sector=sector,ccy="GBp" if s.endswith(".L") else ccy,
            action=action,reason=r["Grunn"],score=r.get("Poeng"),day=r.get("Dato"),
            price=snap["quotes"].at[pd.Timestamp(r["Dato"]),s] if valid else None,
            change=line[-1]/line[-2]-1 if len(line)>1 else None,line=line,
            turnover=risk.get("turnover"),risk=r.get("Risiko"),rsi=risk.get("rsi"),
            grade=risk.get("grade"),news=r.get("Nyheter"),drivers=[a["Driver"] for a in details.get(s,[])],
            **estimate))
    tick=[]
    for b in dict.fromkeys(v["benchmark"] for v in estimates.values()):
        line=prices[b].dropna().tail(63)
        if len(line)>=2 and line.iloc[-2]>0:
            tick.append(dict(name=b.replace(".OL","").strip("^"),line=line.tolist(),day=str(line.index[-1].date())))
    return dict(rows=rows,idx=tick[:1],windows={str(k):v for k,v in WINDOWS.items()},source=snap["source"],total=len(snap["symbols"]))


def render(snap,rank,details,choose,launch):
    data=payload(snap,rank,details,pd.Timestamp.now(tz="UTC").date())
    if not data["rows"]:
        st.info("Velg et aksjemarked i menyen. Råvarer og egne symboler finnes i Markedsoversikt.")
        return
    data["rows"]=json.loads(pd.DataFrame(data["rows"]).to_json(orient="records",force_ascii=False))
    event=desk(key="signaldesk",data=data,on_detail_change=lambda:None,on_build_change=lambda:None)
    if event.detail and event.detail in rank.Ticker.values:
        choose(event.detail)
        st.rerun()
    if event.build:
        launch("Porteføljebygger")
        st.rerun()
    with st.expander("Slik beregnes signaler og estimater"):
        st.write("Kjøp, hold og selg følger porteføljebyggerens regler med høy risiko som øvre grense. Hold og selg gjelder eksisterende beholdninger. Nyheter påvirker signalpoeng. Vurder signalene på nytt etter fem handelsdager.")
        st.write("Per referanseindeks rangeres aksjene i tre grupper etter volatilitetsjustert momentum over 3, 6 og 12 måneder, trend mot 50 og 200 dager, avstand til sektormedianen og RSI. Ved minst seks tidligere observasjoner i samme gruppe får aksjens egen historikk vekt n/(n+18), maksimalt 50 %. Ellers vises gruppens estimat. Vektene er forsøksverdier.")
        st.write("Oppgang er estimert andel positive utfall. Avkastning er estimert gjennomsnitt i lokal valuta fra neste sluttkurs, før kostnader. Mot indeks er forskjellen i prosentpoeng. I gruppen teller hver historiske dato likt. Vi trekker estimatet mot hele utvalgets gjennomsnitt med vekten 5/(5 + antall perioder).")
        st.write("Minst ni aksjer, tre per brukt gruppe og åtte adskilte perioder kreves. Velg 10 års historikk ved lange horisonter. Testene bruker kun avsluttede utfall. Ved individuell vekting telles bare tester der aksjen hadde minst seks tidligere observasjoner. For oppgang krever vi minst 12 tester, lavere Brier-feil enn utvalgets grunnrate og under 8 prosentpoeng gjennomsnittlig avvik for å vise blågrønn søyle. Grå søyler er usikre.")
        st.caption("Dagens utvalg utelater tidligere avnoteringer. Overlevelsesskjevhet, manglende kurser, valuta og ulik utbyttebehandling kan påvirke resultatene. Historiske nyheter og dagens regnskapstall inngår ikke i prognosene. Ingen dokumentert meravkastning.")
        st.markdown("[Oslo-katalog per 17.12.2026](https://live.euronext.com/en/markets/oslo/equities/list) · Yahoo-symboler kan avvike. Flere aksjeklasser kan gjelde samme selskap.")
