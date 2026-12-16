import datetime as dt
import json
import html
import altair as alt
import urllib.parse
import urllib.request
import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf
from tracker import ASSETS,FX,FX_CROSS,RELATED,REGIONS,screen,features,fundamental,to_nok,portfolio,probability,lag_study,commodity_equity_lag

from risk_engine import BENCHMARKS, BENCHMARK_NAMES, benchmark_for, enrich, risk_fundamentals, LABELS

st.set_page_config(page_title="Investment Signal Tracker",page_icon="📈",layout="wide")
st.markdown("""<style>
.block-container{max-width:1420px;padding-top:1.6rem;padding-bottom:3rem}
[data-testid="stSidebar"]{background:#eaf0f6;border-right:1px solid #d5dfe9}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p{color:#34465a}
[data-testid="stMetric"]{background:#fff;border:1px solid #dce5ee;border-radius:15px;padding:13px 17px;box-shadow:0 2px 4px #1330490b}
[data-testid="stMetricValue"]{font-size:1.65rem;color:#17364b;font-weight:700}
[data-testid="stMetricLabel"]{color:#52657a}
[data-testid="stVerticalBlockBorderWrapper"]{border-radius:15px}
[data-testid="stRadio"] [role="radiogroup"]{flex-wrap:wrap;gap:5px 13px}
[data-testid="stRadio"] label{padding:4px 2px}
h1,h2,h3{letter-spacing:-.025em;color:#102d43}
.ist-hero{background:#142e45;border:1px solid #294b60;border-radius:18px;padding:24px 26px;margin-bottom:10px;color:#ecf5fa}
.ist-hero h1{margin:0 0 4px;color:#fff;font-size:2.05rem;line-height:1.15}
.ist-hero p{margin:0;color:#c4d6e3;font-size:.94rem}
.ist-eyebrow{font-size:.76rem;font-weight:600;color:#75dbcb;letter-spacing:.08em;margin-bottom:8px}
.ist-risk{font-size:.79rem;padding:5px 9px;border-radius:20px;display:inline-block;font-weight:650;border:1px solid;white-space:nowrap}
.ist-signal{color:#0a7c6c;font-weight:650;font-size:.9rem}
.ist-score{font-size:1.65rem;font-weight:750;color:#142e45;line-height:1.1}
.ist-muted{font-size:.8rem;color:#5b6b7b}
.ist-card-name{font-size:1rem;font-weight:700;color:#17364b}
@media(max-width:700px){.block-container{padding-top:1rem}.ist-hero{padding:17px}.ist-hero h1{font-size:1.55rem}[data-testid="stMetricValue"]{font-size:1.35rem}}
</style>""",unsafe_allow_html=True)
st.markdown("""<div class="ist-hero"><div class="ist-eyebrow">MARKEDSANALYSE · v3.0</div><h1>Investment Signal Tracker</h1><p>Oslo Børs og globale markeder · risikoprofil, signaler og papirsimulering</p></div>""",unsafe_allow_html=True)
MACROS={"OSEBX.OL":"Oslo Børs (OSEBX)","DX-Y.NYB":"USD-indeks","USDNOK=X":"USD/NOK","^VIX":"VIX","^TNX":"USA 10-årsrente (indeks)","BZ=F":"Brent-olje"}
MARKETS=["Oslo Børs","USA","Europa","Asia","Råvarer","ETF"]
RISK_COLORS=[("#e3f4ef","#0a6d5d"),("#fff5d9","#926000"),("#ffe8d7","#a94614"),("#fbe1e7","#a52544")]
def risk_badge(grade,label):
    bg,fg=RISK_COLORS[int(grade)]
    st.markdown(f'<span class="ist-risk" style="background:{bg};color:{fg};border-color:{fg}22">{html.escape(str(label))} risiko</span>',unsafe_allow_html=True)
def pct(x): return f"{x:+.1%}" if pd.notna(x) else "–"
def num(x,dec=1): return f"{x:.{dec}f}" if pd.notna(x) else "–"
def nok_text(x):
    return f"{x/1e6:,.1f} mill. kr" if pd.notna(x) and x>=1e6 else f"{x:,.0f} kr" if pd.notna(x) else "–"
def choose_instrument(symbol):
    st.session_state.page="Instrument"
    st.session_state.detail_symbol=symbol
def oslo_only():
    st.session_state.market_groups=["Oslo Børs"]
    st.session_state.scan_requested=True
@st.cache_data(ttl=3600,show_spinner=False,max_entries=8)
def prices_for(symbols,period):
    raw=yf.download(list(symbols),period=period,interval="1d",auto_adjust=False,group_by="ticker",threads=4,progress=False,timeout=15)
    if raw is None or raw.empty: return pd.DataFrame(),pd.DataFrame(),pd.DataFrame()
    def extract(field):
        acc={}
        if isinstance(raw.columns,pd.MultiIndex):
            for sym in symbols:
                if (sym,field) in raw.columns: acc[sym]=raw[(sym,field)]
                elif (field,sym) in raw.columns: acc[sym]=raw[(field,sym)]
        elif len(symbols)==1 and field in raw: acc[symbols[0]]=raw[field]
        df=pd.DataFrame(acc)
        if len(df):
            df.index=pd.to_datetime(df.index,utc=True).tz_convert(None).normalize()
            df=df[~df.index.duplicated(keep="last")].sort_index().dropna(how="all")
            df=df[df.index<pd.Timestamp(dt.datetime.now(dt.timezone.utc).date())]
        return df
    quoted=extract("Close"); adj=extract("Adj Close")
    # Fallback to raw close only when an entire adjusted series is missing (not mixed day by day).
    prices=adj.copy()
    for sym in quoted:
        if sym not in prices or prices[sym].notna().sum()==0: prices[sym]=quoted[sym]
    return prices,extract("Volume"),quoted

@st.cache_data(ttl=21600,show_spinner=False,max_entries=150)
def info_for(symbol):
    return yf.Ticker(symbol).get_info() or {}
@st.cache_data(ttl=21600,show_spinner=False,max_entries=100)
def catalysts_for(symbol):
    ticker=yf.Ticker(symbol); dates=[]; revisions=pd.DataFrame(); errors=[]
    try:
        cal=ticker.calendar or {}
        dates=[str(pd.Timestamp(d).date()) for d in cal.get("Earnings Date",[]) if pd.notna(d)]
    except Exception as e: errors.append("Resultatkalender: "+str(e)[:150])
    try:
        rev=ticker.get_eps_revisions()
        if isinstance(rev,pd.DataFrame) and not rev.empty:
            cols=[x for x in ["upLast7days","downLast7days","upLast30days","downLast30days"] if x in rev]
            if cols:
                revisions=rev[cols].reset_index()
                revisions=revisions.rename(columns={revisions.columns[0]:"Periode","upLast7days":"Opp 7d","downLast7days":"Ned 7d","upLast30days":"Opp 30d","downLast30days":"Ned 30d"})
    except Exception as e: errors.append("Estimaterevisjoner: "+str(e)[:150])
    return dates,revisions,errors

@st.cache_data(ttl=3600,show_spinner=False,max_entries=100)
def news_for(symbol):
    t=yf.Ticker(symbol); items=t.get_news(count=8) or []
    rows=[]
    for entry in items:
        a=entry.get("content",entry)
        url=(a.get("canonicalUrl") or {}).get("url") or (a.get("clickThroughUrl") or {}).get("url") or a.get("link")
        if isinstance(url,str) and url.startswith(("https://","http://")):
            rows.append({"Tittel":str(a.get("title","")),"Kilde":str((a.get("provider") or {}).get("displayName") or a.get("publisher","")),"Publisert":str(a.get("pubDate") or ""),"Lenke":url})
    return pd.DataFrame(rows)
@st.cache_data(ttl=43200,show_spinner=False,max_entries=30)
def weather_for(lat,lon):
    daily="temperature_2m_max,temperature_2m_min,precipitation_sum"
    # Fixed locations, no user input to network host.
    def fetch(host,path,params):
        url="https://"+host+path+"?"+urllib.parse.urlencode(params)
        with urllib.request.urlopen(url,timeout=25) as resp: data=json.load(resp)
        if "daily" not in data: raise ValueError(data.get("reason","Mangler værdata"))
        frame=pd.DataFrame(data["daily"]); frame.index=pd.to_datetime(frame.pop("time"))
        return frame.apply(pd.to_numeric,errors="coerce").sort_index()
    today=dt.date.today()
    base=dict(latitude=lat,longitude=lon,daily=daily,timezone="UTC")
    hist=fetch("archive-api.open-meteo.com","/v1/archive",dict(base,start_date=str(today-dt.timedelta(days=365*6)),end_date=str(today-dt.timedelta(days=8))))
    forecast=fetch("api.open-meteo.com","/v1/forecast",dict(base,forecast_days=14))
    return hist,forecast

@st.cache_data(ttl=21600,show_spinner=False,max_entries=2)
def salmon_data():
    payload={"query":[{"code":"VareGrupper2","selection":{"filter":"item","values":["01"]}},{"code":"ContentsCode","selection":{"filter":"item","values":["Vekt","Kilopris"]}},{"code":"Tid","selection":{"filter":"top","values":["104"]}}],"response":{"format":"json-stat2"}}
    req=urllib.request.Request("https://data.ssb.no/api/v0/no/table/03024",data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=25) as response: j=json.load(response)
    # Verify the dimension order; no silent reinterpretation of a reshaped payload.
    if j["id"]!=["VareGrupper2","ContentsCode","Tid"] or j["size"][:2]!=[1,2]: raise ValueError("SSB endret tabellformat")
    codes=j["dimension"]["ContentsCode"]["category"]["index"]
    weeks=j["dimension"]["Tid"]["category"]["index"]
    if isinstance(weeks,dict): weeks=sorted(weeks,key=weeks.get)
    if isinstance(codes,list): codes={k:i for i,k in enumerate(codes)}
    values=j["value"]
    if isinstance(values,dict): values=[values.get(str(i)) for i in range(int(np.prod(j["size"])))]
    array=np.array(values,dtype=float).reshape(j["size"])
    dates=pd.DatetimeIndex([dt.date.fromisocalendar(int(w[:4]),int(w[-2:]),7) for w in weeks])
    out=pd.DataFrame({"Kilopris NOK":array[0,codes["Kilopris"],:],"Volum tonn":array[0,codes["Vekt"],:]},index=dates)
    return out.sort_index(),str(j.get("updated","Ukjent"))

def demo_prices(symbols):
    idx=pd.bdate_range(end=pd.Timestamp(dt.date.today())-pd.Timedelta(days=1),periods=1500)
    rng=np.random.default_rng(923)
    prices=pd.DataFrame({sym:100*np.exp(np.cumsum(rng.normal(.0003,.012,len(idx)))) for sym in symbols},index=idx)
    volume=pd.DataFrame({sym:rng.integers(10000,200000,len(idx)) for sym in symbols},index=idx)
    return prices,volume,prices.copy()

with st.sidebar:
    st.subheader("Markedsskanner")
    groups=st.multiselect("Markeder",MARKETS,default=["Oslo Børs"],key="market_groups")
    period=st.selectbox("Kurshistorikk",["2y","5y","10y"],index=1)
    custom=st.text_input("Ekstra symboler (maks 10)",placeholder="F.eks. OR.PA, MAERSK-B.CO")
    extra=list(dict.fromkeys(x.strip().upper() for x in custom.split(",") if x.strip() and len(x.strip())<=20 and all(c.isalnum() or c in ".-^=" for c in x.strip())))[:10]
    symbols=list(dict.fromkeys([sym for sym,a in ASSETS.items() if a[1] in groups]+extra))
    st.caption(f"{len(symbols)} instrumenter i valgt univers")
    side_refresh=st.button("Oppdater kurser",type="primary",use_container_width=True,key="side_refresh")
    demo=st.button("Prøv med syntetiske testdata",use_container_width=True)
    st.divider()
    st.caption("Dagskurser · Yahoo Finance via yfinance · Open-Meteo · SSB. Ingen API-nøkkel. Ingen handel.")
    
main1,main2,main3=st.columns([1.2,1.0,2.5])
refresh=main1.button("Skann valgte markeder",type="primary",use_container_width=True,key="main_refresh") or side_refresh or st.session_state.pop("scan_requested",False)
main2.button("Kun Oslo Børs",use_container_width=True,on_click=oslo_only)
main3.caption("Signalscore er ikke sannsynlighet for gevinst. Historisk risiko er ikke maksimal mulig risiko.")
if "market_snapshot" not in st.session_state or (st.session_state.market_snapshot is not None and "risk" not in st.session_state.market_snapshot): st.session_state.market_snapshot=None
if refresh or demo:
    if not symbols: st.error("Velg minst ett marked eller ticker.")
    else:
        currencies={ASSETS[s][2] for s in symbols if s in ASSETS}
        fx_symbols=[v for c,v in FX.items() if c in currencies]
        for c,v in FX_CROSS.items():
            if c in currencies: fx_symbols.extend([FX["USD"],v])
        benchmarks=[benchmark_for(sym) for sym in symbols if benchmark_for(sym)]
        query=tuple(dict.fromkeys(symbols+fx_symbols+list(MACROS)+benchmarks+["VT","SPY"]))
        try:
            with st.spinner("Henter kurser og beregner signaler …"):
                p,volumes,quoted=demo_prices(query) if demo else prices_for(query,period)
                if p.empty: raise ValueError("Datakilden svarte uten kurser.")
                ranked,errors=screen(p,symbols)
                if ranked.empty: raise ValueError("Ingen instrumenter hadde nok fersk historikk.")
                ranked,risk=enrich(p,volumes,ranked,quoted)
                st.session_state.market_snapshot={"prices":p,"ranked":ranked,"risk":risk,"errors":errors,"symbols":symbols,"demo":demo,"time":dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")}
                st.session_state.fundamentals={}
                st.session_state.pop('weather_snapshot',None)
        except Exception as e:
            st.error(f"Oppdatering mislyktes: {e}. Eventuell tidligere analyse er beholdt.")
snap=st.session_state.market_snapshot
if snap is None:
    st.subheader("Velg marked og start analysen")
    a,b,c=st.columns(3)
    a.metric("Instrumenter",len(ASSETS)); b.metric("Oslo-noterte aksjer",sum(x[1]=="Oslo Børs" for x in ASSETS.values())); c.metric("Papirkapital","10 000 kr")
    st.write("Start med **Kun Oslo Børs** eller **Skann valgte markeder**. Deretter vises kandidater, forklarende signaler og risikoprofil.")
    st.info("Forskningsverktøy. Ingen ordre sendes. Syntetiske testdata er tilgjengelige i sidepanelet.")
    st.stop()
p=snap["prices"]; rank=snap["ranked"]; risk=snap["risk"]; is_demo=snap["demo"]
if is_demo: st.error("DEMO: Alle priser, volum og resultater er syntetiske.")
st.caption(f"Oppdatert {snap['time']} UTC · {len(rank)}/{len(snap['symbols'])} analysert · siste kursdato varierer mellom børser")
if len(rank)<len(snap["symbols"])*.85:
    st.warning(f"Ufullstendig datadekning ({len(rank)}/{len(snap['symbols'])}). Yahoo kan begrense antall forespørsler. Ikke tolk listen som full markedsskanning; prøv senere eller velg ett mindre utvalg.")
if symbols!=snap["symbols"]: st.info("Markedsvalget er endret; skann igjen for å bruke det nye utvalget.")
c1,c2,c3,c4=st.columns(4)
c1.metric("Analysert",len(rank)); c2.metric("Kjøpskandidater",int(rank.Signal.eq("Kjøpskandidat").sum())); c3.metric("Avvent",int(rank.Signal.eq("Avvent").sum())); c4.metric("Høy / svært høy risiko",int(rank.Risikograd.ge(2).sum()))
tab=st.radio("Visning",["Markedsoversikt","Oslo Børs","Instrument","Risiko","Selskaper","Datadrivere","Vær og lag","Portefølje","Modellkontroll","Papirlogg"],horizontal=True,label_visibility="collapsed",key="page")
def table(df):
    st.dataframe(df,hide_index=True,use_container_width=True)
def fmt(x): return f"{x:.1%}" if pd.notna(x) else "–"
def candidate_cards(frame):
    candidates=frame[frame.Signal.eq("Kjøpskandidat")].sort_values("Score",ascending=False).head(3)
    if candidates.empty:
        st.info("Ingen positive tekniske kandidater i dette utvalget.")
        return
    st.subheader("Høyest teknisk rangerte kjøpskandidater")
    cols=st.columns(len(candidates))
    for col,(_,r) in zip(cols,candidates.iterrows()):
        with col:
            with st.container(border=True):
                st.markdown(f'<div class="ist-card-name">{html.escape(r.Navn)}</div><div class="ist-muted">{html.escape(r.Ticker)} · {html.escape(r.Marked)}</div>',unsafe_allow_html=True)
                risk_badge(r.Risikograd,r.Risiko)
                st.markdown(f'<div class="ist-score">{r.Score:.2f}</div><div class="ist-muted">Teknisk rangscore</div>',unsafe_allow_html=True)
                st.write(f"**{pct(r.Momentum63)}** siste 63 handelsdager")
                st.caption(f"Nedsidescenario 21d: {pct(r.Stress21)} · {r.RisikoValuta}")
                st.button("Åpne analyse",key="card_"+r.Ticker+"_"+tab,on_click=choose_instrument,args=(r.Ticker,),use_container_width=True)
def styled_rank(view):
    display=view[["Ticker","Navn","Signal","Risiko","RisikoValuta","Score","Momentum63","RelStyrke","Risikovol","Stress21","RSI","VolumRatio","Bekreftelser","Dato"]].copy()
    display=display.rename(columns={"RisikoValuta":"Risikovaluta","Momentum63":"63d avk.","RelStyrke":"Mot indeks 63d","Risikovol":"Årlig vol.","Stress21":"21d 10%-persentil","VolumRatio":"Volum x"})
    for col in ["63d avk.","Mot indeks 63d","Årlig vol.","21d 10%-persentil"]: display[col]=display[col].map(fmt)
    display.Score=display.Score.round(2); display.RSI=display.RSI.round(0); display["Volum x"]=display["Volum x"].round(2)
    def color_risk(v):
        i=LABELS.index(v); bg,fg=RISK_COLORS[i]; return f"background-color: {bg}; color: {fg}; font-weight: bold"
    def color_signal(v): return "color:#087867;font-weight:bold" if v=="Kjøpskandidat" else "color:#ac3047" if "Salg" in v else "color:#85600f"
    st.dataframe(display.style.map(color_risk,subset=["Risiko"]).map(color_signal,subset=["Signal"]),hide_index=True,use_container_width=True,column_config={"Score":st.column_config.NumberColumn("Score",format="%.2f"),"RSI":st.column_config.NumberColumn("RSI",format="%.0f")})
def risk_panel(symbol, position=None):
    d=risk[symbol]; risk_badge(d["grade"],d["level"])
    a,b,c=st.columns(3)
    a.metric("Årlig volatilitet (63d)",fmt(d["vol63"])); b.metric("Største fall (opptil 252d)",fmt(d["max_dd"])); c.metric("21d historisk 10%-persentil",fmt(d["q21"]))
    st.caption(f"Risikoberegninger i {d['basis']}. Resultatene er historiske, ikke tapsgarantier, sannsynlighetsprognoser eller en investeringsanbefaling.")
    aa,bb=st.columns(2); aa.metric("Gj.snitt. verste 5 % dagsutfall",fmt(d["es95"])); bb.metric("Median dagsomsetning (20d)",nok_text(d["turnover"]))
    if position is not None:
        if d["basis"]=="NOK":
            st.write(f"Historisk 21d-persentil tilsvarer **{position*d['q21']:+,.0f} kr** på et hypotetisk beløp på {position:,.0f} kr, før kostnader. Større tap er mulig.")
        else: st.info("Kronebeløp vises ikke når vi mangler pålitelig NOK-risiko, eller instrumentet er en futuresindikator.")
    if d["cautions"]:
        for flag in d["cautions"]: st.write("• "+flag)
    else: st.caption("Ingen av de målte tilleggstersklene slo ut. Det betyr ikke at investeringen er trygg.")
def stat_table(a,b):
    rows=[]
    for k,v in a.items():
        def val(x): return "–" if x is None else f"{x:.2f}" if "Sharpe" in k else fmt(x)
        rows.append({"Måltall":k,"Strategi":val(v),"Referanse":val(b.get(k))})
    table(pd.DataFrame(rows))

if tab in ("Markedsoversikt","Oslo Børs"):
    universe=rank[rank.Marked=="Oslo Børs"].copy() if tab=="Oslo Børs" else rank.copy()
    if universe.empty:
        st.info("Ingen Oslo-kurser i siste skann. Trykk Kun Oslo Børs øverst.")
    else:
        if tab=="Oslo Børs":
            st.subheader("Oslo Børs")
            if "OSEBX.OL" in p and p["OSEBX.OL"].notna().sum()>64:
                index=p["OSEBX.OL"].dropna(); m=(index.iloc[-1]/index.iloc[-64]-1)
                a,b,c=st.columns(3); a.metric("OSEBX, siste",f"{index.iloc[-1]:,.1f}"); b.metric("OSEBX, 63 handelsdager",pct(m)); c.metric("Oslo-aksjer analysert",len(universe))
                st.line_chart(index.tail(126).rename("OSEBX"))
            else: st.warning("OSEBX-kurs ikke tilgjengelig. Indeksrelativ styrke skjules.")
        candidate_cards(universe)
        st.subheader("Kandidatlisten")
        a,b,c,d=st.columns(4)
        market=a.selectbox("Marked",["Alle"]+list(universe.Marked.unique()),key="filter_market_"+tab)
        signal=b.selectbox("Signal",["Alle","Kjøpskandidat","Avvent","Salgskandidat / unngå"],key="filter_signal_"+tab)
        risk_filter=c.multiselect("Historisk risiko",LABELS,default=LABELS,key="filter_risk_"+tab)
        sortkey=d.selectbox("Sorter",["Teknisk score","Lavest risiko","Relativ styrke","Signalbekreftelser"],key="filter_sort_"+tab)
        v=universe[universe.Risiko.isin(risk_filter)]
        if market!="Alle": v=v[v.Marked==market]
        if signal!="Alle": v=v[v.Signal==signal]
        if sortkey=="Lavest risiko": v=v.sort_values(["Risikograd","Score"],ascending=[True,False])
        elif sortkey=="Relativ styrke": v=v.sort_values("RelStyrke",ascending=False,na_position="last")
        elif sortkey=="Signalbekreftelser": v=v.sort_values(["Bekreftelser","Score"],ascending=False)
        else: v=v.sort_values("Score",ascending=signal=="Salgskandidat / unngå")
        styled_rank(v)
        st.download_button("Eksporter signaler og risiko (CSV)",v.to_csv(index=False).encode("utf-8-sig"),"signals_risk.csv","text/csv",key="export_"+tab)
        st.caption("Kjøpskandidat = original trend/momentum-heuristikk. Ekstra bekreftelser vises separat; de er ikke testet som del av strategien.")
        st.subheader("Kandidater fordelt på risiko")
        counts=universe.groupby(["Risiko","Signal"],observed=True).size().rename("Antall").reset_index()
        chart=alt.Chart(counts).mark_bar(cornerRadiusTopLeft=3,cornerRadiusTopRight=3).encode(x=alt.X("Risiko:N",sort=LABELS,title=None),y=alt.Y("Antall:Q",title="Instrumenter"),color=alt.Color("Signal:N",scale=alt.Scale(domain=["Kjøpskandidat","Avvent","Salgskandidat / unngå"],range=["#159b87","#d5a647","#c25770"])),tooltip=["Risiko","Signal","Antall"]).properties(height=240)
        st.altair_chart(chart,use_container_width=True)
    st.subheader("Markedsbilde")
    macro=[]
    for key,name in MACROS.items():
        if key in p:
            ss=p[key].dropna()
            if len(ss)>21: macro.append({"Indikator":name,"Siste":round(ss.iloc[-1],2),"Endring 20 dager":pct(ss.iloc[-1]/ss.iloc[-21]-1),"Dato":str(ss.index[-1].date())})
    if macro: table(pd.DataFrame(macro))
    if snap["errors"]:
        with st.expander(f"Datakvalitet · {len(snap['errors'])} instrumenter uten resultat"):
            table(pd.DataFrame(list(snap["errors"].items()),columns=["Ticker","Årsak"]))
elif tab=="Instrument":
    default=st.session_state.get("detail_symbol",rank.Ticker.iloc[0])
    if default not in rank.Ticker.tolist(): st.session_state.detail_symbol=rank.Ticker.iloc[0]
    symbol=st.selectbox("Instrument",rank.Ticker.tolist(),key="detail_symbol",format_func=lambda x:f"{x} · {ASSETS.get(x,(x,))[0]}")
    r=rank[rank.Ticker==symbol].iloc[0]; d=risk[symbol]
    st.subheader(f"{r.Navn} · {r.Ticker}")
    st.write(f"**{r.Signal}** · {r.Marked} / {r.Sektor} · Kurs per {r.Dato}")
    a,b,c=st.columns(3); a.metric("Teknisk score",f"{r.Score:.2f}"); b.metric("6 mnd. momentum",pct(r.Momentum126)); c.metric("RSI (14d)",num(d["rsi"],0))
    pp=p[symbol].dropna()
    chart=pd.DataFrame({"Kurs":pp,"SMA50":pp.rolling(50).mean(),"SMA200":pp.rolling(200).mean()}).tail(350).reset_index()
    chart=chart.rename(columns={chart.columns[0]:"Dato"}).melt(id_vars="Dato",var_name="Serie",value_name="Verdi").dropna()
    line=alt.Chart(chart).mark_line().encode(x="Dato:T",y=alt.Y("Verdi:Q",scale=alt.Scale(zero=False)),color=alt.Color("Serie:N",scale=alt.Scale(domain=["Kurs","SMA50","SMA200"],range=["#147d86","#e7a532","#7894ae"])),tooltip=["Dato:T","Serie:N",alt.Tooltip("Verdi:Q",format=".2f")]).properties(height=330)
    st.altair_chart(line,use_container_width=True)
    st.subheader("Hvorfor får instrumentet dette signalet?")
    a,b=st.columns(2)
    with a:
        st.markdown("**Tekniske stemmer**")
        f=features(pp).iloc[-1]
        for label,positive in [("Kurs over SMA200",f.trend>0),("SMA50 over SMA200",f.cross>0),("Positivt 63d momentum",f.m63>0),("Positivt 126d momentum",f.m126>0)]:
            st.write(("✓ " if positive else "− ")+label)
    with b:
        st.markdown("**Supplerende evidens**")
        st.write(f"Relativ styrke: {pct(d['rel'])} mot {BENCHMARK_NAMES.get(d['benchmark'],'ingen lokal referanse')}")
        st.write(f"Volum mot 20d median: {num(d['vol_ratio'],2)}×")
        st.write(f"Avstand til tidligere 55d topp: {pct(d['breakout'])}")
        for flag in d["flags"]: st.write("✓ "+flag)
        if not d["flags"]: st.caption("Ingen positive tilleggsbekreftelser målt.")
    st.subheader("Risikoprofil")
    risk_panel(symbol)
    if not is_demo and r.Marked not in ("Råvarer","ETF","Egendefinert"):
        if st.button("Hent selskapets regnskap og risikofaktorer"):
            try: st.session_state.fundamentals[symbol]=info_for(symbol)
            except Exception as e: st.warning(f"Nøkkeltall utilgjengelig: {e}")
        info=st.session_state.fundamentals.get(symbol)
        if info:
            fs,details,n=fundamental(info); st.write(f"Fundamental score: {num(fs,2) if fs is not None else '–'} · dekning {n}/5")
            table(risk_fundamentals(info)); st.caption("Dagens rapporterte nøkkeltall vises separat. Ikke en historisk validert kredittvurdering.")
        if st.button("Hent resultatkalender og estimatrevisjoner"):
            try: st.session_state["catalyst_"+symbol]=catalysts_for(symbol)
            except Exception as e: st.warning(f"Kalender utilgjengelig: {e}")
        cat=st.session_state.get("catalyst_"+symbol)
        if cat is not None:
            dates,revisions,errors=cat
            st.markdown("**Resultatkalender og analytikernes EPS-revisjoner**")
            st.write("Mulig resultatdato ifølge kilden: "+(", ".join(dates) if dates else "Ikke tilgjengelig"))
            upcoming=[]
            for day in dates:
                try:
                    offset=(dt.date.fromisoformat(day)-dt.date.today()).days
                    if 0<=offset<=14: upcoming.append(day)
                except ValueError: pass
            if upcoming: st.warning("Resultatdato kan være innen 14 kalenderdager. Kursgap og økt volatilitet er mulig; sjekk selskapets offisielle kalender.")
            if not revisions.empty: table(revisions)
            else: st.info("Ingen EPS-revisjoner tilgjengelig fra datakilden.")
            for err in errors: st.caption(err)
            st.caption("Antall opp-/nedrevisjoner, ikke størrelsen på estimatendringen. Dekning varierer, særlig i Oslo. Dette er kontekst, ikke et trenet signal.")
    if not is_demo and st.button("Hent siste nyheter"):
        try:
            news=news_for(symbol)
            if news.empty: st.info("Ingen nyheter tilgjengelig.")
            else: st.dataframe(news,hide_index=True,use_container_width=True,column_config={"Lenke":st.column_config.LinkColumn("Kildeartikkel")})
        except Exception as e: st.warning(f"Nyhetsdata utilgjengelig: {e}")
    st.caption("Råvarefutures er prisindikatorer, ikke direkte handelbare aksjer. Nyheter og regnskap kan forklare en kandidat, men gir ingen garanti for avkastning.")
elif tab=="Risiko":
    st.subheader("Risikobildet")
    st.write("Historisk markedsrisiko graderes på volatilitet, største fall og gjennomsnittet av de verste 5 % dagsavkastningene. Den strengeste av tre terskler bestemmer klassen.")
    definition=pd.DataFrame({"Klasse":LABELS,"Volatilitet":["<15 %","15–<25 %","25–<40 %","≥40 %"],"Maks fall":["<10 %","10–<20 %","20–<35 %","≥35 %"],"Verste 5 % dagsutfall (tap)":["<1,8 %","1,8–<3 %","3–<5 %","≥5 %"]})
    with st.expander("Hvordan beregnes risikoklassen?"): table(definition)
    frame=rank.copy()
    only=st.checkbox("Vis bare kjøpskandidater",value=True)
    if only: frame=frame[frame.Signal.eq("Kjøpskandidat")]
    if len(frame):
        a,b=st.columns([2.2,1.4])
        with a:
            dots=alt.Chart(frame).mark_circle(size=68,opacity=.8).encode(x=alt.X("Risikovol:Q",title="Årlig historisk volatilitet",axis=alt.Axis(format=".0%")),y=alt.Y("Score:Q",title="Teknisk score"),color=alt.Color("Risiko:N",sort=LABELS,scale=alt.Scale(domain=LABELS,range=["#159b87","#c8a13d","#e0843d","#c25770"])),tooltip=["Ticker","Navn","Risiko","RisikoValuta",alt.Tooltip("Risikovol:Q",format=".1%"),alt.Tooltip("Stress21:Q",format=".1%"),alt.Tooltip("Score:Q",format=".2f")]).properties(height=290)
            st.altair_chart(dots,use_container_width=True)
        with b:
            st.markdown("**Fordeling av risiko**")
            for i,label in enumerate(LABELS):
                n=int(frame.Risiko.eq(label).sum()); risk_badge(i,label); st.progress(n/len(frame),text=f"{n} av {len(frame)}")
        styled_rank(frame.sort_values(["Risikograd","Score"],ascending=[True,False]))
    else: st.info("Ingen treff i utvalget.")
    st.subheader("Hva kan kursrisiko bety i kroner?")
    symbol=st.selectbox("Velg instrument",rank.Ticker.tolist(),key="risk_symbol",format_func=lambda x:f"{x} · {ASSETS.get(x,(x,))[0]}")
    position=st.number_input("Hypotetisk beløp (kr)",min_value=100,max_value=1000000,value=2000,step=100)
    risk_panel(symbol,position)
    st.caption("Ingen felles risikoklasse kan fange inn konkurs, regnskapssvindel, likviditetsstans, kursgap, endret korrelasjon eller politisk risiko. Likviditet og fundamentale risikofaktorer vises separat og må vurderes før et eventuelt kjøp.")
elif tab=="Selskaper":
    eligible=rank[~rank.Marked.isin(["Råvarer","ETF","Egendefinert"])].Ticker.tolist()
    if is_demo: st.info("Fundamentale data er deaktivert i demomodus.")
    elif not eligible: st.info("Velg aksjemarkeder.")
    else:
        selected=st.multiselect("Undersøk selskaper (maks 12 per oppdatering)",eligible,default=eligible[:5],max_selections=12,format_func=lambda s:f"{s} · {ASSETS[s][0]}")
        if st.button("Hent finansielle nøkkeltall"):
            progress=st.progress(0)
            for i,s in enumerate(selected):
                try: st.session_state.fundamentals[s]=info_for(s)
                except Exception as e: st.warning(f"{s}: {e}")
                progress.progress((i+1)/len(selected))
            progress.empty()
        rows=[]
        for s in selected:
            info=st.session_state.fundamentals.get(s)
            if info is None: continue
            fs,details,n=fundamental(info)
            momentum=float(rank[rank.Ticker==s].Score.iloc[0])
            composite=None if fs is None else .65*np.tanh(momentum)+.35*fs
            technical=rank.loc[rank.Ticker==s,"Signal"].iloc[0]
            combined="Utilstrekkelige data" if composite is None else "Kjøpskandidat" if composite>.25 and technical=="Kjøpskandidat" else "Salgskandidat / unngå" if composite<-.25 and technical=="Salgskandidat / unngå" else "Avvent"
            rows.append({"Ticker":s,"Samlet kandidatsignal":combined,"Fundamental score":fs,"Dekning":f"{n}/5","Kombinert forskningsscore":composite,"Sektor":info.get("sector","Ukjent")})
            with st.expander(f"{s} · nøkkeltall"):
                table(details.round(3)); st.write(f"Regnskapsdato ifølge kilde: {dt.datetime.fromtimestamp(info['mostRecentQuarter'],dt.timezone.utc).date() if isinstance(info.get('mostRecentQuarter'),(float,int)) and info['mostRecentQuarter']>0 else 'ukjent'}")
                st.caption("Vekst, margin og ROE er desimaler; gjeld/egenkapital er prosent. P/E er multiplikator. Negative inntjeningstall og finansselskaper kan gjøre disse sammenligningene misvisende.")
        if rows: table(pd.DataFrame(rows).sort_values("Kombinert forskningsscore",ascending=False,na_position="last").round(3))
        st.caption("Fundamental score er en enkel heuristikk, ikke sektorjustert verdsettelse. Dagens nøkkeltall er kun et øyeblikksbilde og inngår ikke i historisk testing. Kombinert score er separat fra hovedrangeringen og er ikke validert.")
elif tab=="Datadrivere":
    st.subheader("Data som kan styrke eller svekke et signal")
    st.caption("Nye datakilder skal testes med tilgjengelighetstidspunkt og out-of-sample før de får påvirke kjøp/salg automatisk.")
    st.markdown("**Nå beregnet per instrument**")
    table(pd.DataFrame([
        ("Trend og momentum","Kjernemodell","Positiv trend, flere tidshorisonter"),
        ("Relativ styrke","Separat bekreftelse","Avkastning relativt til lokal referanseindeks"),
        ("Volum","Separat bekreftelse","Siste dags volum mot foregående 20-dagers median"),
        ("RSI og kursbrudd","Separat bekreftelse","RSI 14d og brudd over tidligere 55d sluttkurs"),
        ("Regnskap","Ved forespørsel","Inntjening, marginer, gjeld og verdsettelse"),
        ("Resultatkalender og EPS-revisjoner","Ved forespørsel","Mulig rapportdato og antall opp-/nedrevisjoner; dekning varierer"),
        ("Vær og råvare-lag","Ved forespørsel","Geografiske væravvik og historisk korrelasjon"),
        ("Laksepris og eksportvolum","SSB, ved forespørsel","Næringsdata for Oslo-notert sjømat"),
    ],columns=["Data","Status","Tolkning"]))
    st.subheader("Sjømatradar · SSB")
    st.write("Offisiell ukentlig eksportpris og mengde for fersk oppdrettslaks. Relevant som kontekst for Mowi, SalMar, Lerøy og andre oppdrettere, ikke et direkte estimat på salgspris eller resultat.")
    if not is_demo and st.button("Hent SSBs laksepris og eksportvolum",type="primary"):
        try:
            with st.spinner("Henter 104 uker fra SSB …"): st.session_state.salmon=salmon_data()
        except Exception as e: st.warning(f"SSB utilgjengelig: {e}")
    if not is_demo and st.session_state.get("salmon") is not None:
        ssb,updated=st.session_state.salmon
        price=ssb["Kilopris NOK"].dropna(); quantity=ssb["Volum tonn"].dropna()
        if len(price)>=5 and len(quantity)>=5:
            a,b,c=st.columns(3); a.metric("Eksportpris kr/kg",f"{price.iloc[-1]:.2f}",pct(price.iloc[-1]/price.iloc[-5]-1)+" på 4 uker"); b.metric("Eksportvolum tonn",f"{quantity.iloc[-1]:,.0f}",pct(quantity.iloc[-1]/quantity.iloc[-5]-1)+" på 4 uker"); c.metric("Siste referanseuke",str(price.index[-1].date()))
            st.line_chart(price.rename("Kilopris NOK")); st.bar_chart(quantity.tail(26).rename("Tonn"))
        st.caption(f"Kilde: SSB tabell 03024, oppdatert {updated}. Uken er observasjonsperioden, ikke publiseringstidspunktet. SSB-data blandes derfor ikke med historiske signaler uten publiseringstidspunkt.")
    st.link_button("SSB · eksport av laks","https://www.ssb.no/en/statbank1/table/03024")
    st.subheader("Supplerende datakilder å prioritere")
    sources=[
        ("Selskapsmeldinger og innsidehandler","Resultatavvik, guiding, innsidekjøp, tilbakekjøp","Euronext / NewsWeb","https://newsweb.oslobors.no/","Oslo-aksjer"),
        ("Historiske analytikerrevisjoner","Endring i konsensus med publiseringstidspunkt","Dataleverandør / selskapsrapporter","https://live.euronext.com/en/markets/oslo","Aksjer"),
        ("Lagernivå og produksjon","Olje-, gass- og landbruksbalanse","EIA","https://www.eia.gov/petroleum/supply/weekly/","Energi"),
        ("Avlingsestimater","Produksjons- og lagerrevisjoner","USDA WASDE","https://www.usda.gov/oce/commodity-markets/wasde","Landbruk"),
        ("Terminstruktur og posisjonering","Futureskurve, spekulativ nettoposisjon","CFTC","https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm","Råvarer"),
        ("Renter og valuta","Styringsrente, norsk rente og valutakurser","Norges Bank","https://www.norges-bank.no/en/topics/statistics/open-data/","Norge"),
        ("Hydrologi","Vannmagasinfylling, sesongavvik","NVE","https://api.nve.no/doc/magasinstatistikk","Kraft og kraftintensiv industri"),
        ("Akvakulturproduksjon","Biomasse, slaktevolum og biologisk risiko","Fiskeridirektoratet","https://www.fiskeridir.no/Akvakultur/Tall-og-analyse","Sjømat"),
    ]
    tabledata=pd.DataFrame(sources,columns=["Mulig signal","Hvorfor","Kilde","Lenke","Relevant for"])
    st.dataframe(tabledata,hide_index=True,use_container_width=True,column_config={"Lenke":st.column_config.LinkColumn("Kilde",display_text="Åpne")})
    st.caption("Listen over er en utviklingskø, ikke live-integrerte signaler. Kontroller datalisens og dokumenter om endringene faktisk har prediktiv verdi.")
elif tab=="Vær og lag":
    st.subheader("Vær i representative produksjonsområder")
    commodity=st.selectbox("Råvare",list(REGIONS),format_func=lambda s:ASSETS[s][0])
    loc=st.selectbox("Område",REGIONS[commodity],format_func=lambda x:x[0])
    if is_demo: st.info("Værdata er deaktivert i demomodus.")
    else:
        if st.button("Hent historisk vær og 14-dagers prognose"):
            try:
                with st.spinner("Henter værhistorikk …"):
                    h,w=weather_for(loc[1],loc[2]); st.session_state.weather_snapshot=(commodity,loc,h,w)
            except Exception as e: st.warning(f"Værdata utilgjengelig: {e}")
        loaded=st.session_state.get("weather_snapshot")
        if loaded and loaded[:2]==(commodity,loc):
            h,w=loaded[2:]
            cc=st.columns(3)
            cc[0].metric("Nedbør neste 14 dager",f"{w.precipitation_sum.sum(min_count=1):.1f} mm")
            cc[1].metric("Laveste prognosetemp.",f"{w.temperature_2m_min.min():.1f} °C")
            cc[2].metric("Høyeste prognosetemp.",f"{w.temperature_2m_max.max():.1f} °C")
            # compare forecast date window with past matching month-days
            years=sorted(h.index.year.unique())[-5:]
            sums=[]; temps=[]
            for year in years:
                ids=[]
                for d in w.index:
                    try: ids.append(d.replace(year=year))
                    except ValueError: continue
                z=h.reindex(ids)
                if len(z)>=12 and z.precipitation_sum.notna().sum()==len(z):
                    sums.append(z.precipitation_sum.sum()); temps.append(z.temperature_2m_max.mean())
            if len(sums)>=3: st.write(f"Nedbørsavvik fra {len(sums)} tidligere sammenlignbare perioder: {w.precipitation_sum.sum()-np.mean(sums):+.1f} mm. Temperaturavvik: {w.temperature_2m_max.mean()-np.mean(temps):+.1f} °C.")
            st.line_chart(w[["temperature_2m_max","temperature_2m_min"]]); st.bar_chart(w.precipitation_sum)
            st.subheader("Utforsk tidsforsinkelser")
            field=st.selectbox("Værvariabel",["precipitation_sum","temperature_2m_max","temperature_2m_min"])
            if commodity in p:
                lag=lag_study(h,p[commodity],field)
                if len(lag): table(lag.round(3))
                else: st.info("For lite overlapp. Velg 5–10 års kurshistorikk.")
                st.caption("Korrelasjon mellom 14-dagers væravvik og senere 5-handelsdagers prisendring. Historisk faktisk vær med 7-dagers tilgjengelighetsbuffer, ikke historiske værprognoser. Første 70 % vs siste 30 %; overlappende utfall og flere lag kan gi tilfeldige funn. Ikke kausalitet eller signalvalidering.")
            else: st.info("Råvaren er ikke med i gjeldende markedsdata.")
    st.write("Mulig indirekte selskapseksponering (manuelt kartlagt, ikke kvantifisert): "+", ".join(RELATED.get(commodity,[])))
    st.subheader("Råvare → aksjekurs")
    related=[s for s in RELATED.get(commodity,[]) if s in p and p[s].notna().sum()>200]
    if commodity in p and related:
        eq=st.selectbox("Relatert selskap",related,format_func=lambda x:f"{x} · {ASSETS.get(x,(x,))[0]}")
        linked=commodity_equity_lag(p[commodity],p[eq])
        if len(linked): table(linked.round(3))
        else: st.info("For lite overlappende data.")
        st.caption("5-dagers råvareavkastning mot påfølgende 5-dagers aksjeavkastning ved ulike forsinkelser. Ikke justert for markedsbeta, valuta, sikring eller andre årsaker. Se om korrelasjonen holder i senere del av perioden.")
    else: st.info("Hent råvaren og relevante aksjer for å undersøke prisforsinkelser.")
    st.caption("Én valgt geografisk proxy er ikke produksjonsvektet og dekker ikke avlingsfaser eller sikringsavtaler. Værmodulen påvirker derfor ikke kjøp/salg før historiske prognoser og produksjonsdata er validert.")
elif tab=="Portefølje":
    st.subheader("Historisk papirsimulering i NOK")
    st.caption("Månedsvis rebalansering, beslutning ved sluttkurs og simulert utførelse ved neste felles sluttkurs. Ingen giring eller short. Futures utelatt. Brøkdeler av aksjer antas mulig.")
    pool=rank[~rank.Marked.isin(["Råvarer","Egendefinert"])].Ticker.tolist()
    opts=[s for s in ASSETS if s in pool and ASSETS[s][1] in ["Oslo Børs","USA","Europa","Asia","ETF"]]
    defaults=[s for s in ["DNB.OL","EQNR.OL","MOWI.OL","KOG.OL","AAPL","VT","GLD"] if s in opts]
    chosen=st.multiselect("Instrumenter å teste (maks 15)",opts,default=defaults if len(defaults)>=2 else opts[:6],max_selections=15)
    capital=st.number_input("Startkapital (NOK)",min_value=1000,max_value=10000000,value=10000,step=1000)
    a,b,c=st.columns(3)
    k=a.slider("Maks antall posisjoner",1,6,3)
    fee=b.number_input("Kurtasje per instrument (kr)",min_value=0.,value=29.,step=5.)
    bps=c.number_input("Spread/valutakostnad (bps)",min_value=0.,value=15.,step=5.)
    if st.button("Kjør simulering",type="primary"):
        try:
            nok,missing=to_nok(p,chosen)
            if missing: st.warning(f"Utelatt: {missing}")
            curve,trades,s1,s2=portfolio(nok,capital,k,fee,bps)
            a,b,c=st.columns(3); a.metric("Sluttverdi",f"{curve.iloc[-1,0]:,.0f} kr"); b.metric("Avkastning",fmt(s1["Totalavkastning"])); c.metric("Handelskostnad",f"{trades['Kostnad NOK'].sum() if len(trades) else 0:,.0f} kr")
            st.line_chart(curve); stat_table(s1,s2)
            if len(trades):
                with st.expander("Rebalanseringer"): table(trades)
            st.download_button("Eksporter historisk portefølje",curve.to_csv().encode("utf-8-sig"),"portfolio.csv","text/csv")
            st.caption("Referansen er likt vektet kjøp-og-hold fra samme startdato, før kostnader. Dagens valgte univers skaper overlevelses-/seleksjonsbias; skatt, full spread, instrumenttilgjengelighet og praktisk minimumsstørrelse er ikke modellert.")
        except Exception as e: st.error(f"Simulering ikke tilgjengelig: {e}")
elif tab=="Modellkontroll":
    st.subheader("Walk-forward: sannsynlighet for prisoppgang")
    symbol=st.selectbox("Velg instrument",rank.Ticker.tolist(),key="ml_symbol")
    horizon=st.selectbox("Tidshorisont i handelsdager",[5,21,63],index=1)
    if st.button("Tren og evaluer modellen",type="primary"):
        try:
            with st.spinner("Trener logistisk regresjon på utvidende historiske vinduer …"): result=probability(p[symbol],horizon)
            if result["better"]:
                st.metric(f"Modellestimert P(oppgang, {horizon} dager)",fmt(result["prob"]))
                st.info("Lavere historisk Brier-feil enn basisraten. Dette er foreløpig modellestimat, ikke dokumentert prognosekvalitet eller kjøpssignal.")
            else:
                st.warning("Modellen slo ikke en enkel historisk basisrate. Siste sannsynlighetsestimat skjules derfor som beslutningsstøtte.")
            a,b,c=st.columns(3); a.metric("Brier modell",f"{result['brier']:.4f}"); b.metric("Brier basisrate",f"{result['baseline']:.4f}"); c.metric("Testobservasjoner",result["n"])
            cal=result["calibration"].copy(); cal["Estimert"]=cal.Estimert.map(fmt); cal["Observert"]=cal.Observert.map(fmt); table(cal)
            st.caption("Logistisk regresjon med standardisering på treningsdata; utvidende vinduer, 63 observasjoner per testblokk og horisontbuffer for overlappende treningsmål. Brier bør være lavere. Utfall overlapper; estimatene er ikke eksternt kalibrert og inkluderer ikke vær/regnskap. Ingen automatisk handel.")
        except Exception as e: st.error(f"Modell ikke tilgjengelig: {e}")
elif tab=="Papirlogg":
    st.subheader("Prospektiv signaljournal")
    st.write("Lagre dagens signaler, og importer filen senere for å se hva som faktisk skjedde. Ingen handel eller personlig porteføljeinformasjon sendes til en ekstern tjeneste.")
    if is_demo:
        st.warning("Papirlogg er deaktivert i demomodus.")
    else:
        h=st.selectbox("Oppfølging i handelsdager",[5,21,63],index=1,key="journal_horizon")
        log=rank[["Ticker","Signal","Score","Dato"]].copy()
        log["Horisont"]=h; log["Registrert UTC"]=snap["time"]
        # The outcome is measured from the next observed closing price AFTER registration.
        st.download_button("Lagre signaljournal (CSV)",log.to_csv(index=False).encode("utf-8-sig"),"signaljournal.csv","text/csv")
        uploaded=st.file_uploader("Importer tidligere signaljournal",type="csv")
        if uploaded:
            try:
                if uploaded.size>2_000_000: raise ValueError("Filen er for stor")
                old=pd.read_csv(uploaded,nrows=2000)
                required={"Ticker","Signal","Horisont","Registrert UTC"}
                if not required.issubset(old.columns): raise ValueError("Bruk CSV fra appens signaljournal.")
                outcomes=[]
                for _,r in old.iterrows():
                    s=str(r.Ticker); hh=int(r.Horisont)
                    if hh not in (5,21,63) or s not in p: continue
                    registered=pd.to_datetime(r["Registrert UTC"],utc=True).tz_convert(None).normalize()
                    series=p[s].dropna(); later=series[series.index>registered]
                    ret=float(later.iloc[hh]/later.iloc[0]-1) if len(later)>hh and later.iloc[0]>0 else None
                    outcomes.append({"Ticker":s,"Signal":str(r.Signal),"Registrert":str(registered.date()),"Horisont":hh,"Status":"Venter" if ret is None else "Fullført","Prisutfall":fmt(ret) if ret is not None else "–"})
                if outcomes: table(pd.DataFrame(outcomes))
                else: st.info("Ingen importerbare signaler for instrumentene i gjeldende kurssøk.")
            except Exception as e: st.error(f"Kunne ikke lese journal: {e}")
        st.caption("Utfallet måles fra neste tilgjengelige dagslutt etter registrering, i lokal valuta og før kostnader. Ikke porteføljeavkastning; bruk historikk og valutadata i porteføljefanen. Journalen lagres hos deg som fil, ikke i en skybasert database.")
st.divider()
st.caption("Investment Signal Tracker 3.0 · Analyse ved forespurt oppdatering, ikke bakgrunnsskanning · Ingen betalt AI-API · Kilder kan være forsinket eller utilgjengelige.")
