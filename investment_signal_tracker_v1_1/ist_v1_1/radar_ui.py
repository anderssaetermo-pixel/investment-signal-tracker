"""Streamlit research views; network requests occur only on explicit request."""
from __future__ import annotations
from datetime import datetime,timezone,date
import pandas as pd
import streamlit as st
import altair as alt
from tracker import ASSETS
from event_engine import fetch_gdelt,fetch_yahoo,merge_articles,summary
from weather_engine import exposures,exposure_table,forecast,history,metrics,FIELD_LABELS

@st.cache_data(ttl=3600,max_entries=100,show_spinner=False)
def cached_gdelt(symbol,days): return fetch_gdelt(symbol,days)

@st.cache_data(ttl=3600,max_entries=100,show_spinner=False)
def cached_yahoo(symbol): return fetch_yahoo(symbol)

@st.cache_data(ttl=3*3600,max_entries=30,show_spinner=False)
def cached_forecast(exposure,today): return forecast(exposure,today)

@st.cache_data(ttl=24*3600,max_entries=30,show_spinner=False)
def cached_history(exposure,today): return history(exposure,today)

def format_asset(s): return f"{ASSETS[s][0]} · {s}"

def get_news(symbols,days,providers):
    results={}
    for symbol in symbols:
        groups=[]; statuses=[]
        for provider in providers:
            try:
                group=cached_gdelt(symbol,days) if provider=="GDELT" else cached_yahoo(symbol)
                groups.append(group)
                statuses.append((provider,"OK",len(group)))
            except Exception:
                statuses.append((provider,"Utilgjengelig / begrenset",None))
        articles=merge_articles(groups,days)
        results[symbol]={"articles":articles,"status":statuses,"summary":summary(articles)}
    return results

def _number(x):
    return "–" if x is None or pd.isna(x) else f"{x:+.0f}"

def render_news_page(snapshot=None,initial_symbol=None):
    st.title("Nyheter og hendelser")
    st.caption("Et eget nyhetssignal med kilde, hendelsestype og retning. Oppdateres kun på forespørsel; ingen betalt API.")
    # No real news is mixed with synthetic market tests.
    demo=bool(snapshot and snapshot.get("demo"))
    if demo:
        st.info("Du bruker syntetiske markedsdata. Nyhetsradaren viser bare reelle nyheter når du forlater demomodus.")
        return
    st.subheader("Markedsskanner · alle instrumenter")
    from market_news import scan
    markets=st.multiselect("Markeder i nyhetsskann",sorted({a[1] for a in ASSETS.values()}),default=["Oslo Børs"],key="wide_news_markets")
    wide_symbols=tuple(s for s,a in ASSETS.items() if a[1] in markets)
    st.caption(f"{len(wide_symbols)} instrumenter. Grupperte GDELT-søk, siste tre dager. Treffbegrensning kan gi ufullstendig dekning.")
    if st.button("Skann hele utvalget",disabled=not wide_symbols,key="wide_news_scan",type="primary"):
        bar=st.progress(0,text="Henter markedsnyheter …")
        st.session_state.pop("wide_news_result",None)
        try:
            result=scan(wide_symbols,progress=bar.progress)
            st.session_state.wide_news_result=(wide_symbols,result,datetime.now(timezone.utc).isoformat(timespec="minutes"))
        finally:
            bar.empty()
    wide=st.session_state.get("wide_news_result")
    if wide and wide[0]==wide_symbols:
        _,result,stamp=wide
        st.caption(f"Hentet {stamp}")
        overview=pd.DataFrame([{"Ticker":s,"Navn":ASSETS[s][0],"Marked":ASSETS[s][1],"Score":v["summary"]["score"],"Treff":v["summary"]["articles"],"Retningshendelser":v["summary"]["classified"],"Kildestatus":v["status"][0][1]} for s,v in result.items()])
        st.dataframe(overview.sort_values(["Retningshendelser","Treff"],ascending=False),hide_index=True,width="stretch")
        hits=[s for s,v in result.items() if v["articles"]]
        if hits:
            selected=st.selectbox("Nyhetstreff for instrument",hits,format_func=format_asset,key="wide_news_detail")
            st.dataframe(pd.DataFrame([{"Tittel":a.title,"Retning":a.label,"Kilde":a.source,"Først sett UTC":a.timestamp,"Lenke":a.url} for a in result[selected]["articles"]]),hide_index=True,column_config={"Lenke":st.column_config.LinkColumn("Original")})
        st.caption("Ingen treff betyr ikke ingen nyheter. Score er en uvalidert overskriftsindikator, ikke forventet avkastning.")
    st.divider()
    st.subheader("Detaljsøk · enkeltinstrumenter")
    with st.container(border=True):
        a,b=st.columns([2,1])
        selected_group=a.selectbox("Marked",["Oslo Børs","USA","Europa","Asia","Råvarer","ETF","Alle"],index=0,key="news_market")
        universe=[s for s,v in ASSETS.items() if selected_group=="Alle" or v[1]==selected_group]
        default=[initial_symbol] if initial_symbol in universe else [universe[0]]
        chosen=a.multiselect("Instrumenter (maks 3 per oppdatering)",universe,default=default,format_func=format_asset,max_selections=3,key=f"news_symbols_{selected_group}")
        days=b.selectbox("Nyhetsperiode", [3,7,14,30],index=1,format_func=lambda x:f"Siste {x} dager",key="news_days")
        providers=b.multiselect("Kilder",["GDELT","Yahoo Finance"],default=["GDELT","Yahoo Finance"],key="news_providers")
        refresh=st.button("Hent nyheter",type="primary",width="stretch",disabled=not chosen or not providers,key="news_fetch")
        st.caption("GDELT er åpent uten API-nøkkel. Yahoo Finance er uoffisiell. Cache: 1 time; maksimalt tre instrumenter per forespørsel.")
    query=(tuple(chosen),days,tuple(providers))
    if refresh:
        with st.spinner("Henter overskrifter og klassifiserer hendelser …"):
            st.session_state.news_radar=(query,get_news(chosen,days,providers),datetime.now(timezone.utc).isoformat(timespec="minutes"))
    saved=st.session_state.get("news_radar")
    if not saved or saved[0]!=query:
        st.info("Velg instrumenter og hent nyheter. Det tekniske kjøpssignalet og porteføljevektene forblir uendret.")
    else:
        _,results,stamp=saved
        st.caption(f"Hentet {stamp} · kildedata kan være opptil én time gamle")
        source_ok=sum(status=="OK" for r in results.values() for _,status,_ in r["status"])
        source_total=sum(len(r["status"]) for r in results.values())
        totals=[r["summary"] for r in results.values()]
        a,b,c,d=st.columns(4)
        a.metric("Unike treff",sum(x["articles"] for x in totals))
        b.metric("Mulig positive",sum(x["positive"] for x in totals))
        c.metric("Mulig negative",sum(x["negative"] for x in totals))
        d.metric("Kildeforespørsler OK",f"{source_ok}/{source_total}")
        overview=[]
        for symbol,r in results.items():
            s=r["summary"]
            overview.append({"Instrument":format_asset(symbol),"Nyhetsscore":s["score"],"Retningshendelser":s["classified"],"Bekreftet navnetreff":s["matched"],"Treff":s["articles"],
                             "Datadekning":f"{sum(y[1]=='OK' for y in r['status'])}/{len(r['status'])}"})
        st.subheader("Signaloversikt")
        df=pd.DataFrame(overview)
        st.dataframe(df,hide_index=True,width="stretch",column_config={"Nyhetsscore":st.column_config.NumberColumn("Nyhetsscore (−100 til +100)",format="%.0f",help="Heuristisk retning for tidsstemplet, klassifisert titteltreff. Ikke sannsynlighet eller forventet avkastning.")})
        st.caption("Blank score betyr manglende kvalifiserte hendelser, ikke nøytral markedsrisiko. Treff uten selskap/råvarenavn i tittelen inngår ikke i scoren.")
        if source_ok<source_total:
            st.warning("Minst én kilde kunne ikke levere data. Ikke tolk manglende treff som fravær av nyheter.")
        st.subheader("Hendelser")
        symbol=st.selectbox("Vis instrument",list(results),format_func=format_asset,key="news_detail")
        r=results[symbol]
        filters=st.multiselect("Retning",["Mulig positiv","Mulig negativ","Kontekst","Uklart","Blandet"],default=["Mulig positiv","Mulig negativ","Kontekst","Uklart","Blandet"],key="news_direction")
        rows=[{"Tittel":x.title,"Hendelse":x.category,"Retning":x.label,"Kilde":x.source,"Dataleverandør":x.provider,
               "Tid (UTC)":x.timestamp[:16].replace("T"," ") if x.timestamp else "Ukjent","Tidstype":x.time_kind,"Navnetreff":x.matched,"Lenke":x.url}
              for x in r["articles"] if x.label in filters]
        if rows:
            st.dataframe(pd.DataFrame(rows),hide_index=True,width="stretch",height=410,column_order=["Tittel","Retning","Hendelse","Kilde","Tid (UTC)","Lenke","Tidstype","Dataleverandør","Navnetreff"],
                         column_config={"Tittel":st.column_config.TextColumn("Nyhetsoverskrift",width="large"),"Lenke":st.column_config.LinkColumn("Original",display_text="Åpne"),"Navnetreff":st.column_config.CheckboxColumn("Navnetreff i tittelen")})
        elif all(s=="OK" for _,s,_ in r["status"]):
            st.info("Ingen treff med disse filtrene. Søket kan likevel ha ufullstendig dekning.")
        else: st.warning("Ingen tilgjengelige treff. En eller flere datakilder svarte ikke.")
        with st.expander("Dekning og kildehelse"):
            st.dataframe(pd.DataFrame(r["status"],columns=["Kilde","Status","Råtreff"]),hide_index=True,width="stretch")
        if rows:
            st.download_button("Eksporter hendelser (CSV)",pd.DataFrame(rows).to_csv(index=False).encode("utf-8-sig"),"nyhetshendelser.csv","text/csv",width="stretch")
    st.subheader("Geopolitisk radar · Hormuz og olje")
    st.caption("Søker etter hendelser uten krav om at aksjen nevnes. Overskrifter er ikke bekreftede fakta eller kjøpssignaler.")
    from macro_events import fetch_hormuz, exposure_rows
    if st.button("Skann Hormuzstredet",key="macro_hormuz"):
        st.session_state.pop("macro_hormuz_events",None)
        try:
            with st.spinner("Henter globale hendelser …"):
                st.session_state.macro_hormuz_events=fetch_hormuz()
        except Exception:
            st.warning("Hendelseskilden er utilgjengelig.")
    if "macro_hormuz_events" in st.session_state:
        events=st.session_state.macro_hormuz_events
        if events:
            st.dataframe(pd.DataFrame(events),hide_index=True,column_config={"Lenke":st.column_config.LinkColumn("Original")})
            rows=exposure_rows(events,snapshot.get("prices") if snapshot else None)
            if rows:
                st.dataframe(pd.DataFrame(rows),hide_index=True,column_config={c:st.column_config.NumberColumn(c,format="percent") for c in ("Brent siste dagsendring","Aksje siste dagsendring")})
                st.caption("Dagsendringer er kun kontekst, ikke hendelsesavkastning. Eksponering er en manuell hypotese; sikring, valuta og forventninger kan endre retningen.")
            else:
                st.warning("Motstridende hendelser: ingen retningshypotese.")
        else:
            st.info("Ingen kvalifiserte overskrifter. Dette bekrefter ikke at stredet er åpent.")
    with st.container(border=True):
        st.markdown("#### Offisielle selskapsmeldinger")
        c1,c2=st.columns(2)
        c1.link_button("Oslo Børs · NewsWeb","https://newsweb.oslobors.no/",width="stretch")
        c2.link_button("USA · SEC EDGAR","https://www.sec.gov/edgar/search/",width="stretch")
        st.caption("Offisielle meldinger må verifiseres hos kilden. Automatisk NewsWeb-feed med avklart gratis lisens er ikke bekreftet; derfor lenkes det til nettsiden. EDGAR lenkes foreløpig til offentlig søk.")
    with st.expander("Metode, begrensninger og kostnader"):
        st.write("Regler for norske og engelske overskrifter gjenkjenner blant annet guiding, resultatvarsel, kontrakter, tilbakekjøp, emisjoner og driftsavvik. Spekulasjon, negasjon og motstridende signaler merkes som uklare eller blandede. Deduplisering på tittel og URL; dette er ikke full hendelsesdeduplisering. GDELTs tidspunkt er når artikkelen ble sett, ikke sikker publiseringsdato. Score er et ferskhetsvektet gjennomsnitt av -2 til +2 regelpoeng × 50, med 3 dagers halveringstid. Ingen gevinstsannsynlighet eller posisjonsendring.")
        st.markdown("Kilder: [GDELT DOC API](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/) · [Yahoo Finance via yfinance](https://ranaroussi.github.io/yfinance/). Bare overskrifter, kildelenker og metadata. Gratis bruk kan ha vilkår og begrensninger.")
        st.write("Finnhub, betalt Alpha Vantage-nyhetsanalyse og LLM-API er ikke aktivert. Ingen automatisk innsamling eller fakturering.")

def _plot_weather(f):
    selection=[field for field in FIELD_LABELS if field in f and f[field].notna().any()]
    if not selection: return
    field=st.selectbox("Variabel i prognosegraf",selection,format_func=lambda x:FIELD_LABELS[x],key="weather_graph_field")
    d=f[[field]].dropna().rename(columns={field:"Verdi"}).rename_axis("Dato").reset_index()
    chart=alt.Chart(d).mark_bar(color="#228788",cornerRadiusTopLeft=3,cornerRadiusTopRight=3).encode(x=alt.X("Dato:T",title=None,axis=alt.Axis(format="%d.%m",labelAngle=0)),y=alt.Y("Verdi:Q",title=FIELD_LABELS[field],scale=alt.Scale(zero=field not in ("temperature_2m_max","temperature_2m_min","sea_surface_temperature"))),tooltip=[alt.Tooltip("Dato:T",format="%d.%m.%Y"),alt.Tooltip("Verdi:Q",format=".1f")]).properties(height=260)
    st.altair_chart(chart,width="stretch")

def render_weather_page(snapshot=None,initial_symbol=None):
    st.title("Værradar")
    st.caption("Værfølsomme instrumenter, representative regioner og målbare avvik – ikke en kursprognose.")
    if snapshot and snapshot.get("demo"):
        st.info("Værradaren er deaktivert med syntetiske markedsdata.")
        return
    items=exposure_table()
    df=pd.DataFrame(items)
    with st.container(border=True):
        left,right=st.columns([1,2])
        markets=["Alle"]+sorted(df.Marked.unique().tolist())
        market=left.selectbox("Marked",markets,index=markets.index("Oslo Børs"),key="weather_market")
        view=df if market=="Alle" else df[df.Marked==market]
        kinds=["Alle"]+sorted(view.Type.unique().tolist())
        kind=left.selectbox("Værtype",kinds,format_func=lambda x:{"kraft":"Kraft / nedbør","gass":"Gass / temperatur","hav":"Offshore / bølger","sjømat":"Sjømat / sjøtemperatur","landbruk":"Landbruk / avling"}.get(x,x),key=f"weather_kind_{market}")
        if kind!="Alle": view=view[view.Type==kind]
        choices=view.Ticker.tolist()
        if not choices: st.info("Ingen kartlagte instrumenter."); return
        default=choices.index(initial_symbol) if initial_symbol in choices else 0
        symbol=right.selectbox("Instrument",choices,index=default,format_func=format_asset,key=f"weather_symbol_{market}_{kind}")
        e=right.selectbox("Representativt område",exposures(symbol),format_func=lambda x:x.area,key=f"weather_exposure_{symbol}")
        st.write(f"**{e.level}:** {e.mechanism}")
        refresh=st.button("Hent værprognose og sesongreferanse",type="primary",width="stretch",key="weather_fetch")
        st.caption("Open-Meteo, gratis ikke-kommersiell tilgang. Kun på forespørsel; prognosecache 3 timer, historikkcache 24 timer.")
    today=datetime.now(timezone.utc).date()
    if refresh:
        with st.spinner("Henter værdata for valgt region …"):
            try:
                f=cached_forecast(e,today)
                try:
                    h=cached_history(e,today); hist_ok=True
                except Exception:
                    h=pd.DataFrame(); hist_ok=False
                st.session_state.weather_radar=(symbol,e,f,h,hist_ok,datetime.now(timezone.utc).isoformat(timespec="minutes"))
            except Exception:
                st.session_state.pop("weather_radar",None)
                st.error("Værkilden er utilgjengelig eller returnerte ufullstendige data. Prøv senere; ingen betalt reservekilde.")
    saved=st.session_state.get("weather_radar")
    if saved and saved[:2]==(symbol,e):
        _,_,f,h,hist_ok,stamp=saved
        st.caption(f"Hentet {stamp} · prognose {f.index[0].date()}–{f.index[-1].date()} UTC")
        if not hist_ok: st.warning("Historisk værreferanse er utilgjengelig. Avvik kan ikke beregnes.")
        table=metrics(e,f,h)
        cols=st.columns(len(table))
        for col,row in zip(cols,table):
            v=row["Prognose"]; dev=row["Avvik"]
            col.metric(row["Variabel"],"–" if v is None else f"{v:.1f} {row['Enhet']}",None if dev is None else f"{dev:+.1f} {row['Enhet']} mot referanse",delta_color="off")
        st.subheader("Prognose og forventet avvik")
        st.dataframe(pd.DataFrame(table),hide_index=True,width="stretch",column_config={x:st.column_config.NumberColumn(x,format="%.1f") for x in ("Prognose","Referanse","Avvik")})
        _plot_weather(f)
        if e.kind in ("hav","sjømat"): st.caption("Marine prognoser: seks hele UTC-døgn, ingen historisk marine sesongreferanse. Bølger er signifikant bølgehøyde; havtemperatur er overflateproxy, ikke måling på oppdrettslokalitet.")
        else: st.caption("Sju hele UTC-døgn. Referanse er gjennomsnitt av tilsvarende fullstendige perioder de fem foregående årene (minst tre). Væravvik vurderes mot referansespennet. Grad­dager: 18 °C base, beregnet med gjennomsnitt av maks/min temperatur.")
    st.subheader("Kartlagt væreksponering")
    st.dataframe(view[["Ticker","Navn","Type","Eksponering","Representative områder"]],hide_index=True,width="stretch",height=320)
    if e.kind=="kraft":
        st.link_button("NVE · ukentlig magasinstatistikk","https://www.nve.no/energi/analyser-og-statistikk/magasinstatistikk/")
    with st.expander("Datakilder og tolkning"):
        st.write("Områdene er manuelt utvalgte proxyer, ikke en kartlegging av faktisk selskapsproduksjon, fartøy eller kraftavtaler. Kan være relevant for råvaretilbud, energietterspørsel, biologisk risiko og driftsavvik; retningen på aksjekursen er usikker. Ingen direkte innvirkning på rangering eller vekter. Historisk vær er ikke det samme som historiske varsler.")
        st.markdown("Kilder: [Open-Meteo Forecast](https://open-meteo.com/en/docs), [Historical Weather](https://open-meteo.com/en/docs/historical-weather-api), [Marine Weather](https://open-meteo.com/en/docs/marine-weather-api). Marine modeller blant annet ECMWF, NOAA, DWD og E.U. Copernicus Marine Service. Gratis for ikke-kommersiell bruk; [vilkår og grenser](https://open-meteo.com/en/pricing).")
