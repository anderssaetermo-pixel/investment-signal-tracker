"""Research-only investment screening. No orders, no live trading."""
from __future__ import annotations
import math
import numpy as np
import pandas as pd

# name, market, trading currency, sector / exposure (curated, not quantified)
ASSETS = {}
def add(market, currency, sector, entries):
    for s,n in entries.items(): ASSETS[s]=(n,market,currency,sector)
add("USA","USD","Teknologi",{"AAPL":"Apple","MSFT":"Microsoft","NVDA":"Nvidia","AVGO":"Broadcom","AMD":"AMD","GOOGL":"Alphabet","META":"Meta","AMZN":"Amazon","ORCL":"Oracle","TSLA":"Tesla"})
add("USA","USD","Finans",{"JPM":"JPMorgan","BAC":"Bank of America","V":"Visa","BRK-B":"Berkshire Hathaway"})
add("USA","USD","Energi",{"XOM":"Exxon Mobil","CVX":"Chevron","COP":"ConocoPhillips","EOG":"EOG Resources","SLB":"SLB"})
add("USA","USD","Metaller",{"FCX":"Freeport-McMoRan","NEM":"Newmont","AA":"Alcoa","NUE":"Nucor"})
add("USA","USD","Landbruk/mat",{"ADM":"Archer-Daniels-Midland","BG":"Bunge","DE":"Deere","CF":"CF Industries","MOS":"Mosaic","SBUX":"Starbucks","KO":"Coca-Cola","PEP":"PepsiCo","COST":"Costco"})
add("USA","USD","Industri/helse",{"CAT":"Caterpillar","LLY":"Eli Lilly","UNH":"UnitedHealth","JNJ":"Johnson & Johnson","WMT":"Walmart"})
add("Europa","EUR","Teknologi/industri",{"ASML.AS":"ASML","SAP.DE":"SAP","SIE.DE":"Siemens","SU.PA":"Schneider Electric","MC.PA":"LVMH","BAS.DE":"BASF","AIR.PA":"Airbus"})
add("Europa","EUR","Energi/metaller",{"TTE.PA":"TotalEnergies","ENI.MI":"Eni"})
add("Europa","EUR","Finans",{"NDA-FI.HE":"Nordea"})
add("Europa","GBP","Energi/metaller",{"SHEL.L":"Shell","BP.L":"BP","RIO.L":"Rio Tinto","GLEN.L":"Glencore","AAL.L":"Anglo American"})
add("Europa","GBP","Helse/mat",{"AZN.L":"AstraZeneca","ULVR.L":"Unilever"})
add("Europa","CHF","Mat/helse",{"NESN.SW":"Nestlé","ROG.SW":"Roche","NOVN.SW":"Novartis"})
add("Europa","DKK","Helse",{"NOVO-B.CO":"Novo Nordisk"})
add("Europa","SEK","Industri",{"VOLV-B.ST":"Volvo","ATCO-A.ST":"Atlas Copco"})
# Oslo is a separate curated universe, not full exchange membership.
add("Oslo Børs","NOK","Energi",{"EQNR.OL":"Equinor","AKRBP.OL":"Aker BP","VAR.OL":"Vår Energi","BNOR.OL":"BlueNord","DNO.OL":"DNO","AKER.OL":"Aker"})
add("Oslo Børs","NOK","Oljeservice",{"TGS.OL":"TGS","SUBC.OL":"Subsea 7","AKSO.OL":"Aker Solutions","ODL.OL":"Odfjell Drilling","DOFG.OL":"DOF Group","SOFF.OL":"Solstad Offshore"})
add("Oslo Børs","NOK","Sjømat",{"MOWI.OL":"Mowi","SALM.OL":"SalMar","LSG.OL":"Lerøy Seafood","BAKKA.OL":"Bakkafrost","AUSS.OL":"Austevoll Seafood","GSF.OL":"Grieg Seafood"})
add("Oslo Børs","NOK","Finans",{"DNB.OL":"DNB","GJF.OL":"Gjensidige","STB.OL":"Storebrand","PROT.OL":"Protector Forsikring","SB1NO.OL":"SpareBank 1 Sør-Norge","MING.OL":"SpareBank 1 SMN"})
add("Oslo Børs","NOK","Shipping",{"FRO.OL":"Frontline","BWLPG.OL":"BW LPG","HAFNI.OL":"Hafnia","HAUTO.OL":"Höegh Autoliners","WAWI.OL":"Wallenius Wilhelmsen","ODF.OL":"Odfjell"})
add("Oslo Børs","NOK","Industri og materialer",{"KOG.OL":"Kongsberg Gruppen","NHY.OL":"Norsk Hydro","YAR.OL":"Yara","TOM.OL":"Tomra","ELK.OL":"Elkem","VEI.OL":"Veidekke","AFG.OL":"AF Gruppen","MULTI.OL":"Multiconsult","NORCO.OL":"Norconsult"})
add("Oslo Børs","NOK","Teknologi og telekom",{"TEL.OL":"Telenor","NOD.OL":"Nordic Semiconductor","ATEA.OL":"Atea","BOUV.OL":"Bouvet","KIT.OL":"Kitron","AUTO.OL":"AutoStore"})
add("Oslo Børs","NOK","Forbruk og eiendom",{"ORK.OL":"Orkla","SATS.OL":"SATS","ENTRA.OL":"Entra"})
add("Asia","JPY","Industri/teknologi",{"7203.T":"Toyota","6758.T":"Sony","8035.T":"Tokyo Electron","8058.T":"Mitsubishi","4063.T":"Shin-Etsu"})
add("Asia","HKD","Teknologi",{"0700.HK":"Tencent","9988.HK":"Alibaba","3690.HK":"Meituan","1810.HK":"Xiaomi"})
add("Asia","KRW","Teknologi",{"005930.KS":"Samsung Electronics","000660.KS":"SK Hynix"})
add("Asia","INR","Industri/teknologi",{"RELIANCE.NS":"Reliance Industries","TCS.NS":"Tata Consultancy Services"})
add("Asia","AUD","Metaller/energi",{"BHP.AX":"BHP","RIO.AX":"Rio Tinto","FMG.AX":"Fortescue","WDS.AX":"Woodside"})
add("Råvarer","USD","Landbruk",{"ZW=F":"Hvete","ZC=F":"Mais","ZS=F":"Soyabønner","KC=F":"Kaffe","CC=F":"Kakao","SB=F":"Sukker"})
add("Råvarer","USD","Energi",{"CL=F":"WTI","BZ=F":"Brent","NG=F":"Naturgass"})
add("Råvarer","USD","Metaller",{"HG=F":"Kobber","GC=F":"Gull","SI=F":"Sølv","PL=F":"Platina"})
add("ETF","USD","Diversifisert",{"SPY":"S&P 500 (referanse)","VT":"Globalt aksjefond (referanse)","GLD":"Gull (ETF)","SLV":"Sølv (ETF)","USO":"Olje (fond)","UNG":"Naturgass (fond)","DBA":"Landbruk (fond)","DBC":"Bred råvarekurv (fond)"})
from oslo_list import EXTRA as OSLO_EXTRA
ASSETS.update(OSLO_EXTRA)
# FX tickers quote NOK per unit of local currency.
FX={c:f"{c}NOK=X" for c in ["USD","EUR","GBP","CHF","DKK","SEK","JPY","HKD","AUD"]}
# Yahoo lacks direct KRW/NOK and INR/NOK; use NOK per USD / local currency per USD.
FX_CROSS={"KRW":"KRW=X","INR":"INR=X"}
RELATED={"ZW=F":["ADM","BG","DE","YAR.OL"],"ZC=F":["ADM","BG","CF","MOS","DE"],"ZS=F":["ADM","BG","DE"],"KC=F":["SBUX","NESN.SW"],"CC=F":["NESN.SW"],"SB=F":["KO","PEP"],"NG=F":["EQNR.OL","SHEL.L","EOG","YAR.OL"],"CL=F":["XOM","CVX","SHEL.L","EQNR.OL","AKRBP.OL"],"BZ=F":["EQNR.OL","AKRBP.OL","BP.L","TTE.PA"],"HG=F":["FCX","BHP.AX","RIO.L","GLEN.L"],"GC=F":["NEM"],"SI=F":["NEM"]}
def clean(s):
    x=pd.to_numeric(s,errors="coerce").replace([np.inf,-np.inf],np.nan).dropna()
    idx=pd.to_datetime(x.index,utc=True).tz_convert(None).normalize()
    x.index=idx
    return x[~x.index.duplicated(keep="last")].sort_index()
def features(p):
    p=clean(p)
    if len(p)<210 or (p<=0).any(): raise ValueError("Mangler minst 210 positive dagskurser")
    r=p.pct_change(fill_method=None)
    sma50=p.rolling(50).mean(); sma200=p.rolling(200).mean()
    vol=r.rolling(63).std()*np.sqrt(252)
    m20=p.pct_change(20,fill_method=None); m63=p.pct_change(63,fill_method=None); m126=p.pct_change(126,fill_method=None)
    votes=(p>sma200).astype(int)*2-1+(sma50>sma200).astype(int)*2-1+(m63>0).astype(int)*2-1+(m126>0).astype(int)*2-1
    drawdown=p/p.rolling(252,min_periods=200).max()-1
    x=pd.DataFrame({"m20":m20,"m63":m63,"m126":m126,"trend":p/sma200-1,"cross":sma50/sma200-1,"vol":vol,"drawdown":drawdown,"vote":votes,"close":p,"rank":.65*m126/vol.replace(0,np.nan)+.35*votes/4})
    return x.replace([np.inf,-np.inf],np.nan).dropna()
def label(v,ranking):
    if v>=2 and ranking>0: return "Kjøpskandidat"
    if v<=-2 and ranking<0: return "Salgskandidat / unngå"
    return "Avvent"
def screen(prices, symbols, now=None):
    now=pd.Timestamp(now or pd.Timestamp.utcnow().date())
    rows=[]; errors={}
    for s in symbols:
        try:
            if s not in prices or prices[s].dropna().empty: raise ValueError("Ingen kursdata fra leverandøren (kan skyldes ticker eller midlertidig begrensning)")
            f=features(prices[s]); a=f.iloc[-1]; d=f.index[-1]
            if (now-d).days>7: raise ValueError(f"Foreldet kurs ({d.date()})")
            n,m,c,sector=ASSETS.get(s,(s,"Egendefinert","Ukjent","Ukjent"))
            rows.append(dict(Ticker=s,Navn=n,Marked=m,Valuta=c,Sektor=sector,Signal=label(a.vote,a["rank"]),Score=a["rank"],Trend=int(a.vote),Momentum20=a.m20,Momentum63=a.m63,Momentum126=a.m126,Volatilitet=a.vol,Kurs=a.close,Drawdown=a.drawdown,Dato=str(d.date())))
        except Exception as e: errors[s]=str(e)
    return pd.DataFrame(rows).sort_values("Score",ascending=False).reset_index(drop=True) if rows else pd.DataFrame(),errors
def fundamental(info):
    """Snapshot only; never use today's fields as historical features."""
    specs={"Omsetningsvekst":("revenueGrowth",lambda x: np.clip(x/.20,-1,1)),"Driftsmargin":("operatingMargins",lambda x:np.clip((x-.10)/.20,-1,1)),"ROE":("returnOnEquity",lambda x:np.clip((x-.10)/.20,-1,1)),"P/E":("trailingPE",lambda x:np.clip((25-x)/25,-1,1) if x>0 else -1),"Gjeld/egenkapital (%)":("debtToEquity",lambda x:np.clip((100-x)/150,-1,1) if x>=0 else -1)}
    rows=[]; vals=[]
    for name,(key,fn) in specs.items():
        try:
            v=float(info[key])
            if not np.isfinite(v): continue
            score=float(fn(v)); vals.append(score); rows.append((name,v,score))
        except (KeyError,TypeError,ValueError): continue
    return (float(np.mean(vals)) if len(vals)>=3 else None),pd.DataFrame(rows,columns=["Nøkkeltall","Verdi","Bidrag"]),len(vals)
def to_nok(prices,symbols):
    out={}; missing={}
    for s in symbols:
        if s not in ASSETS or ASSETS[s][1]=="Råvarer": missing[s]="Ukjent valuta eller futures; utelatt"; continue
        try:
            p=clean(prices[s]); currency=ASSETS[s][2]
            if currency!="NOK":
                def align(s):
                    return clean(prices[s]).reindex(p.index,method="ffill",tolerance=pd.Timedelta(days=4))
                fx=align("USDNOK=X")/align(FX_CROSS[currency]) if currency in FX_CROSS else align(FX[currency])
                if currency=="GBP" and s.endswith(".L"): fx=fx/100
                p=(p*fx.where(fx>0)).replace([np.inf,-np.inf],np.nan).dropna()
            if len(p)<240 or (p<=0).any(): raise ValueError("Utilstrekkelig kurs/valutadata")
            out[s]=p
        except Exception as e: missing[s]=str(e)
    return pd.DataFrame(out),missing
def stats(ret):
    ret=ret.dropna()
    if not len(ret): return {}
    wealth=(1+ret).cumprod(); peak=wealth.cummax().clip(lower=1)
    return {"Totalavkastning":float(wealth.iloc[-1]-1),"Årlig avkastning":float(wealth.iloc[-1]**(252/len(ret))-1),"Maksimalt verdifall":float((wealth/peak-1).min()),"Årlig volatilitet":float(ret.std()*np.sqrt(252)),"Sharpe (0 % rente)":float(ret.mean()/ret.std()*np.sqrt(252)) if ret.std()>0 else None}
def portfolio(nok,capital=10000,k=3,commission=29,spread_bps=15,allocation=.9):
    """Monthly rank; decide at month-end close, execute next common close; hold through next rebalance.
    Fractional shares assumption; transaction cost fixed per changed instrument + proportional."""
    if len(nok.columns)<2: raise ValueError("Trenger minst to instrumenter med NOK-historikk")
    # Individual feature calculation before alignment (avoid compressing market calendars).
    rankings=pd.DataFrame({s:features(nok[s])["rank"] for s in nok}).reindex(nok.index)
    p=nok.dropna(how="any")
    if len(p)<260: raise ValueError("For kort felles historikk. Velg færre markeder.")
    ranks=rankings.reindex(p.index)
    dates=p.index
    month_ends=pd.Series(dates,index=dates).groupby(dates.to_period("M")).last().iloc[:-1]
    decisions=set(month_ends)
    shares=pd.Series(0.,index=p.columns); cash=float(capital); pending=None
    value=[]; transactions=[]; started=False; ref_start=None
    for i,d in enumerate(dates):
        px=p.loc[d]
        if pending is not None:
            wealth=float(cash+(shares*px).sum())
            target=pd.Series(0.,index=p.columns)
            if len(pending): target.loc[pending]=wealth*allocation/len(pending)/px.loc[pending]
            delta=target-shares
            # Rebalances trade only material differences; close cash accounting and fixed fee.
            changed=(delta*px).abs()>max(1.,commission)
            delta=delta.where(changed,0.)
            notional=float((delta.abs()*px).sum()); fees=float(changed.sum()*commission+notional*spread_bps/10000)
            # If desired allocation doesn't leave enough room, retain existing holdings.
            if cash-float((delta*px).sum())-fees>=0:
                cash-=float((delta*px).sum())+fees; shares+=delta
                if changed.any(): transactions.append({"Dato":str(d.date()),"Posisjoner":int((shares>0).sum()),"Kostnad NOK":round(fees,2),"Omsatt NOK":round(notional,2)})
            pending=None
        if started: value.append((d,float(cash+(shares*px).sum())))
        if d in decisions and i+1<len(dates):
            scores=ranks.loc[d].dropna()
            if len(scores)>=2:
                pending=scores[scores>0].nlargest(k).index.tolist()
                if not started:
                    started=True; ref_start=d; value.append((d,float(capital)))
    if len(value)<30: raise ValueError("For kort simuleringsperiode etter oppvarming")
    curve=pd.Series(dict(value),name="Strategi NOK").sort_index()
    # Same-date equal-weight buy-and-hold comparison, before its trading costs.
    baseline=(p.loc[curve.index]/p.loc[ref_start]).mean(axis=1)*capital
    return pd.concat([curve,baseline.rename("Lik vekting, kjøp og hold (før kostnader)")],axis=1),pd.DataFrame(transactions),stats(curve.pct_change(fill_method=None)),stats(baseline.pct_change(fill_method=None))
def probability(p,h=21):
    """Expanding walk-forward logistic regression. Purge labels crossing test boundary.
    Metrics are out-of-sample but universe/model selection and overlapping outcomes limit inference."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    x=features(p); cols=["m20","m63","m126","trend","cross","vol","drawdown"]
    y=(x.close.shift(-h)/x.close-1)
    labeled=x.iloc[:-h].copy(); target=(y.iloc[:-h]>0).astype(int)
    if len(labeled)<440: raise ValueError("Velg minst 5 års historikk for sannsynlighetsmodell")
    preds=[]; actual=[]; baseline=[]; dates=[]
    for start in range(300+h,len(labeled),63):
        end=min(start+63,len(labeled)); train_end=start-h
        yy=target.iloc[:train_end]
        if yy.nunique()<2: continue
        model=make_pipeline(StandardScaler(),LogisticRegression(C=.3,max_iter=500))
        model.fit(labeled[cols].iloc[:train_end],yy)
        dates.extend(labeled.index[start:end])
        preds.extend(model.predict_proba(labeled[cols].iloc[start:end])[:,1])
        actual.extend(target.iloc[start:end]); baseline.extend([yy.mean()]*(end-start))
    if len(preds)<100 or target.nunique()<2: raise ValueError("For få valideringsobservasjoner")
    model=make_pipeline(StandardScaler(),LogisticRegression(C=.3,max_iter=500))
    model.fit(labeled[cols],target)
    score=float(np.mean((np.array(preds)-np.array(actual))**2)); base=float(np.mean((np.array(baseline)-np.array(actual))**2))
    latest=float(model.predict_proba(x[cols].tail(1))[0,1])
    bins=pd.DataFrame({"p":preds,"y":actual}); bins["bin"]=pd.cut(bins.p,[0,.2,.4,.6,.8,1],include_lowest=True)
    report=bins.groupby("bin",observed=True).agg(Estimert=("p","mean"),Observert=("y","mean"),Antall=("y","size")).reset_index(); report["bin"]=report["bin"].astype(str)
    from validation import diagnostics
    diag=diagnostics(preds,actual,baseline,h,dates)
    diag["observations"]["Sluttdato"]=x.index.to_series().shift(-h).reindex(dates).to_numpy()
    return {**diag,"prob":latest,"base_rate":float(target.mean()),"brier":score,"baseline":base,"n":len(preds),"calibration":report,"better":score<base,"accuracy":float(np.mean((np.array(preds)>=.5)==np.array(actual)))}
# Selected proxy locations; not production-weighted and no claim of country-wide coverage.
REGIONS={"ZW=F":[("Kansas, USA",38.5,-98.0),("Nord-Frankrike",49.8,2.3)],"ZC=F":[("Iowa, USA",42.0,-93.5),("Mato Grosso, Brasil",-12.5,-55.5)],"ZS=F":[("Mato Grosso, Brasil",-12.5,-55.5),("Iowa, USA",42.0,-93.5)],"KC=F":[("Minas Gerais, Brasil",-21.4,-45.0),("Dak Lak, Vietnam",12.7,108.0)],"CC=F":[("Elfenbenskysten",6.6,-6.5),("Ghana",6.7,-1.6)],"SB=F":[("São Paulo, Brasil",-21.2,-48.0)],"NG=F":[("Chicago, USA",41.88,-87.63),("Houston, USA",29.76,-95.37)]}
def lag_study(weather,close,field="precipitation_sum"):
    """Exploratory weather anomaly vs subsequent 5-session return, split chronological.
    Uses historical realized weather (not archived forecasts); avoid same-day weather leakage with 7-day availability buffer."""
    daily=weather[field].astype(float).sort_index()
    accum=daily.rolling(14,min_periods=14).mean()
    # trailing same-season approximate baseline over past two years (30-day bands at 1 and 2 years prior).
    season=(accum.shift(365).rolling(31,min_periods=20).mean()+accum.shift(730).rolling(31,min_periods=20).mean())/2
    anomaly=(accum-season).shift(7)
    close=clean(close); forward=close.shift(-5)/close-1
    rows=[]
    # Delay in calendar days after the conservative buffer; use identical weather date mapping.
    for delay in [0,7,14,30,60,90]:
        a=anomaly.shift(delay).reindex(close.index)
        joined=pd.concat([a.rename("a"),forward.rename("ret")],axis=1).dropna()
        cut=int(len(joined)*.7); train=joined.iloc[:max(0,cut-5)]; test=joined.iloc[cut:]
        if len(train)<100 or len(test)<50: continue
        rows.append({"Forsinkelse dager (etter 7d buffer)":delay,"Korrelasjon utvikling":train.a.corr(train.ret),"Korrelasjon senere periode":test.a.corr(test.ret),"N senere":len(test)})
    return pd.DataFrame(rows)

def commodity_equity_lag(commodity, equity):
    """Exploratory across assets: prior five common-session commodity return vs next 5-session stock return."""
    x=pd.concat([clean(commodity).rename("c"),clean(equity).rename("e")],axis=1).dropna()
    shock=x.c.pct_change(5,fill_method=None)
    future=x.e.shift(-5)/x.e-1
    rows=[]
    for d in [1,5,10,21,63]:
        z=pd.concat([shock.shift(d).rename("shock"),future.rename("return")],axis=1).dropna()
        cut=int(len(z)*.7)
        a,b=z.iloc[:max(0,cut-5)],z.iloc[cut:]
        if len(a)>=100 and len(b)>=50:
            rows.append({"Forsinkelse (felles handelsdager)":d,"Korrelasjon utvikling":a.shock.corr(a["return"]),"Korrelasjon senere periode":b.shock.corr(b["return"]),"N senere":len(b)})
    return pd.DataFrame(rows)
