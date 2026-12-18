import datetime as dt
from research_ui import show_replay, show_risk, show_forward, show_study
from forward import freeze
from validation import passes
import json
import html
import altair as alt
import urllib.parse
import urllib.request
import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf
import daily_prices as daily
from oslo_list import MAIN, GROWTH, EXPAND, EXTRA, VENUE
from tracker import ASSETS,FX,FX_CROSS,RELATED,REGIONS,screen,features,fundamental,to_nok,portfolio,probability,lag_study,commodity_equity_lag

from portfolio_builder import build_proposal, evaluate_candidates, HORIZONS, HORIZON_DAYS
from portfolio_tracking import render_portfolio_page, render_proposal_save
from assessment_ui import active_news, refresh_news, describe, method, explain
from news_assessment import assess, CHANNELS
from radar_ui import render_news_page,render_weather_page
from weather_engine import exposures
from risk_engine import BENCHMARKS, BENCHMARK_NAMES, benchmark_for, enrich, risk_fundamentals, LABELS

st.set_page_config(page_title="Investment Signal Tracker",page_icon="📈",layout="wide")
st.markdown("""<style>
[data-testid="stMainBlockContainer"]{max-width:1280px;padding:3.9rem 2rem 3rem}
[data-testid="stSidebar"]{border-right:1px solid #8799ac38}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"]{gap:.52rem}
[data-testid="stSidebar"] [data-testid="stButton"] button{justify-content:flex-start;text-align:left;padding:.45rem .85rem}
[data-testid="stButton"] button,[data-testid="stDownloadButton"] button{border-radius:11px;min-height:42px;font-weight:600}
[data-testid="stButton"] button[kind="primary"]{background:#175348;color:#bff9e7;border:1px solid #287a69}
[data-testid="stButton"] button[kind="primary"]:hover{background:#055b53}
[data-testid="stMetric"]{background:var(--secondary-background-color);border:1px solid #8799ac38;border-radius:16px;padding:16px 18px;box-shadow:0 4px 14px #14345006;color:inherit}
[data-testid="stMetricValue"]{font-size:1.72rem;font-weight:700;letter-spacing:-.035em}
[data-testid="stMetricLabel"] p{color:inherit;font-weight:550}
[data-testid="stDataFrame"]{border:1px solid #8799ac38;border-radius:12px;overflow:hidden}
[data-testid="stRadio"] [role="radiogroup"]{flex-wrap:wrap;gap:6px 14px}
h1,h2,h3{letter-spacing:-.035em}
.ist-brand{display:flex;gap:11px;align-items:center;font-size:17px;font-weight:740;line-height:1.14;letter-spacing:-.5px;margin:0 0 17px}
.ist-logo{display:flex;align-items:end;justify-content:center;gap:3px;padding:9px;background:#0c3541;border-radius:11px;width:39px;height:39px}
.ist-logo i{width:4px;border-radius:2px;background:#70e7c7}
.ist-hero{position:relative;isolation:isolate;overflow:hidden;background:linear-gradient(108deg,#0c233b 10%,#0a3946 68%,#075957);border-radius:22px;padding:clamp(25px,4vw,52px);color:#fff}
.ist-hero h1{color:white;margin:15px 0 12px;padding:0;font-size:clamp(29px,3.8vw,48px);line-height:1.08;max-width:640px;letter-spacing:-.045em}
.ist-hero p{color:#d2e5eb;font-size:1rem;max-width:490px;margin:0;line-height:1.5}
.ist-hero svg{position:absolute;right:0;bottom:0;width:46%;height:100%;z-index:-1}
.ist-kicker{font-size:.72rem;font-weight:700;letter-spacing:.13em;color:#74e4c6}
.ist-risk{font-size:.79rem;padding:5px 9px;border-radius:20px;display:inline-block;font-weight:650;border:1px solid;white-space:nowrap}
.ist-signal{color:#139985;font-weight:650;font-size:.9rem}
.ist-score{font-size:1.65rem;font-weight:750;line-height:1.1}
.ist-muted{font-size:.8rem;opacity:.78}
.ist-card-name{font-size:1rem;font-weight:700}
@media(max-width:760px){[data-testid="stMainBlockContainer"]{padding:3.9rem 1rem 2rem}.ist-hero svg{opacity:.23;width:90%}.ist-hero p{font-size:.92rem}[data-testid="stMetricValue"]{font-size:1.4rem}}
</style>""",unsafe_allow_html=True)

def landing():
    st.markdown("""<div class="ist-hero"><div class="ist-kicker">INVESTMENT SIGNAL TRACKER</div><h1>Fra marked til portefølje</h1><p>Se hvilke aksjer som skiller seg ut, forstå signalene og test en portefølje med historiske kurser.</p><svg viewBox="0 0 480 260" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="istFill" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#6cf0ce" stop-opacity=".34"/><stop offset="1" stop-color="#6cf0ce" stop-opacity="0"/></linearGradient></defs><path stroke="#a1e4de" opacity=".13" fill="none" d="M90 60H480M90 120H480M90 180H480M150 0V260M230 0V260M310 0V260M390 0V260"/><path fill="url(#istFill)" d="M0 235L70 203L103 211L182 136L226 161L268 103L305 125L347 76L390 95L442 40L480 55V260H0Z"/><path fill="none" stroke="#77e6c7" stroke-width="3" stroke-linejoin="round" d="M0 235L70 203L103 211L182 136L226 161L268 103L305 125L347 76L390 95L442 40L480 55"/><circle cx="442" cy="40" r="14" fill="#74e4c6" opacity=".22"/><circle cx="442" cy="40" r="5" fill="#bcffec"/></svg></div>""",unsafe_allow_html=True)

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
def launch(page):
    st.session_state.page=page
    snap=st.session_state.get("market_snapshot")
    if snap is None or st.session_state.get("signal_refresh_failed",False):
        st.session_state.scan_requested=True

def open_page(page):
    st.session_state.page=page
def open_radar(page,symbol):
    st.session_state.page=page
    if symbol not in ASSETS: return
    market=ASSETS[symbol][1]
    if page=="Nyheter":
        st.session_state.news_market=market
        st.session_state[f"news_symbols_{market}"]=[symbol]
    if page=="Værradar" and exposures(symbol):
        st.session_state.weather_market=market
        st.session_state[f"weather_kind_{market}"]="Alle"
        st.session_state[f"weather_symbol_{market}_Alle"]=symbol
def oslo_only():
    st.session_state.market_groups=["Oslo Børs"]
    st.session_state.scan_requested=True
@st.cache_resource
def public_cache_root():
    import tempfile
    return tempfile.TemporaryDirectory(prefix="ist_public_")


@st.cache_data(ttl=3600,show_spinner=False,max_entries=3)
def prices_for(symbols,period,until):
    from portfolio_tracking import configuration
    from quote_cache import sync
    try:
        from rolling_archive import refresh as update_bars
        try:
            frames=update_bars(symbols,period,until,public_cache_root().name)
        except (OSError,ValueError,ImportError):
            frames=daily.fetch(symbols,period,until=until)
    except Exception:
        frames={}
    cfg=configuration()
    if cfg:
        try:
            return sync(cfg[0],frames,symbols,period,until)
        except Exception:
            return frames,{"error":True}
    return frames,{"error":True}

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
    idx=pd.bdate_range(end=pd.Timestamp(dt.date.today())-pd.Timedelta(days=1),periods=2520)
    rng=np.random.default_rng(923)
    # Vary simulated sector exposure and idiosyncratic volatility across assets.
    common=rng.standard_normal(len(idx))
    groups={}
    prices={}
    for i,sym in enumerate(symbols):
        sector=ASSETS.get(sym,(None,None,None,sym))[3]
        if sector not in groups:
            groups[sector]=rng.standard_normal(len(idx))
        noise=.004*common+.005*groups[sector]+(.005+.002*(i%7))*rng.standard_normal(len(idx))
        prices[sym]=100*np.exp(np.cumsum(.0003+noise))
    prices=pd.DataFrame(prices,index=idx)
    volume=pd.DataFrame({sym:rng.integers(10000,200000,len(idx)) for sym in symbols},index=idx)
    opening=prices.shift(1).fillna(prices)*rng.lognormal(0,.003,prices.shape)
    return prices,volume,prices.copy(),opening

PAGES=["Signaler","Markedsoversikt","Kjøp og salg","Oslo Børs","Porteføljebygger","Min portefølje","Nyheter","Værradar","Instrument","Risiko","Selskaper","Datadrivere","Vær og lag","Portefølje","Modellkontroll","Papirlogg"]
PAGE_NAMES={"Portefølje":"Historisk simulering","Nyheter":"Nyheter og hendelser","Vær og lag":"Historisk vær- og laganalyse"}
STANDALONE={"Min portefølje","Nyheter","Værradar"}
if st.session_state.get("page") not in PAGES: st.session_state.page="Signaler"
tab=st.session_state.page
with st.sidebar:
    st.markdown('<div class="ist-brand"><span class="ist-logo"><i style="height:38%"></i><i style="height:68%"></i><i style="height:100%"></i></span>Investment<br>Signal Tracker</div>',unsafe_allow_html=True)
    core={"Signaler":"candlestick_chart","Porteføljebygger":"tune","Min portefølje":"account_balance_wallet","Nyheter":"newspaper"}
    for page,icon in core.items():
        st.button(page,icon=f":material/{icon}:",key=f"nav_{page}",type="primary" if tab==page else "tertiary",on_click=launch if page in ("Porteføljebygger","Signaler") else open_page,args=(page,),width="stretch")
    with st.expander("Flere verktøy",expanded=tab not in core):
        for page in PAGES:
            if page not in core:
                st.button(PAGE_NAMES.get(page,page),key=f"nav_{page}",type="primary" if tab==page else "tertiary",on_click=open_page,args=(page,),width="stretch")
    st.divider()
    groups=st.multiselect("Markeder",MARKETS,default=["Oslo Børs"],key="market_groups")
    scope=st.selectbox("Oslo-utvalg",["Hurtigvalg · 48","Hele Oslo","Hovedmarkedet",EXPAND,GROWTH],disabled=MAIN not in groups,key="scope5")
    with st.expander("Skannerinnstillinger"):
        period=st.selectbox("Kurshistorikk",["2y","5y","10y","20y","30y"],index=4,help="Lengre serier brukes der kilden har dekning. Filimport bruker alle datoer i filen.")
        archive=st.file_uploader("Valgfri dagskursfil (CSV eller Parquet)",type=["csv","parquet"],help="Brukes ved neste skann i stedet for netthenting. Fjern filen for å hente kurser på nytt.")
        from oslo_history import URL
        index_upload=st.file_uploader("Suppler OSEBX GR (CSV)",type=["csv"],help="Velg dag/måned/år og opprinnelige indeksnivåer. Kun manglende kurser legges til i økten.")
        st.caption(f"[Hent OSEBX GR fra Euronext]({URL}) · Bruk dag/måned/år og minst 20 felles dager.")
        member_upload=st.file_uploader("Historiske Oslo-medlemmer (CSV)",type=["csv"],help="Kun Langsiktig. Krever dagskursfil. Ticker,From,To,Name,Sector og eventuelt ExitDate,ExitAdjClose. Datoer i ÅÅÅÅ-MM-DD. Tom To betyr fortsatt medlem.")
        custom=st.text_input("Ekstra symboler (maks 10)",placeholder="F.eks. OR.PA, MAERSK-B.CO")
    extra=list(dict.fromkeys(x.strip().upper() for x in custom.split(",") if x.strip() and len(x.strip())<=20 and all(c.isalnum() or c in ".-^=" for c in x.strip())))[:10]
    def selected(sym,a):
        if a[1] not in groups: return False
        if a[1]!=MAIN or scope=="Hele Oslo": return True
        if scope.startswith("Hurtigvalg"): return sym not in EXTRA
        return VENUE.get(sym,MAIN)==(MAIN if scope=="Hovedmarkedet" else scope)
    symbols=list(dict.fromkeys([sym for sym,a in ASSETS.items() if selected(sym,a)]+extra))
    st.caption(f"{len(symbols)} instrumenter i valgt univers")
    include_news=st.checkbox("Vekt inn nyheter",value=True,key="include_news")
    limit=st.slider("Maks nyhetspoeng",0,25,15,key="news_limit",disabled=not include_news)
    side_refresh=st.button("Oppdater kurser",type="primary",width="stretch",key="side_refresh",disabled=tab in STANDALONE)
    demo=st.button("Prøv med syntetiske testdata",width="stretch",disabled=tab in STANDALONE)
    st.divider()
    st.caption("v5.6.4  ·  Dagskurser  ·  Ingen automatisk handel")
    if tab in STANDALONE: st.caption("Markedsskanning er tilgjengelig fra Markedsoversikt.")
    
if tab=="Min portefølje":
    render_portfolio_page()
    st.stop()
if tab=="Nyheter":
    render_news_page(st.session_state.get("market_snapshot"))
    st.stop()
if tab=="Værradar":
    render_weather_page(st.session_state.get("market_snapshot"))
    st.stop()

refresh=st.session_state.pop("scan_requested",False) or side_refresh
if tab=="Signaler" and "market_snapshot" not in st.session_state:
    refresh=True
home=st.session_state.get("market_snapshot") is None and tab=="Markedsoversikt"
if home:
    landing()
    st.caption(f"{len(symbols)} instrumenter valgt  ·  {', '.join(groups) or 'Eget utvalg'}  ·  Endre marked i menyen")
elif tab in ("Markedsoversikt","Oslo Børs"):
    st.title(tab)
    if groups!=["Oslo Børs"]:
        st.button("Kun Oslo Børs",on_click=oslo_only)
elif tab!="Signaler" and st.session_state.get("market_snapshot") is None:
    st.title(PAGE_NAMES.get(tab,tab))
if tab in ("Markedsoversikt","Oslo Børs") or (tab!="Signaler" and st.session_state.get("market_snapshot") is None):
    main1,main2,main3=st.columns(3)
    refresh=main1.button("Skann valgte markeder",icon=":material/radar:",type="primary",width="stretch",key="main_refresh") or refresh
    main2.button("Se signaler",icon=":material/show_chart:",width="stretch",on_click=launch,args=("Kjøp og salg",),key="quick_signals")
    main3.button("Bygg portefølje",icon=":material/add_circle:",width="stretch",on_click=launch,args=("Porteføljebygger",))
if "market_snapshot" not in st.session_state or (st.session_state.market_snapshot is not None and not {"risk","volumes","unadjusted","opening"}.issubset(st.session_state.market_snapshot)): st.session_state.market_snapshot=None
if refresh or demo:
    st.session_state.signal_refresh_failed=True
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
                cache_info={}
                index_added=0
                members=None
                if demo:
                    p,volumes,quoted,opening=demo_prices(query)
                else:
                    if member_upload is not None:
                        if archive is None:
                            st.error("Last opp dagskurser for alle historiske medlemmer sammen med medlemsfilen.")
                            st.stop()
                        from oslo_history import membership
                        members=membership(member_upload.getvalue())
                    if archive is not None:
                        bars=daily.read_csv(archive.getvalue(),set(query)|set(members or {}))
                    else:
                        bars,cache_info=prices_for(query,period,daily.cutoff())
                    if index_upload is not None:
                        from oslo_history import reference,supplement
                        try:
                            bars,index_added=supplement(bars,reference(index_upload.getvalue(),daily.cutoff()))
                        except ValueError as issue:
                            st.error(f"Kunne ikke koble indeksfilen. {issue}")
                            st.stop()
                    p,volumes,quoted,opening=daily.matrices(bars)
                if p.empty: raise ValueError("Datakilden svarte uten kurser.")
                ranked,errors=screen(p,symbols)
                if ranked.empty: raise ValueError("Ingen instrumenter hadde nok fersk historikk.")
                ranked,risk=enrich(p,volumes,ranked,quoted)
                st.session_state.market_snapshot={"members":members,"index_added":index_added,"prices":p,"cache_info":cache_info,"opening":opening,"source":"Demo" if demo else ("Parquet" if archive.name.lower().endswith(".parquet") else "CSV") if archive is not None else "Yahoo Finance","volumes":volumes,"unadjusted":p.attrs.get("unadjusted",[]),"quotes":quoted,"ranked":ranked,"risk":risk,"errors":errors,"symbols":symbols,"demo":demo,"time":dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")}
                st.session_state.signal_refresh_failed=False
                if include_news and not demo:
                    refresh_news(symbols)
                st.session_state.fundamentals={}
                st.session_state.pop("builder_model",None)
                st.session_state.pop("replay_result",None)
                st.session_state.pop('weather_snapshot',None)
        except Exception as e:
            st.error("Oppdatering mislyktes. Kontroller dagskursfilen og markedsvalget." if archive is not None else f"Oppdatering mislyktes: {e}. Eventuell tidligere analyse er beholdt.")
snap=st.session_state.market_snapshot
if snap is None:
    if home:
        st.subheader("Utforsk markedet")
        for col,(title,desc,page,icon) in zip(st.columns(3),[
            ("Oslo Børs","Se norske aksjer, sektorene og hovedindeksen.","Oslo Børs","account_balance"),
            ("Min portefølje","Følg beholdninger og test handler på papir.","Min portefølje","wallet"),
            ("Nyheter og hendelser","Finn nyheter om selskaper du følger.","Nyheter","newspaper")]):
            with col.container(border=True):
                st.markdown(f"#### :material/{icon}:  {title}")
                st.write(desc)
                if page=="Oslo Børs":
                    st.button("Kun Oslo Børs",key="home_oslo",on_click=oslo_only,width="stretch")
                else:
                    st.button("Åpne "+title.lower(),key="home_"+page,on_click=open_page,args=(page,),width="stretch")
        st.caption("Rangeringen kan inkludere ferske nyheter. Ingen ordre sendes.")
    else:
        st.info("Skann markedet for å åpne analysen. Du kan også prøve med testdata i menyen.")
    st.stop()
p=snap["prices"]; rank=snap["ranked"]; risk=snap["risk"]; is_demo=snap["demo"]
feeds=active_news() if include_news and not is_demo else {}
feeds={s:feeds[s] for s in snap["symbols"] if s in feeds}
rank,news_details=assess(rank,feeds,limit)
if tab in ("Markedsoversikt","Oslo Børs","Kjøp og salg","Instrument") and not is_demo:
    if include_news:
        if len(feeds)<sum(s in ASSETS for s in snap["symbols"]):
            st.caption("Nyhetsskanningen dekker bare deler av utvalget eller er utløpt. Oppdater for full skanning.")
        if st.button("Oppdater nyhetsvurdering",disabled=symbols!=snap["symbols"]):
            refresh_news(snap["symbols"])
            st.rerun()
        describe(feeds)
        if feeds:
            st.caption(f"{int(rank.Nyhetspoeng.ne(0).sum())} av {len(rank)} analyserte instrumenter får nyhetspoeng. Utsikt gjelder fem handelsdager og er uprøvd.")
    else:
        st.caption("Nyhetsvekting er slått av.")
    method()
if snap.get("index_added"):
    st.caption(f"Supplert med {snap['index_added']} OSEBX-kurser fra indeksfilen i denne økten.")
if is_demo: st.error("DEMO: Alle priser, volum og resultater er syntetiske.")
if tab not in ("Signaler","Porteføljebygger"): st.caption(f"Skannet {snap['time'][:16].replace('T',' ')} UTC · {len(rank)}/{len(snap['symbols'])} analysert")
dates=pd.to_datetime(rank.Dato)
expected=daily.cutoff()-pd.offsets.BDay(1)
if not is_demo and (dates<expected).any():
    st.warning(f"{int((dates<expected).sum())} av {len(rank)} analyserte instrumenter mangler kurs fra siste ukedag ({expected.date()}). "
               "Det kan skyldes børsfri eller forsinkede data. Kontroller kursdatoene før du bruker forslaget.")
if len(rank)<len(snap["symbols"])*.85:
    st.warning(f"Ufullstendig datadekning ({len(rank)}/{len(snap['symbols'])}). Yahoo kan begrense antall forespørsler. Ikke tolk listen som full markedsskanning; prøv senere eller velg ett mindre utvalg.")
if symbols!=snap["symbols"]: st.info("Markedsvalget er endret; skann igjen for å bruke det nye utvalget.")
cache_info=snap.get("cache_info",{})
if cache_info.get("restored"):
    st.warning("Lagrede dagskurser brukes for " + ", ".join(cache_info["restored"]) + ". Kontroller datoene. Arkivet inneholder inntil 1 300 handelsdager.")
if tab in ("Markedsoversikt","Oslo Børs","Instrument"):
    with st.expander(f"Dagskurser · åpning og slutt · {snap['source']}"):
        if cache_info.get("error"):
            st.caption("Kursarkivet er utilgjengelig. Bruker bare nettkilden.")
        elif cache_info:
            st.caption(f"Kursarkiv · {cache_info.get('size',0)/1048576:.2f} MiB · {cache_info['saved']} serier oppdatert ved siste henting. Maks 1 300 dager per serie.")
            if cache_info["paused"]:
                st.info("Lagring midlertidig stanset på grunn av kapasitet eller samtidig skanning.")
        close=snap["quotes"]
        opening=snap["opening"]
        latest=[]
        for s in snap["symbols"]:
            day=close[s].last_valid_index() if s in close else None
            o=opening.at[day,s] if day is not None else None
            c=close.at[day,s] if day is not None else None
            latest.append({"Ticker":s,"Dato":day.date() if day is not None else None,
                           "Åpning":o,"Slutt":c,"Endring":c/o-1 if pd.notna(o) and o>0 else None,
                           "Status":snap["errors"].get(s,"Ujustert" if s in snap["unadjusted"] else "Mangler åpning" if pd.isna(o) else "OK")})
        pairs=sum(pd.notna(r["Åpning"]) and pd.notna(r["Slutt"]) for r in latest)
        st.caption(f"{pairs}/{len(latest)} med åpnings- og sluttkurs på siste tilgjengelige kursdag. Lokal noteringsenhet. Dagens kurs utelates.")
        st.dataframe(pd.DataFrame(latest).round({"Åpning":4,"Slutt":4}),hide_index=True,column_config={"Endring":st.column_config.NumberColumn(format="percent")})
        if not is_demo:
            export={s:pd.DataFrame({"Open":opening[s],"Close":close[s],
                       "Adj Close":p[s] if s not in snap["unadjusted"] else np.nan,
                       "Volume":snap["volumes"][s]}).dropna(subset=["Close","Adj Close"],how="all") for s in close}
            from price_archive import parquet
            if st.button("Klargjør komprimert historikk"):
                st.download_button("Last ned Parquet",parquet(export),"daily_prices.parquet","application/octet-stream")
            if sum(map(len,export.values()))<300000 or st.button("Klargjør stor CSV"):
                st.download_button("Last ned dagskurser (CSV)",daily.to_csv(export),"daily_prices.csv","text/csv")
            st.caption("Filen kan åpnes under Skannerinnstillinger. Ved import brukes kun filens historikk. Nyheter hentes separat.")
if tab=="Signaler":
    if st.session_state.get("signal_refresh_failed") or snap["symbols"]!=symbols:
        st.button("Oppdater signaler",on_click=lambda:st.session_state.update(scan_requested=True),type="primary")
    else:
        from signal_desk import render
        render(snap,rank,news_details,choose_instrument,launch)
        if "Oslo Børs" in groups:
            from predictive_ui import panel
            panel(snap)
        if not is_demo and include_news:
            with st.expander("Nyhetsdekning og kilder"):
                describe(feeds)
                if st.button("Oppdater nyheter"):
                    refresh_news(snap["symbols"])
                    st.rerun()
                method()
    st.stop()
if tab=="Kjøp og salg":
    from signal_ui import show_signals
    if st.session_state.get("signal_refresh_failed",False):
        st.warning("Forrige skanning mislyktes. Oppdater kursene før du bruker signalene.")
    elif symbols==snap["symbols"]:
        from decisions import show_decisions
        rule=st.radio("Signalmetode",["Samlet vurdering","Trend · RS63"],horizontal=True)
        if rule=="Samlet vurdering":
            level=st.selectbox("Høyeste historiske risiko ved kjøp",list(range(4)),index=2,format_func=lambda v:LABELS[v])
            show_decisions(snap,rank,groups,level,details=news_details)
        else:
            show_signals(snap,rank,news_details)
    st.stop()
if tab in ("Markedsoversikt","Oslo Børs") and (not home):
    st.caption("Teknisk markedsoversikt · Se Kjøp og salg for signaler basert på beholdning.")
def table(df):
    st.dataframe(df,hide_index=True,width="stretch")
def fmt(x): return f"{x:.1%}" if pd.notna(x) else "–"
def candidate_cards(frame):
    candidates=frame[frame.Signal.eq("Kjøpskandidat")].sort_values("Samlet",ascending=False).head(3)
    if candidates.empty:
        st.info("Ingen positive tekniske kandidater i dette utvalget.")
        return
    st.subheader("Tekniske kjøpskandidater etter samlet vurdering")
    cols=st.columns(len(candidates))
    for col,(_,r) in zip(cols,candidates.iterrows()):
        with col:
            with st.container(border=True):
                st.markdown(f'<div class="ist-card-name">{html.escape(r.Navn)}</div><div class="ist-muted">{html.escape(r.Ticker)} · {html.escape(r.Marked)}</div>',unsafe_allow_html=True)
                risk_badge(r.Risikograd,r.Risiko)
                st.markdown(f'<div class="ist-score">{r.Samlet:.1f}</div><div class="ist-muted">Samlet · {r.Utsikt} · nyheter {r.Nyhetspoeng:+.1f}</div>',unsafe_allow_html=True)
                st.write(f"**{pct(r.Momentum63)}** siste 63 handelsdager")
                st.caption(f"Nedsidescenario 21d: {pct(r.Stress21)} · {r.RisikoValuta}")
                st.button("Åpne analyse",key="card_"+r.Ticker+"_"+tab,on_click=choose_instrument,args=(r.Ticker,),width="stretch")
def styled_rank(view):
    display=view[["Ticker","Navn","Utsikt","Samlet","Nyhetspoeng","Nyhetsbilde","Teknisk","Signal","Risiko","RisikoValuta","Score","Momentum63","RelStyrke","Risikovol","Stress21","RSI","VolumRatio","Bekreftelser","Dato"]].copy()
    display=display.rename(columns={"RisikoValuta":"Risikovaluta","Momentum63":"63d avk.","RelStyrke":"Mot indeks 63d","Risikovol":"Årlig vol.","Stress21":"21d 10%-persentil","VolumRatio":"Volum x"})
    for col in ["63d avk.","Mot indeks 63d","Årlig vol.","21d 10%-persentil"]: display[col]=display[col].map(fmt)
    display=display.round({"Samlet":2,"Nyhetspoeng":2,"Teknisk":2})
    display.Score=display.Score.round(2); display.RSI=display.RSI.round(0); display["Volum x"]=display["Volum x"].round(2)
    def color_risk(v):
        i=LABELS.index(v); bg,fg=RISK_COLORS[i]; return f"background-color: {bg}; color: {fg}; font-weight: bold"
    def color_signal(v): return "color:#087867;font-weight:bold" if v=="Kjøpskandidat" else "color:#ac3047" if "Salg" in v else "color:#85600f"
    st.dataframe(display.style.map(color_risk,subset=["Risiko"]).map(color_signal,subset=["Signal"]),hide_index=True,width="stretch",column_config={"Score":st.column_config.NumberColumn("Score",format="%.2f"),"RSI":st.column_config.NumberColumn("RSI",format="%.0f")})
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
        st.info("Ingen Oslo-kurser i siste skann. Velg Oslo Børs i menyen og oppdater kursene.")
    else:
        c1,c2,c3,c4=st.columns(4)
        c1.metric("Analysert",len(universe))
        c2.metric("Kjøpskandidater",int(universe.Signal.eq("Kjøpskandidat").sum()))
        c3.metric("Avvent",int(universe.Signal.eq("Avvent").sum()))
        c4.metric("Salg / unngå",int(universe.Signal.eq("Salgskandidat / unngå").sum()))
        st.caption("Antall gjelder tekniske signaler. Samlet rangering inkluderer aktive nyhetspoeng.")
        if tab=="Oslo Børs":
            if "OSEBX.OL" in p and p["OSEBX.OL"].notna().sum()>64:
                index=p["OSEBX.OL"].dropna(); m=(index.iloc[-1]/index.iloc[-64]-1)
                a,b,c=st.columns(3); a.metric("OSEBX, siste",f"{index.iloc[-1]:,.1f}"); b.metric("OSEBX, 63 handelsdager",pct(m)); c.metric("Oslo-aksjer analysert",len(universe))
                st.line_chart(index.tail(126).rename("OSEBX"))
            else: st.warning("OSEBX-kurs ikke tilgjengelig. Indeksrelativ styrke skjules.")
        candidate_cards(universe)
        if not is_demo and universe.Marked.eq("Oslo Børs").any():
            from news_check import panel
            panel(universe,snap,limit,include_news and limit>0 and any(s.endswith(".OL") for s in feeds))
        with st.expander("Se bidrag fra nyheter per instrument"):
            focus=st.selectbox("Velg ticker",universe.sort_values("Nyhetspoeng",key=abs,ascending=False).Ticker.tolist(),key="focus_"+tab)
            explain(news_details[focus])
        st.subheader("Kandidatlisten")
        a,b,c,d=st.columns(4)
        market=a.selectbox("Marked",["Alle"]+list(universe.Marked.unique()),key="filter_market_"+tab)
        signal=b.selectbox("Signal",["Alle","Kjøpskandidat","Avvent","Salgskandidat / unngå"],key="filter_signal_"+tab)
        risk_filter=c.multiselect("Historisk risiko",LABELS,default=LABELS,key="filter_risk_"+tab)
        sortkey=d.selectbox("Sorter",["Samlet vurdering","Teknisk score","Lavest risiko","Relativ styrke","Signalbekreftelser"],key="filter_sort_"+tab)
        v=universe[universe.Risiko.isin(risk_filter)]
        if market!="Alle": v=v[v.Marked==market]
        if signal!="Alle": v=v[v.Signal==signal]
        if sortkey=="Lavest risiko": v=v.sort_values(["Risikograd","Score"],ascending=[True,False])
        elif sortkey=="Relativ styrke": v=v.sort_values("RelStyrke",ascending=False,na_position="last")
        elif sortkey=="Signalbekreftelser": v=v.sort_values(["Bekreftelser","Score"],ascending=False)
        else: v=v.sort_values("Samlet" if sortkey=="Samlet vurdering" else "Score",ascending=signal=="Salgskandidat / unngå")
        styled_rank(v)
        st.download_button("Eksporter signaler og risiko (CSV)",v.to_csv(index=False).encode("utf-8-sig"),"signals_risk.csv","text/csv",key="export_"+tab)
        st.caption("Kjøpskandidat = original trend/momentum-heuristikk. Ekstra bekreftelser vises separat; de er ikke testet som del av strategien.")
        st.subheader("Kandidater fordelt på risiko")
        counts=universe.groupby(["Risiko","Signal"],observed=True).size().rename("Antall").reset_index()
        chart=alt.Chart(counts).mark_bar(cornerRadiusTopLeft=3,cornerRadiusTopRight=3).encode(x=alt.X("Risiko:N",sort=LABELS,title=None),y=alt.Y("Antall:Q",title="Instrumenter"),color=alt.Color("Signal:N",scale=alt.Scale(domain=["Kjøpskandidat","Avvent","Salgskandidat / unngå"],range=["#159b87","#d5a647","#c25770"])),tooltip=["Risiko","Signal","Antall"]).properties(height=240)
        st.altair_chart(chart,width="stretch")
    rr1,rr2=st.columns(2)
    rr1.button("Nyheter og hendelser",on_click=open_page,args=("Nyheter",),key="overview_news",width="stretch")
    rr2.button("Værradar",on_click=open_page,args=("Værradar",),key="overview_weather",width="stretch")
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
    st.button("← Til signaler",on_click=open_page,args=("Signaler",))
    st.subheader(f"{r.Navn} · {r.Ticker}")
    st.metric(f"Utsikt fem handelsdager · {r.Utsikt}",f"{r.Samlet:.1f} poeng",f"{r.Nyhetspoeng:+.2f} fra nyheter")
    explain(news_details[symbol])
    st.write(f"**{r.Signal}** · {r.Marked} / {r.Sektor} · Kurs per {r.Dato}")
    a,b,c=st.columns(3); a.metric("Teknisk score",f"{r.Score:.2f}"); b.metric("6 mnd. momentum",pct(r.Momentum126)); c.metric("RSI (14d)",num(d["rsi"],0))
    pp=p[symbol].dropna()
    chart=pd.DataFrame({"Kurs":pp,"SMA50":pp.rolling(50).mean(),"SMA200":pp.rolling(200).mean()}).tail(350).reset_index()
    chart=chart.rename(columns={chart.columns[0]:"Dato"}).melt(id_vars="Dato",var_name="Serie",value_name="Verdi").dropna()
    line=alt.Chart(chart).mark_line().encode(x="Dato:T",y=alt.Y("Verdi:Q",scale=alt.Scale(zero=False)),color=alt.Color("Serie:N",scale=alt.Scale(domain=["Kurs","SMA50","SMA200"],range=["#147d86","#e7a532","#7894ae"])),tooltip=["Dato:T","Serie:N",alt.Tooltip("Verdi:Q",format=".2f")]).properties(height=330)
    st.altair_chart(line,width="stretch")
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
    if not is_demo and symbol in ASSETS:
        st.subheader("Hendelser og eksterne drivere")
        aa,bb=st.columns(2)
        aa.button("Åpne nyhetsanalyse",on_click=open_radar,args=("Nyheter",symbol),width="stretch")
        if exposures(symbol):
            bb.button("Åpne væreksponering",on_click=open_radar,args=("Værradar",symbol),width="stretch")
            st.caption(f"Kartlagt væreksponering: {', '.join(dict.fromkeys(x.area for x in exposures(symbol)))}.")
        else: bb.caption("Ingen spesifikk væreksponering kartlagt.")
        st.caption("Markedsskanningen vekter nyheter i samlet vurdering. Porteføljereglene er uendret.")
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
            st.altair_chart(dots,width="stretch")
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
        ("Nyheter og hendelser","Ved forespørsel","GDELT/Yahoo, regelbasert tittelklassifisering og kildekontroll"),
        ("Vær og råvare-lag","Ved forespørsel","Geografiske væravvik, marine prognoser og historisk korrelasjon"),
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
        ("Offentlige shortposisjoner","Endring i publiserte posisjoner; posisjoner under 0,5 % vises ikke","Finanstilsynet","https://ssr.finanstilsynet.no/","Oslo-aksjer"),
        ("Historiske analytikerrevisjoner","Endring i konsensus med publiseringstidspunkt","Dataleverandør / selskapsrapporter","https://live.euronext.com/en/markets/oslo","Aksjer"),
        ("Lagernivå og produksjon","Olje-, gass- og landbruksbalanse","EIA","https://www.eia.gov/petroleum/supply/weekly/","Energi"),
        ("Avlingsestimater","Produksjons- og lagerrevisjoner","USDA WASDE","https://www.usda.gov/oce/commodity-markets/wasde","Landbruk"),
        ("Terminstruktur og posisjonering","Futureskurve, spekulativ nettoposisjon","CFTC","https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm","Råvarer"),
        ("Renter og valuta","Styringsrente, norsk rente og valutakurser","Norges Bank","https://www.norges-bank.no/en/topics/statistics/open-data/","Norge"),
        ("Hydrologi","Vannmagasinfylling, sesongavvik","NVE","https://api.nve.no/doc/magasinstatistikk","Kraft og kraftintensiv industri"),
        ("Akvakulturproduksjon","Biomasse, slaktevolum og biologisk risiko","Fiskeridirektoratet","https://www.fiskeridir.no/Akvakultur/Tall-og-analyse","Sjømat"),
    ]
    tabledata=pd.DataFrame(sources,columns=["Mulig signal","Hvorfor","Kilde","Lenke","Relevant for"])
    st.dataframe(tabledata,hide_index=True,width="stretch",column_config={"Lenke":st.column_config.LinkColumn("Kilde",display_text="Åpne")})
    st.markdown("**Hvordan teste nye kjøpssignaler?**")
    with st.container(border=True):
        st.write("**Resultat og guiding** – sammenlign publisert resultat med forventningene før rapporten; mål kursreaksjon og senere 5/21/63d avkastning.")
        st.write("**Innsidekjøp og shortendringer** – test nettoendring relativt til egen historikk og likviditet. Endringer alene er ikke entydige kjøps- eller salgssignaler.")
        st.write("**Sektor- og makrodata** – test avvik fra sesongmønster og forventning, f.eks. laksepris mot sjømataksjer og olje-/gassbalanser mot energiaksjer.")
        st.write("**Felles kvalitetskrav** – bruk publiseringsdato, sammenlign mot marked/teknisk basisstrategi, inkluder kostnader og test på et eget senere tidsvindu.")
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
elif tab=="Porteføljebygger":
    st.title("Porteføljebygger")
    path=st.segmented_control("Hva vil du gjøre?",["Nytt forslag","Langsiktig","Juster beholdning","Prediksjon","Avansert"],default="Nytt forslag",key="plan_path",label_visibility="collapsed")
    if path!="Avansert":
        if st.session_state.get("signal_refresh_failed",False) or snap["symbols"]!=symbols:
            st.warning("Markedsvalget er endret eller kursene kunne ikke oppdateres.")
            st.button("Oppdater og bygg på nytt",on_click=lambda:st.session_state.update(scan_requested=True))
            st.stop()
        if path=="Langsiktig":
            from index_selection_ui import render as render_index
            render_index(snap)
            st.stop()
        if path=="Prediksjon":
            from predictive_ui import panel
            panel(snap,expanded=True)
            st.stop()
        from builder_ui import render as render_plan
        render_plan(snap,rank,news_details,path=="Juster beholdning",open_page,choose_instrument)
        if not is_demo and include_news:
            with st.expander("Nyheter i rangeringen"):
                describe(feeds)
                if st.button("Oppdater nyheter i forslaget"):
                    refresh_news(snap["symbols"])
                    st.rerun()
        st.stop()
    from paper_builder import explain
    from paper_ui import show_paper
    signal_area=st.container()
    mode=st.radio("Metode",["Rangert papirforslag","Trend · papirportefølje (Oslo)","Modell med usikkerhetsfilter"],horizontal=True)
    ranked_mode=mode.startswith("Rangert")
    is_paper=ranked_mode or mode.startswith("Trend")
    if ranked_mode:
        st.caption("Forslaget beregnes automatisk. Juster beløp eller grenser for å se nye antall. Nyheter inngår når de er aktive.")
        if not is_demo:
            describe(feeds)
            if include_news:
                exposed=set().union(*(set(mapping) for _,mapping in CHANNELS.values())) & set(snap["symbols"])
                st.caption(f"{len(exposed)} instrumenter har en definert indirekte kobling i {len(CHANNELS)} temaer totalt. Direkte nyhetssøk dekker hele det kjente utvalget. {int(rank.Nyhetspoeng.ne(0).sum())} får nyhetspoeng nå.")
            if include_news and st.button("Oppdater nyheter i forslaget"):
                refresh_news(snap["symbols"])
                st.rerun()
    elif not is_paper:
        st.caption("Denne modellen tester positiv NOK-avkastning, ikke om aksjen slår indeksen. Null godkjente modeller er mulig. Se signalene øverst eller velg Rangert papirforslag.")
    if st.session_state.get("signal_refresh_failed",False) or snap["symbols"]!=symbols:
        st.warning("Markedsvalget har endret seg eller siste oppdatering feilet.")
        st.button("Hent kursene og bygg på nytt",on_click=lambda:st.session_state.update(scan_requested=True),type="primary")
        st.stop()
    def reset_builder():
        for key in list(st.session_state):
            if key.startswith("builder_") and key!="builder_model" or key=="limit_correlation":
                st.session_state.pop(key,None)
    st.button("Nullstill rammer og filtre",on_click=reset_builder,help="Gjenoppretter standard beløp og risikogrenser. Lagrede porteføljer berøres ikke.")
    if not is_paper: st.caption("Kombinerer tekniske kjøpskandidater med eksperimentelle modellestimater for positiv NOK-avkastning og historisk risiko. Ingen ordre sendes.")
    if "quotes" not in snap:
        st.warning("Oppdater skannen for å hente ujusterte sluttkurser til porteføljebyggeren.")
    else:
        with st.expander("Investeringsramme og kostnader",expanded=not ranked_mode):
            a,b,c=st.columns([1.45,1,1])
            capital=a.number_input("Investeringsbeløp (NOK)",min_value=100,max_value=10000000,value=25000,step=1000,key="builder_capital",help="Inkluderer estimert kurtasje og eventuell kontantreserve.")
            max_positions=b.slider("Maks antall kjøp",1,15,5,key="builder_k")
            reserve=c.slider("Kontantreserve (%)",0,100,10,key="builder_reserve")
            a,b,c=st.columns([1.15,1.15,1])
            eligible_markets=[m for m in MARKETS if m!="Råvarer" and m in rank.Marked.unique()]
            chosen_markets=a.multiselect("Markeder",eligible_markets,default=eligible_markets,key="builder_markets")
            max_risk=b.selectbox("Høyeste historiske risiko",list(range(4)),index=2,format_func=lambda v:LABELS[v],key="builder_risk")
            sector_cap=c.slider("Maks kjøp per sektor",1,15,2,key="builder_sector")
            if is_paper:
                horizons,risk_weight,min_prob,weight_exponent=[],0,50,0
                st.caption("Lik budsjettramme per plass. Ingen automatisk handel." if ranked_mode else "Kun Oslo Børs. Lik vekting og oppfølging til salgssignal.")
                a,b=st.columns(2)
            else:
                horizons=st.multiselect("Ønskede tidshorisonter",HORIZONS,default=HORIZONS,key="builder_horizons")
                a,b=st.columns(2)
                risk_weight=a.slider("Risikofradrag i rangering (maks pp)",0,50,20,key="builder_penalty",help="Høyere verdi prioriterer lavere historisk risiko. Endrer ikke estimert sannsynlighet.")
                min_prob=b.slider("Min. modellestimert P(positiv avkastning) (%)",50,90,50,key="builder_minprob")
                st.markdown("**Posisjonsvekting**")
                a,b=st.columns([1,1])
                weight_exponent=a.selectbox("Vektingsmetode",[0,1,2,3],index=2,format_func=lambda x:{
                    0:"Lik vekting",1:"Risikokorrigert · proporsjonal",2:"Risikokorrigert · moderat forskjell",3:"Risikokorrigert · større forskjell"
                }[x],key="builder_weight_exponent",help="Høyere styrke gir de best rangerte posisjonene større målvekter. Lik vekting gir samme budsjett per posisjon.")
            max_position_pct=b.slider("Maks vekt per posisjon (%)",5,100,30,key="builder_position_cap",help="Maksimalt kjøpsbudsjett per posisjon som andel av total kapital, inklusive estimerte kostnader.")
            with st.expander("Handelskostnader"):
                a,b=st.columns(2)
                fee=a.number_input("Minstekurtasje per kjøp (NOK)",min_value=0.,max_value=10000.,value=29.,step=5.,key="builder_fee")
                bps=b.number_input("Spread og valutakostnad (bps)",min_value=0.,max_value=1000.,value=15.,step=5.,key="builder_bps")
                commission_bps=st.number_input("Prosentkurtasje (bps)",0.,1000.,0.,key="builder_commission_bps")
                st.caption("Høyeste av minimum og prosentkurtasje brukes. Juster etter meglerens priser. 100 bps = 1 %. Skatt og eventuelle andre avgifter er ikke inkludert.")
        settings=dict(max_positions=max_positions,cash_pct=reserve,max_risk=max_risk,
            commission=fee,commission_bps=commission_bps,spread_bps=bps,sectors_limit=sector_cap,
            horizons=horizons,risk_weight=risk_weight/100,min_probability=min_prob/100,
            max_position_pct=max_position_pct,weight_exponent=weight_exponent)
        if not ranked_mode:
            with signal_area:
                from decisions import show_decisions
                st.caption("Uavhengig signaloversikt · Metoden under styrer hvilke posisjoner som får plass.")
                show_decisions(snap,rank,chosen_markets,max_risk,details=news_details)
        if is_paper:
            if ranked_mode:
                if st.checkbox("Begrens samvariasjon mellom aksjer",key="limit_correlation",help="Bruker NOK-avkastning fra de siste 126 dagsintervallene. Krever minst 100 felles avkastninger per par."):
                    settings["correlation_limit"]=st.slider("Maks positiv korrelasjon",0.30,0.95,0.80,0.05)
                st.session_state.ranked_settings=settings
                st.session_state.ranked_capital=capital
                if "Oslo Børs" in chosen_markets:
                    st.button("Test rangeringen mot OSEBX",on_click=open_page,args=("Portefølje",))
            if ranked_mode and chosen_markets==["Oslo Børs"] and st.checkbox("Juster en eksisterende papirportefølje"):
                from paper_builder import show_rebalance
                show_rebalance(snap,rank,capital,settings)
            else:
                show_paper(snap,capital,chosen_markets,settings,rank if ranked_mode else None,signal_area,news_details)
            st.stop()
        st.session_state.research_settings=settings
        st.session_state.research_capital=capital
        if snap.get("unadjusted"):
            st.warning("Ujusterte serier utelates fra modellutvalget. Kontroller datadekningen.")
        eligible_rank=rank[~rank.Ticker.isin(snap.get("unadjusted",[]))]
        if st.button("Beregn oppside og bygg portefølje",type="primary",width="stretch"):
            progress=st.progress(0,text="Trener og validerer modellene på historiske NOK-kurser …")
            with st.spinner("Tester 5, 21 og 63 handelsdager for kjøpskandidatene …"):
                try:
                    st.session_state.pop("builder_model",None)
                    audit=[]
                    st.session_state.builder_model=evaluate_candidates(eligible_rank,risk,p,progress.progress,audit)
                    st.session_state.model_audit=audit
                    st.session_state.forecast_created=dt.datetime.now(dt.timezone.utc).isoformat()
                except Exception as e:
                    st.error(f"Modellberegning mislyktes: {e}")
            progress.empty()
        if "builder_model" not in st.session_state:
            st.info("Beregn modellene én gang etter hver skann. Velg helst 5–10 års kurshistorikk. Endre deretter kapital og filtre uten å trene modellene på nytt.")
            st.stop()
        estimates,model_errors=st.session_state.builder_model
        st.caption(f"Bestod usikkerhetsfilteret: {sum(len(v) for v in estimates.values())} av {len(estimates)*3} kandidathorisonter. Tomt utvalg er mulig.")
        with st.expander("Modellforsøk og usikkerhet"):
            st.write("Krever positiv Brier-gevinst i begge halvperioder og i et utvalg uten overlapp, minst 12 tidsblokker, positiv nedre intervallgrense og en ensidig tilnærmet test med Bonferroni-korreksjon for skannen.")
            st.dataframe(pd.DataFrame(st.session_state.get("model_audit",[])).drop(columns=["Forecast","BaseRate"],errors="ignore"))
        with st.expander("Observasjonsliste · ikke godkjente kjøpssignaler",expanded=not any(estimates.values())):
            audit_frame=pd.DataFrame(st.session_state.get("model_audit",[]))
            required={"Ticker","Dager","Forecast","BaseRate","BSS","Godkjent","Årsak"}
            if required.issubset(audit_frame.columns):
                market_tickers=eligible_rank.loc[eligible_rank.Marked.isin(chosen_markets),"Ticker"]
                watch=audit_frame.loc[audit_frame.Ticker.isin(market_tickers) & audit_frame.Dager.isin([HORIZON_DAYS[h] for h in horizons]) & audit_frame.Godkjent.eq(False)].copy()
                watch=watch.loc[(watch.BSS>0)&(watch.Forecast>watch.BaseRate)&(watch.Forecast>=min_prob/100)]
                watch=watch.sort_values(["BSS","Forecast"],ascending=False)
                st.caption("Positiv historisk Brier-gevinst og estimat over basisrate, men ikke bestått full validering. Ikke rangert etter forventet avkastning; ingen kapital tildeles.")
                if watch.empty:
                    st.info("Ingen observasjoner oppfyller disse minimumskravene.")
                else:
                    st.dataframe(watch[["Ticker","Dager","Forecast","BaseRate","BSS","Årsak"]],hide_index=True,column_config={c:st.column_config.NumberColumn(c,format="percent") for c in ["Forecast","BaseRate","BSS"]})
            else:
                st.info("Ingen fullstendige modellforsøk tilgjengelig.")
        proposal=build_proposal(eligible_rank,risk,p,snap["quotes"],capital=capital,markets=chosen_markets,estimates=estimates,model_errors=model_errors,**st.session_state.research_settings)
        trades=proposal["trades"]
        if not is_demo and "forecast_created" in st.session_state:
            archive=freeze(snap,st.session_state.model_audit,trades,
                           dict(**st.session_state.research_settings,capital=capital,markets=chosen_markets),
                           st.session_state.forecast_created)
            if json.loads(archive)["rows"]:
                st.download_button("Lagre Oslo-prognoser for senere kontroll",archive,"prognoser_"+snap["time"][:10]+".json")
                st.caption("Arkivet inneholder også forkastede estimater til forskning. Oppbevar filen lokalt og les den inn under Papirlogg etter 5, 21 eller 63 handelsdager.")
        a,b,c,d=st.columns(4)
        a.metric("Kjøpsforslag",len(trades))
        b.metric("Investert",nok_text(proposal["invested"]))
        c.metric("Est. kjøpskostnad",nok_text(proposal["costs"]))
        d.metric("Kontanter igjen",nok_text(proposal["cash"]))
        st.progress(proposal["invested"]/proposal["capital"],text=f'{proposal["invested"]/proposal["capital"]:.1%} foreslått investert av {nok_text(capital)}')
        if trades.empty:
            n,attempts,passed,counts=explain(eligible_rank,chosen_markets,horizons,st.session_state.get("model_audit",[]))
            st.subheader("Hvorfor ble det ingen forslag?")
            if not chosen_markets or not horizons:
                st.info("Velg minst ett marked og én tidshorisont.")
            elif not n:
                st.info("Ingen tekniske kandidater med justerte kurser i valgte markeder.")
            elif not attempts:
                st.info("Ingen gjennomførte modellforsøk. Se datadekning og utelatte kandidater.")
            elif not passed:
                st.info(f"Ingen av {n} tekniske kandidater besto modellkravene for valgte horisonter. Høyere beløp eller risikogrense løser ikke dette.")
            else:
                st.info(f"{passed} av {n} kandidater besto modellkravene. Kontroller sannsynlighetsgrense, risiko og budsjett under utelatte kandidater.")
            if counts:
                st.write(f"Fordeling av {attempts} modellforsøk for valgte markeder og horisonter")
                st.dataframe(pd.DataFrame(counts.most_common(),columns=["Resultat","Antall"]),hide_index=True)
            if "Oslo Børs" in chosen_markets:
                st.caption("Vil du følge tekniske kandidater uten modellgodkjenning? Velg Trend · papirportefølje (Oslo) under Metode øverst. Det endrer ikke modellkravene.")
        else:
            st.subheader("Foreslåtte handler")
            show_risk(p,trades)
            weights_chart=trades[["Ticker","Målvekt","Vekt"]].sort_values("Vekt",ascending=False)
            order=weights_chart.Ticker.tolist()
            weights_chart=weights_chart.melt(id_vars="Ticker",var_name="Serie",value_name="Andel")
            weight_viz=alt.Chart(weights_chart).mark_bar(cornerRadiusEnd=3).encode(
                y=alt.Y("Ticker:N",sort=order,title=None),
                yOffset="Serie:N",
                x=alt.X("Andel:Q",title="Andel av total investeringskapital",axis=alt.Axis(format=".0%")),
                color=alt.Color("Serie:N",scale=alt.Scale(domain=["Målvekt","Vekt"],range=["#a9c0d3","#087f83"]),legend=alt.Legend(title=None)),
                tooltip=["Ticker","Serie",alt.Tooltip("Andel:Q",format=".1%")]
            ).properties(height=max(140,36*len(trades)))
            st.altair_chart(weight_viz,width="stretch")
            st.caption("Målvekt = foreslått budsjettandel inkl. estimerte kjøpskostnader. Vekt = estimert aksjeverdi etter avrunding til hele enheter, før faktisk utførelse. Begge måles mot total investeringskapital.")
            if len(trades)<max_positions:
                st.info("Færre kvalifiserte kjøp enn ønsket. Ubrukt kapital holdes i kontanter fremfor å øke størrelsen på gjenværende posisjoner.")
            def color_horizon(v):
                colors={HORIZONS[0]:("#e5edf9","#315d98"),HORIZONS[1]:("#e9e8f9","#5946a1"),HORIZONS[2]:("#dff4eb","#12664f")}
                bg,fg=colors[v]; return f"background-color:{bg};color:{fg};font-weight:650"
            def color_risk(v):
                bg,fg=RISK_COLORS[LABELS.index(v)]; return f"background-color:{bg};color:{fg};font-weight:650"
            display=trades[["Ticker","Navn","Tidshorisont","Oppside P","Risiko","Risikokorrigert rang","Antall","Referansekurs NOK","Beløp NOK","Kostnad NOK","Målvekt","Vekt","Stress NOK","Kursdato"]].copy()
            display["Målvekt"]=display["Målvekt"]*100
            display["Vekt"]=display["Vekt"]*100
            display["Oppside P"]=display["Oppside P"]*100
            display["Risikokorrigert rang"]=display["Risikokorrigert rang"]*100
            st.dataframe(display.style.map(color_horizon,subset=["Tidshorisont"]).map(color_risk,subset=["Risiko"]),hide_index=True,width="stretch",column_config={
                "Beløp NOK":st.column_config.NumberColumn("Kjøpsbeløp (kr)",format="%.2f"),
                "Kostnad NOK":st.column_config.NumberColumn("Est. kostnad (kr)",format="%.2f"),
                "Referansekurs NOK":st.column_config.NumberColumn("Ref. kurs (kr)",format="%.2f"),
                "Målvekt":st.column_config.NumberColumn("Målvekt (%)",format="%.1f"),
                "Vekt":st.column_config.NumberColumn("Estimert vekt (%)",format="%.1f"),
                "Stress NOK":st.column_config.NumberColumn("Historisk scenario (kr)",format="%.0f"),
                "Oppside P":st.column_config.NumberColumn("P(oppgang) (%)",format="%.1f"),
                "Risikokorrigert rang":st.column_config.NumberColumn("Rangscore",format="%.1f"),
            })
            st.caption("Helt antall enheter, beregnet fra siste ujusterte sluttkurs omregnet til NOK. Kurs, valutakurs, kurtasje og faktisk utførelse kan avvike. P(oppgang) gjelder positiv NOK-avkastning før kostnader i valgt horisont; rangscore er ikke sannsynlighet. Hver posisjons scenario er historisk 10-persentil for valgt horisont, ikke porteføljens samlede risiko eller maksimalt tap.")
            a,b=st.columns([1,1])
            with a:
                st.markdown("**Kapital etter tidshorisont**")
                distribution=trades.groupby("Tidshorisont",sort=False)["Beløp NOK"].sum().reindex(HORIZONS,fill_value=0)
                for h,amount in distribution.items():
                    st.progress(float(amount/proposal["capital"]),text=f"{h}: {nok_text(amount)}")
            with b:
                st.markdown("**Porteføljens eksponering**")
                exposure=trades.groupby("Risiko")["Beløp NOK"].sum().reindex(LABELS,fill_value=0).reset_index()
                bars=alt.Chart(exposure).mark_bar(cornerRadiusEnd=4).encode(y=alt.Y("Risiko:N",sort=LABELS,title=None),x=alt.X("Beløp NOK:Q",title="Investert (NOK)"),color=alt.Color("Risiko:N",scale=alt.Scale(domain=LABELS,range=["#159b87","#c8a13d","#e0843d","#c25770"]),legend=None),tooltip=["Risiko",alt.Tooltip("Beløp NOK:Q",format=",.0f")]).properties(height=220)
                st.altair_chart(bars,width="stretch")
            st.markdown("**Sektorer**")
            sectors=trades.groupby("Sektor")["Beløp NOK"].sum().sort_values(ascending=False)
            st.bar_chart(sectors)
            st.subheader("Begrunnelse og risikovurdering per handel")
            for _,r in trades.iterrows():
                with st.expander(f"{r.Ticker} · {r.Navn} · {r.Tidshorisont.split(' · ')[0]}"):
                    a,b,c,d=st.columns(4)
                    a.metric("Kjøpsbeløp",nok_text(r["Beløp NOK"]))
                    b.metric("Modellestimert P(oppgang)",fmt(r["Oppside P"]))
                    c.metric("Historisk horisontscenario",f'{r["Stress NOK"]:+,.0f} kr')
                    d.metric("Estimert porteføljevekt",f'{r["Vekt"]:.1%}')
                    st.caption(f'Målvekt {r["Målvekt"]:.1%} · budsjett {nok_text(r["Målbudsjett NOK"])} inkl. estimerte kostnader')
                    st.caption(f'Brier: {r["Brier"]:.4f} vs. referanse {r["Brier referanse"]:.4f} · {int(r["Testobservasjoner"])} testobservasjoner')
                    risk_badge(r.Risikograd,r.Risiko)
                    st.write("**Horisontgrunnlag:** "+r.Begrunnelse)
                    st.write("**Risikomomenter:** "+r.Risikoindikatorer)
                    risk_panel(r.Ticker,r["Beløp NOK"])
                    if not is_demo and r.Ticker in ASSETS:
                        if exposures(r.Ticker):
                            st.write("**Væreksponering:** "+exposures(r.Ticker)[0].level+" · "+", ".join(dict.fromkeys(x.area for x in exposures(r.Ticker))))
                        else: st.caption("Ingen spesifikk væreksponering kartlagt.")
                        rad=st.session_state.get("news_radar")
                        if rad and r.Ticker in rad[1]:
                            ss=rad[1][r.Ticker]["summary"]
                            if ss["score"] is not None:
                                st.caption(f"Separat nyhetsindikator {ss['score']:+.0f}/100 · {ss['classified']} klassifiserte treff · hentet {rad[2]}. Ikke brukt i vekting.")
                        nx,wx=st.columns(2)
                        nx.button("Nyhetsanalyse",key="builder_news_"+r.Ticker,on_click=open_radar,args=("Nyheter",r.Ticker),width="stretch")
                        if exposures(r.Ticker): wx.button("Værfølsomhet",key="builder_weather_"+r.Ticker,on_click=open_radar,args=("Værradar",r.Ticker),width="stretch")
                    st.button("Åpne full instrumentanalyse",key="builder_detail_"+r.Ticker,on_click=choose_instrument,args=(r.Ticker,))
            export=trades.copy()
            export["Syntetiske data"]=is_demo
            export["Skannet UTC"]=snap["time"]
            export["Kapital NOK"]=capital
            export["Maks posisjonsvekt (%)"]=max_position_pct
            export["Vektingsstyrke"]=weight_exponent
            export["Risikofradrag (pp)"]=risk_weight
            export["Kontanter igjen NOK"]=proposal["cash"]
            st.download_button("Eksporter foreslått portefølje (CSV)",export.to_csv(index=False).encode("utf-8-sig"),"foreslatt_portefolje_DEMO.csv" if is_demo else "foreslatt_portefolje.csv","text/csv")
            render_proposal_save(trades,capital,is_demo)
        if len(proposal["excluded"]):
            with st.expander(f'Utelatte kjøpskandidater ({len(proposal["excluded"])})'):
                table(proposal["excluded"])
        with st.expander("Slik velges kjøp, vekting og tidshorisont"):
            st.write("Utvalget starter med tekniske kjøpskandidater. For hver testes logistisk regresjon på historiske NOK-kurser, med separat walk-forward for 5, 21 og 63 handelsdager. Krever lavere Brier-feil og bestått usikkerhetsfilter. For 63 dager kreves mer enn fem års historikk. Kandidater rangeres etter beste tillatte horisonts risikokorrigerte rangscore, deretter teknisk score. Kun fersk kurs, NOK-risiko og kjente handelbare instrumenter inkluderes. Kjøpsbudsjett fordeles proporsjonalt etter max(0,01, rangscore) opphøyd i valgt vektingsstyrke (0 = lik vekting, 1–3 = økende forskjeller). Ingen posisjon kan bruke mer enn maksimalvekten av total kapital. En begrenset posisjon gir overskuddsbudsjett til andre opp til deres maksvekt. Dersom færre kandidater kvalifiserer, reduseres investeringsrammen proporsjonalt. Brøkdeler kjøpes ikke, og sektor-/risikogrenser, gebyrer og prisen kan etterlate mer kontantbeholdning enn valgt reserve.")
            st.write("**Kort:** 5 handelsdager. **Mellomlang:** 21 handelsdager. **Lang:** 63 handelsdager. Rangscore = P(oppgang) − valgt risikofradrag × gjennomsnittet av risikograd/3 og historisk horisonttap ved 10-persentil (tap/30 %, avgrenset til 0–1). Dette er en justerbar heuristikk, ikke forventet avkastning.")
            st.caption("Taggene angir modellens estimerings- og oppfølgingsvindu, ikke testede optimale holdetider. Modell- og horisontvalg kan gi seleksjonsbias, og overlappende testobservasjoner er ikke uavhengige. Positiv avkastningssannsynlighet sier ikke noe om forventet gevinststørrelse. De betyr ikke at instrumentet må selges ved utløp. Regnskap, likviditetsrisiko, valutarisiko og personlige forhold kan endre vurderingen. Kontroller markedsplassens lotstørrelser og meglerens produktutvalg. Ingen avkastningsgaranti.")
        st.caption("Forskningsforslag, ikke en personlig egnethetsvurdering. Jeg er ikke finansiell rådgiver.")

elif tab=="Portefølje":
    show_replay(snap,rank)
    show_study(snap,rank)
    with st.expander("Teknisk referanse fra v4.3 · separat strategi"):
        st.caption("Den gamle strategien bruker brøkdeler, positiv teknisk score og andre kjøpsregler enn byggeren.")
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
            lo,hi=result["interval"]
            st.write(f"Brier skill {result['skill']:.2%} · log loss {result['logloss']:.3f} · prognoseskjevhet {result['bias']:+.1%}")
            st.caption(f"Brier-gevinst, omtrentlig 95 % blokkintervall [{lo:.4f}, {hi:.4f}]. Blokklengde {result['block']} dager. {result['count_nonoverlap']} utfall uten overlapp. Lokal kursserie. Porteføljebyggeren bruker NOK.")
            st.download_button("Eksporter testprognoser",result["observations"].to_csv(index=False),"prognoser.csv")
            from trials import calibration_trial
            trial,outer=calibration_trial(result["observations"],horizon)
            if not trial.empty:
                with st.expander("Kalibrering på tidligere testprognoser"):
                    st.caption("Samme ytre testdager for alle fire varianter. P er originalmodellen. Halvveis er snitt av P og basis. Kalibrert er logistisk kalibrering på minst 252 tidligere prognoser med kjent utfall før hver testblokk. Nedre og øvre viser 95 % blokkintervall for Brier-gevinst mot basis. Utforskende, uten automatisk modellvalg.")
                    st.dataframe(trial)
                    st.download_button("Eksporter kalibrering",outer.to_csv(index=False),"kalibrering.csv")
            else:
                st.info("For få modne prognoser til separat kalibreringstest.")
            if passes(result,len(rank)*3):
                st.metric(f"Modellestimert P(oppgang, {horizon} dager)",fmt(result["prob"]))
                st.info("Lavere historisk Brier-feil enn basisraten. Dette er foreløpig modellestimat, ikke dokumentert prognosekvalitet eller kjøpssignal.")
            else:
                st.warning("Modellen oppfylte ikke alle krav til forbedring og statistisk usikkerhet. Siste sannsynlighetsestimat skjules derfor som beslutningsstøtte.")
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
        show_forward(snap)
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
st.caption("Investment Signal Tracker  ·  Kursene kan være forsinket.")
