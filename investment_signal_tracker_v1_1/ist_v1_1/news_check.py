"""Prospective, paired Oslo comparison. No reconstruction of historical headlines."""
import json
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
import math
import pandas as pd
from tracker import ASSETS

OSLO=ZoneInfo("Europe/Oslo")


def freeze_news(rank,limit,now=None):
    now=now or datetime.now(timezone.utc)
    records=[dict(s=r.Ticker,base=r.Teknisk,total=r.Samlet,news=r.Nyhetspoeng)
             for r in rank.itertuples() if r.Ticker in ASSETS and ASSETS[r.Ticker][1]=="Oslo Børs"]
    return json.dumps(dict(schema="ist-news-oslo-1",at=now.isoformat(),limit=limit,
                           rows=records),allow_nan=False).encode()


def compare_news(raw,prices,unadjusted=(),now=None):
    now=now or datetime.now(timezone.utc)
    if len(raw)>50000:
        raise ValueError("For stor fil.")
    payload=json.loads(raw)
    if not isinstance(payload,dict) or payload.get("schema")!="ist-news-oslo-1":
        raise ValueError("Ukjent format.")
    stamp=datetime.fromisoformat(payload["at"])
    if stamp.tzinfo is None or stamp>now:
        raise ValueError("Ugyldig tidspunkt.")
    start=stamp.astimezone(OSLO).date()
    today=now.astimezone(OSLO).date()
    if "OSEBX.OL" not in prices or prices.index.has_duplicates:
        raise ValueError("Mangler entydig Oslo-kalender.")
    calendar=prices["OSEBX.OL"].dropna().sort_index().index
    if not any(d.date()<=start for d in calendar):
        raise ValueError("Velg lengre kurshistorikk.")
    days=[d for d in calendar if start<d.date()<today][:6]
    if len(days)<6:
        raise ValueError("Venter på første påfølgende sluttkurs og fem nye handelsdager.")
    if (days[0].date()-start).days>7 or (days[-1]-days[0]).days>14:
        raise ValueError("For stort hull i Oslo-kalenderen.")
    rows=payload["rows"]
    limit=payload["limit"]
    if not isinstance(rows,list) or not 1<=len(rows)<=len(ASSETS) or not 0<=limit<=25:
        raise ValueError("Ugyldig utvalg.")
    out=[]
    seen=set()
    for r in rows:
        s=r["s"]
        if s in seen or s not in ASSETS or ASSETS[s][1]!="Oslo Børs":
            raise ValueError("Ukjent eller gjentatt instrument.")
        seen.add(s)
        a,b,n=r["base"],r["total"],r["news"]
        if not (abs(a)<=100 and abs(b)<=100 and abs(n)<=limit and math.isclose(b,max(-100,min(100,a+n)),abs_tol=1e-8)):
            raise ValueError("Ugyldig poengberegning.")
        change=None
        if s in prices and s not in unadjusted:
            closes=prices.loc[days,s]
            if all(math.isfinite(x) and x>0 for x in closes):
                change=float(closes.iloc[-1]/closes.iloc[0]-1)
        out.append(dict(Ticker=s,Teknisk=a,Samlet=b,Nyhetspoeng=n,Avkastning=change))
    return pd.DataFrame(out),days[0].date(),days[-1].date()


def panel(rank,snap,limit,enabled):
    import streamlit as st
    with st.expander("Gir nyhetene bedre rangering på Oslo Børs?"):
        st.write("Lagre dagens poeng. Last filen inn igjen etter minst seks nye børsdager og oppdaterte kurser. "
                 "Kontrollen måler fem handelsdager fra første registrerte OSEBX-sluttkurs etter lagringsdagen.")
        if enabled:
            st.download_button("Lagre dagens sammenligning",freeze_news(rank,limit),
                               "oslo_nyhetstest.json","application/json")
        upload=st.file_uploader("Tidligere nyhetstest",type=["json"],key="news_test_file")
        if upload is None:
            return
        try:
            result,first,last=compare_news(upload.getvalue(),snap["prices"],snap["unadjusted"])
        except (ValueError,KeyError,TypeError,OverflowError,RecursionError):
            st.info("Kontroller testfilen, Oslo-kursene og at seks nye børsdager er fullført.")
            return
        paired=result.dropna()
        st.caption(f"{first} – {last} · {len(paired)}/{len(result)} komplette serier · "
                   f"{paired.Nyhetspoeng.ne(0).sum()} med nyhetspoeng. Justerte kurser før kostnader.")
        if len(paired)>=5 and all(paired[c].nunique()>1 for c in ("Samlet","Teknisk","Avkastning")):
            corr=paired[["Teknisk","Samlet","Avkastning"]].rank().corr()["Avkastning"]
            a,b=st.columns(2)
            a.metric("Rangkorrelasjon uten nyheter",f"{corr.Teknisk:.3f}")
            b.metric("Med nyheter",f"{corr.Samlet:.3f}",f"{corr.Samlet-corr.Teknisk:+.3f}")
        st.caption("Høyere korrelasjon betyr bedre samsvar med senere avkastning i dette utvalget. "
                   "Én periode kan ikke fastslå effekt. Sammenlign flere perioder uten overlapp. Filen er ikke signert.")
        st.dataframe(result,hide_index=True,column_config={"Avkastning":st.column_config.NumberColumn(format="percent")})
