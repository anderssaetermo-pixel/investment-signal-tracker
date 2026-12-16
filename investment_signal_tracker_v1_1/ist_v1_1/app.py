import datetime as dt
import json
import urllib.parse
import urllib.request
import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf
from tracker import ASSETS,FX,FX_CROSS,RELATED,REGIONS,screen,features,fundamental,to_nok,portfolio,probability,lag_study,commodity_equity_lag

st.set_page_config(page_title="Investment Signal Tracker",page_icon="📈",layout="wide")
st.markdown("""<style>
.block-container{max-width:1240px;padding-top:2rem;padding-bottom:3rem}
[data-testid="stMetric"]{border:1px solid #34405433;border-radius:12px;padding:14px}
[data-testid="stMetricValue"]{font-size:1.65rem}
h1{letter-spacing:-.045em}
</style>""",unsafe_allow_html=True)
st.title("Investment Signal Tracker")
st.caption("2.0 · Markedsanalyse og papirsimulering · Ingen ordre sendes")
st.warning("Forskningsverktøy: signalene er kandidater, ikke personlige investeringsråd. Ingen dokumentert fremtidig meravkastning. Bruk ikke reelle penger ut fra disse signalene alene.")

MACROS={"DX-Y.NYB":"USD-indeks","^VIX":"VIX","^TNX":"USA 10-årsrente (indeks)"}
MARKETS=["USA","Europa","Asia","Råvarer","ETF"]
@st.cache_data(ttl=3600,show_spinner=False,max_entries=8)
def prices_for(symbols,period):
    raw=yf.download(list(symbols),period=period,interval="1d",auto_adjust=True,group_by="ticker",threads=4,progress=False,timeout=15)
    if raw is None or raw.empty: return pd.DataFrame()
    acc={}
    if isinstance(raw.columns,pd.MultiIndex):
        for s in symbols:
            if (s,"Close") in raw.columns: acc[s]=raw[(s,"Close")]
            elif ("Close",s) in raw.columns: acc[s]=raw[("Close",s)]
    elif len(symbols)==1 and "Close" in raw: acc[symbols[0]]=raw.Close
    df=pd.DataFrame(acc)
    if len(df):
        df.index=pd.to_datetime(df.index,utc=True).tz_convert(None).normalize()
        df=df[~df.index.duplicated(keep="last")].sort_index().dropna(how="all")
        # Do not use incomplete current-day observations.
        df=df[df.index<pd.Timestamp(dt.datetime.now(dt.timezone.utc).date())]
    return df

@st.cache_data(ttl=21600,show_spinner=False,max_entries=150)
def info_for(symbol):
    return yf.Ticker(symbol).get_info() or {}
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

def demo_prices(symbols):
    idx=pd.bdate_range(end=pd.Timestamp(dt.date.today())-pd.Timedelta(days=1),periods=1500)
    rng=np.random.default_rng(923)
    return pd.DataFrame({s:100*np.exp(np.cumsum(rng.normal(.0003,.012,len(idx)))) for s in symbols},index=idx)

with st.sidebar:
    st.header("Analyseinnstillinger")
    groups=st.multiselect("Markeder",MARKETS,default=MARKETS)
    period=st.selectbox("Kurshistorikk",["2y","5y","10y"],index=1)
    custom=st.text_input("Ekstra symboler (maks 10)",placeholder="F.eks. OR.PA, MAERSK-B.CO")
    # Valid shape only, prevents requests with arbitrary paths.
    extra=list(dict.fromkeys(x.strip().upper() for x in custom.split(",") if x.strip() and len(x.strip())<=20 and all(c.isalnum() or c in ".-^=" for c in x.strip())))[:10]
    symbols=list(dict.fromkeys([s for s,a in ASSETS.items() if a[1] in groups]+extra))
    st.caption(f"{len(symbols)} instrumenter i valgt univers. Daglige sluttkurser.")
    refresh=st.button("Hent markedsdata",type="primary",use_container_width=True)
    demo=st.button("Prøv med syntetiske testdata",use_container_width=True)
    st.divider()
    st.caption("Markedsdata: Yahoo Finance via yfinance. Vær: Open-Meteo. Ingen API-nøkkel kreves. Kun personlig forskning; sjekk lisensvilkår før kommersiell bruk.")

if "market_snapshot" not in st.session_state: st.session_state.market_snapshot=None
if refresh or demo:
    if not symbols: st.error("Velg minst ett marked eller ticker.")
    else:
        currencies={ASSETS[s][2] for s in symbols if s in ASSETS}
        fx_symbols=[v for c,v in FX.items() if c in currencies]
        for c,v in FX_CROSS.items():
            if c in currencies: fx_symbols.extend([FX["USD"],v])
        query=tuple(dict.fromkeys(symbols+fx_symbols+list(MACROS)+["VT","SPY"]))
        try:
            with st.spinner("Henter kurser og beregner signaler …"):
                p=demo_prices(query) if demo else prices_for(query,period)
                if p.empty: raise ValueError("Datakilden svarte uten kurser.")
                ranked,errors=screen(p,symbols)
                if ranked.empty: raise ValueError("Ingen instrumenter hadde nok fersk historikk.")
                st.session_state.market_snapshot={"prices":p,"ranked":ranked,"errors":errors,"symbols":symbols,"demo":demo,"time":dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")}
                st.session_state.fundamentals={}
                st.session_state.pop('weather_snapshot',None)
        except Exception as e:
            st.error(f"Oppdatering mislyktes: {e}. Eventuell tidligere analyse er beholdt.")
snap=st.session_state.market_snapshot
if snap is None:
    st.subheader("Kom i gang")
    st.write("Velg marked i sidepanelet, og trykk **Hent markedsdata**. På iPhone åpner du sidepanelet med pilen øverst til venstre.")
    a,b,c=st.columns(3)
    a.metric("Instrumenter i universet",len(ASSETS)); b.metric("Analysehorisonter","5 / 21 / 63 dager"); c.metric("Standard papirkapital","10 000 kr")
    st.info("Du kan også bruke syntetiske testdata for å teste appen uten å kontakte en dataleverandør.")
    st.stop()
p=snap["prices"]; rank=snap["ranked"]; is_demo=snap["demo"]
if is_demo: st.error("DEMO: Alle priser og resultater er syntetiske. Bruk aldri dette som virkelige signaler.")
st.caption(f"Analysert {snap['time']} UTC · {len(rank)}/{len(snap['symbols'])} instrumenter · kursdatoer kan variere mellom børser")
if symbols!=snap["symbols"]: st.info("Markedsvalget er endret. Hent markedsdata på nytt for å bruke det nye utvalget.")
c1,c2,c3=st.columns(3)
c1.metric("Analysert",len(rank)); c2.metric("Kjøpskandidater",int(rank.Signal.eq("Kjøpskandidat").sum())); c3.metric("Salg / unngå",int(rank.Signal.eq("Salgskandidat / unngå").sum()))
tab=st.radio("Visning",["Markedsoversikt","Instrument","Selskaper","Vær og lag","Portefølje","Modellkontroll","Papirlogg"],horizontal=True,label_visibility="collapsed")
def table(df):
    st.dataframe(df,hide_index=True,use_container_width=True)
def fmt(x): return f"{x:.1%}" if pd.notna(x) else "–"
def stat_table(a,b):
    rows=[]
    for k,v in a.items():
        def val(x): return "–" if x is None else f"{x:.2f}" if "Sharpe" in k else fmt(x)
        rows.append({"Måltall":k,"Strategi":val(v),"Referanse":val(b.get(k))})
    table(pd.DataFrame(rows))

if tab=="Markedsoversikt":
    st.subheader("Kandidater")
    a,b=st.columns(2)
    market=a.selectbox("Filtrer marked",["Alle"]+list(rank.Marked.unique()))
    filt=b.selectbox("Filtrer signal",["Alle","Kjøpskandidat","Avvent","Salgskandidat / unngå"])
    view=rank.copy()
    if market!="Alle": view=view[view.Marked==market]
    if filt!="Alle": view=view[view.Signal==filt]
    if filt=="Salgskandidat / unngå": view=view.sort_values("Score")
    for col in ["Momentum20","Momentum63","Momentum126","Volatilitet","Drawdown"]: view[col]=view[col].map(fmt)
    view.Score=view.Score.round(3)
    table(view[["Ticker","Navn","Signal","Score","Momentum63","Momentum126","Volatilitet","Dato"]])
    st.download_button("Eksporter signaler (CSV)",rank.to_csv(index=False).encode("utf-8-sig"),"signals.csv","text/csv")
    st.caption("Score = 65 % risikojustert 126-dagers momentum + 35 % trendstemmer. Det er ikke estimert avkastning eller sannsynlighet. Råvarer er futuresprisindikatorer, ikke direkte kjøpbare aksjer.")
    st.subheader("Makrokontekst")
    macro=[]
    for s,n in MACROS.items():
        if s in p:
            v=p[s].dropna()
            if len(v)>21: macro.append({"Indikator":n,"Siste":round(v.iloc[-1],2),"Endring 20 dager":fmt(v.iloc[-1]/v.iloc[-21]-1),"Dato":str(v.index[-1].date())})
    if macro: table(pd.DataFrame(macro))
    if snap["errors"]:
        with st.expander("Datakvalitet og manglende tickere"):
            table(pd.DataFrame(list(snap["errors"].items()),columns=["Ticker","Årsak"]))
elif tab=="Instrument":
    symbol=st.selectbox("Instrument",rank.Ticker.tolist(),format_func=lambda s:f"{s} · {ASSETS.get(s,(s,))[0]}")
    r=rank[rank.Ticker==symbol].iloc[0]
    st.subheader(f"{r.Navn} · {r.Signal}")
    a,b,c=st.columns(3); a.metric("Rangscore",f"{r.Score:.2f}"); b.metric("6 mnd. momentum",fmt(r.Momentum126)); c.metric("Årlig volatilitet",fmt(r.Volatilitet))
    pp=p[symbol].dropna()
    chart=pd.DataFrame({"Kurs":pp,"SMA50":pp.rolling(50).mean(),"SMA200":pp.rolling(200).mean()}).tail(350)
    st.line_chart(chart)
    st.write(f"Trendstemmer: {r.Trend:+d}/4. Kursdata per {r.Dato}, lokal prisindikator ({r.Valuta}); enkelte britiske kurser er i pence.")
    st.caption("Positiv score er ikke et løfte om oppgang. Salgskandidat betyr vurdering av eksisterende eksponering, ikke short-anbefaling.")
    if not is_demo and st.button("Hent siste selskaps-/markedsnyheter"):
        try:
            news=news_for(symbol)
            if news.empty: st.info("Ingen nyheter tilgjengelig.")
            else: st.dataframe(news,hide_index=True,use_container_width=True,column_config={"Lenke":st.column_config.LinkColumn("Kildeartikkel")})
        except Exception as e: st.warning(f"Nyhetsdata utilgjengelig: {e}")
    st.caption("Nyheter vises som kildelenker; ingen automatisk nyhetssentiment eller uverifisert AI-anbefaling.")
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
    opts=[s for s in ASSETS if s in pool and ASSETS[s][1] in ["USA","Europa","Asia","ETF"]]
    defaults=[s for s in ["AAPL","MSFT","XOM","FCX","ADM","VT","GLD"] if s in opts]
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
st.caption("Investment Signal Tracker 2.0 · Analyse ved åpning/forespurt oppdatering, ikke bakgrunnsskanning · Ingen betalt AI-API · Kilder kan være forsinket eller utilgjengelige.")
