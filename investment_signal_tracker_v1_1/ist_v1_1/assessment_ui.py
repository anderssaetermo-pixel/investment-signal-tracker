"""Session-scoped assessment, with a shared short cache for public feeds only."""
from datetime import datetime, timezone
import pandas as pd
import streamlit as st
from tracker import ASSETS
from market_news import fetch_group, timeline
from news_assessment import collect, assess


@st.cache_data(ttl=900, max_entries=160, show_spinner=False)
def public_feed(provider, query, days, norwegian):
    return fetch_group(provider, query, days, norwegian)


def refresh_news(symbols):
    bar=st.progress(0., text="Søker etter selskapsnyheter og markedsdrivere …")
    st.session_state.pop("wide_news_result",None)
    try:
        result=collect(symbols,public_feed,bar.progress)
        st.session_state.wide_news_result=(tuple(symbols),result,datetime.now(timezone.utc))
    except Exception:
        st.warning("Nyhetsanalysen stoppet. Kun kurser brukes.")
    finally:
        bar.empty()


def active_news():
    saved=st.session_state.get("wide_news_result")
    if saved and isinstance(saved[2],datetime) and (datetime.now(timezone.utc)-saved[2]).total_seconds()<3600:
        return saved[1]
    return {}


def describe(results):
    if not results:
        st.caption("Ingen aktiv nyhetsskanning. Vurderingen bygger bare på kurser.")
        return
    ok=sum(r["status"][-1][2] is not None for r in results.values())
    hits=sum(bool(r["articles"]) for r in results.values())
    st.caption(f"Sist skannet {st.session_state.wide_news_result[2]:%H.%M} UTC · "
               f"Kildesvar for {ok}/{len(results)} instrumenter · {hits} med navnetreff · hurtigbuffer 15 min")
    if ok<len(results):
        st.warning(f"{len(results)-ok} instrumenter mangler kildesvar. Ingen direkte nyhetspoeng for disse.")
    if any(any(t[1]=="Treffgrense" for t in r["status"]) for r in results.values()):
        st.caption("Store trefflister utløser et ekstra søk i mindre grupper der det er mulig.")
    if any(r["status"][-1][1]=="Treffgrense" for r in results.values()):
        st.caption("Noen grupper nådde kildens treffgrense. Trefflisten kan være ufullstendig.")
    if any(x[2] is None for r in results.values() for x in r.get("channels",[])):
        st.warning("En eller flere temakilder mangler. Indirekte dekning er ufullstendig.")


def explain(details):
    if details:
        st.dataframe(pd.DataFrame(details), hide_index=True, column_order=["Driver","Poeng","Type","Tittel","Kilde","Lenke","UTC","Bidrag"], column_config={
            "Lenke":st.column_config.LinkColumn("Kildeartikkel",display_text="Åpne"),
            "Bidrag":st.column_config.NumberColumn("Råvekt",format="%.3f")})
    else:
        st.caption("Ingen kvalifiserte nyheter i denne skanningen.")


def method():
    with st.expander("Hvordan vektes nyheter?"):
        st.write("Utsikt er en eksperimentell vurdering for de neste fem handelsdagene. "
                 "Teknisk grunnlag er 100 × tanh av rangscoren. Nyhetspoeng legges til før summen begrenses til ±100. "
                 "Fra +10 vises Opp, fra −10 Ned, ellers Uavklart.")
        st.write("Overskrifter på norsk og engelsk fra siste 72 timer. Direkte hendelser får ±1 eller ±0,5, indirekte ±0,35. "
                 "Vekten halveres per døgn. Kun første treff per kategori og retning teller. Motstridende retninger i samme kategori nulles ut. "
                 "Nyhetspoeng er poenggrensen ganger summen av råvektene delt på én pluss summen av absoluttverdiene.")
        st.write("Vekter, horisont og grenser er antakelser. Overskrifter kan feiltolkes eller allerede være priset inn. "
                 "Utsikten er verken avkastningsprosent eller kalibrert sannsynlighet. Rangert papirforslag bruker nyhetspoeng. Historiske tester og indeksestimater bruker kun kursdata.")


def wide_view(snapshot):
    st.subheader("Hele markedet")
    markets=sorted({a[1] for a in ASSETS.values()})
    all_markets=st.checkbox("Alle markeder",key="news_all")
    chosen=markets if all_markets else st.multiselect("Markeder i nyhetsskann",markets,
                  default=st.session_state.get("market_groups") or ["Oslo Børs"],key="wide_news_markets")
    symbols=tuple(s for s,a in ASSETS.items() if a[1] in chosen)
    st.caption(f"{len(symbols)} instrumenter · 72 timer · Google News RSS med GDELT som reserve. Gruppevise søk kan utelate saker.")
    if st.button("Skann hele utvalget",disabled=not symbols,key="wide_news_scan",type="primary"):
        refresh_news(symbols)
    available=active_news()
    results={s:available[s] for s in symbols if s in available}
    if not results:
        st.info("Start en skanning for å vekte nyheter inn i markedsoversikten.")
        return
    if len(results)<len(symbols):
        st.warning("Utvalget er endret. Skann igjen for å dekke alle valgte instrumenter.")
    describe(results)
    frame=pd.DataFrame({"Ticker":list(results),"Score":float("nan")})
    if snapshot:
        frame["Score"]=frame.Ticker.map(snapshot["ranked"].set_index("Ticker").Score)
    frame,details=assess(frame,results,st.session_state.get("news_limit",15) if st.session_state.get("include_news",True) else 0)
    frame.loc[frame.Score.isna(),"Utsikt"]="Mangler kurs"
    frame["Navn"]=frame.Ticker.map(lambda s:ASSETS[s][0])
    frame["Treff"]=frame.Ticker.map(lambda s:len(results[s]["articles"]))
    frame["Kilder"]=frame.Ticker.map(lambda s:" · ".join(f"{p} {status}" for p,status,_ in results[s]["status"]))
    frame["Direkte"]=frame.Ticker.map(lambda s:sum(x["Poeng"] for x in details[s] if x["Type"]=="Direkte"))
    frame["Indirekte"]=frame.Ticker.map(lambda s:sum(x["Poeng"] for x in details[s] if x["Type"]=="Indirekte"))
    st.caption(f"{int(frame.Nyhetspoeng.ne(0).sum())} instrumenter får nyhetspoeng. Oppdater kursene for å se samlet utsikt der kurs mangler.")
    st.dataframe(frame[["Ticker","Navn","Nyhetsbilde","Nyhetspoeng","Samlet","Utsikt","Direkte","Indirekte","Treff","Kilder"]]
                 .sort_values("Nyhetspoeng",key=abs,ascending=False).round(2),hide_index=True)
    method()
    drivers=[s for s in symbols if details.get(s)]
    if drivers:
        s=st.selectbox("Hva påvirker vurderingen?",drivers,format_func=lambda s:ASSETS[s][0]+" · "+s)
        explain(details[s])
    else:
        st.info("Ingen overskrifter ga retningsbidrag.")
    rows=timeline(results)
    if rows:
        st.subheader(f"{len(rows)} unike overskrifter")
        q=st.text_input("Søk i tittel, ticker eller kilde").strip().casefold()
        table=pd.DataFrame([dict(r,Ticker=", ".join(r["Ticker"])) for r in rows])
        if q:
            table=table[table[["Ticker","Tittel","Kilde"]].agg(" ".join,axis=1).str.casefold().str.contains(q,regex=False)]
        st.dataframe(table,hide_index=True,column_config={"Lenke":st.column_config.LinkColumn("Artikkel",display_text="Åpne")})
