"""Transparent historical risk and additional candidate evidence; never a probability of profit."""
from __future__ import annotations
import numpy as np
import pandas as pd
from tracker import ASSETS, FX, FX_CROSS, clean

# Same local currency, broad-market benchmark where available. No silent fallback.
BENCHMARKS={"NOK":"OSEBX.OL","USD":"^GSPC","EUR":"^STOXX50E","GBP":"^FTSE","CHF":"^SSMI","SEK":"^OMX","JPY":"^N225","HKD":"^HSI","KRW":"^KS11","INR":"^NSEI","AUD":"^AXJO","DKK":"^OMXC25"}
BENCHMARK_NAMES={"OSEBX.OL":"OSEBX (Oslo)","^GSPC":"S&P 500","^STOXX50E":"EURO STOXX 50","^FTSE":"FTSE 100","^SSMI":"SMI","^OMX":"OMX Stockholm","^N225":"Nikkei 225","^HSI":"Hang Seng","^KS11":"KOSPI","^NSEI":"NIFTY 50","^AXJO":"ASX 200","^OMXC25":"OMX Copenhagen 25"}
def benchmark_for(symbol):
    a=ASSETS.get(symbol)
    return BENCHMARKS.get(a[2]) if a and a[1] not in ("Råvarer","ETF","Egendefinert") else None
def fx_factor(prices,symbol,idx):
    # Return NOK per local currency unit (or per pence for known .L listings).
    a=ASSETS.get(symbol)
    if not a: return None
    c=a[2]
    def aligned(s):
        return clean(prices[s]).reindex(idx,method="ffill",tolerance=pd.Timedelta(days=4))
    try:
        if c=="NOK": return pd.Series(1.,index=idx)
        f=aligned("USDNOK=X")/aligned(FX_CROSS[c]) if c in FX_CROSS else aligned(FX[c])
        return (f/100 if c=="GBP" and symbol.endswith(".L") else f).where(f>0)
    except (KeyError,ValueError,TypeError): return None

def historical_risk(close):
    p=clean(close)
    if len(p)<210 or (p<=0).any(): raise ValueError("For lite historikk")
    r=p.pct_change(fill_method=None).dropna()
    recent=r.tail(252)
    vol=float(r.tail(63).std()*np.sqrt(252))
    curve=p.tail(252); mdd=float((curve/curve.cummax()-1).min())
    q05=float(recent.quantile(.05))
    es05=float(recent[recent<=q05].mean())
    monthly=p.pct_change(21,fill_method=None).dropna().tail(252)
    q21=float(monthly.quantile(.10))
    # Simple ordinal buckets. Use worst observed dimension, not arbitrary weighted average.
    def band(v,bounds): return 0 if v<bounds[0] else 1 if v<bounds[1] else 2 if v<bounds[2] else 3
    grades=[band(vol,(.15,.25,.40)),band(-mdd,(.10,.20,.35)),band(-es05,(.018,.03,.05))]
    return dict(vol63=vol,max_dd=mdd,var95=q05,es95=es05,q21=q21,grade=max(grades))

def supplemental(close,volume=None,benchmark=None):
    p=clean(close)
    if len(p)<65 or (p<=0).any(): raise ValueError("For kort kurshistorikk")
    delta=p.diff()
    gain=delta.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    loss=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    g,l=float(gain.iloc[-1]),float(loss.iloc[-1])
    rsi=50. if g==0 and l==0 else 100. if l==0 else 100-(100/(1+g/l))
    prior_high=float(p.iloc[-56:-1].max())
    breakout=float(p.iloc[-1]/prior_high-1)
    rel=None; beta=None; bench_date=None; bench_return=None; asset_return=None
    if benchmark is not None:
        b=clean(benchmark)
        join=pd.concat([p.rename("p"),b.rename("b")],axis=1,join="inner").dropna()
        if len(join)>=64 and join.index[-1]==p.index[-1] and (join>0).all().all():
            asset_return=float(join.p.iloc[-1]/join.p.iloc[-64]-1)
            bench_return=float(join.b.iloc[-1]/join.b.iloc[-64]-1)
            rel=asset_return-bench_return; bench_date=str(join.index[-1].date())
            r=join.pct_change(fill_method=None).dropna().tail(126)
            if len(r)>=60 and r.b.var()>0: beta=float(r.p.cov(r.b)/r.b.var())
    ratio=None; vol_med=None
    if volume is not None:
        v=pd.to_numeric(volume,errors="coerce").reindex(p.index)
        prev=v.iloc[-21:-1]
        if len(prev)==20 and prev.notna().sum()==20 and prev.median()>0 and pd.notna(v.iloc[-1]) and v.iloc[-1]>0:
            ratio=float(v.iloc[-1]/prev.median())
        v20=v.tail(20)
        if v20.notna().sum()>=15: vol_med=float(v20.median())
    flags=[]; cautions=[]
    if rel is not None:
        if rel>0: flags.append("Sterkere enn lokal indeks (63 perioder)")
        else: cautions.append("Svakere enn lokal indeks (63 perioder)")
    if breakout>0:
        flags.append("Brudd over 55 dagers tidligere sluttkurstopp")
        if ratio is not None and ratio>=1.5: flags.append("Brudd med forhøyet volum")
    if rsi>=70: cautions.append("Høy RSI (≥70): mulig kortsiktig strekk")
    if rsi<=30: cautions.append("Lav RSI (≤30): presset momentum, ikke automatisk kjøp")
    if ratio is not None and ratio>=1.5 and p.iloc[-1]<p.iloc[-2]: cautions.append("Høyt volum på nedgangsdag")
    return dict(rsi=rsi,breakout=breakout,rel=rel,beta=beta,vol_ratio=ratio,vol_med=vol_med,flags=flags,cautions=cautions,bench_date=bench_date,bench_return=bench_return,asset_return=asset_return)

LABELS=["Relativt lav","Moderat","Høy","Svært høy"]
def enrich(prices,volumes,rank,quote_prices=None):
    """Market risk in NOK where reliable FX exists. No grade if NOK conversion unavailable.
    Not an overall suitability or fundamental assessment. Tradeability warnings are separate."""
    rows=[]; details={}
    for record in rank.to_dict("records"):
        s=record["Ticker"]; p=clean(prices[s]); a=ASSETS.get(s)
        b=benchmark_for(s); bench=prices[b] if b and b in prices else None
        v=volumes[s] if s in volumes else None
        evidence=supplemental(p,v,bench)
        fx=fx_factor(prices,s,p.index)
        local=historical_risk(p); measured=local; basis="Lokal pris"
        if a and a[1]!="Råvarer" and fx is not None:
            adjusted=(p*fx).dropna()
            if len(adjusted)>=210 and adjusted.index[-1]==p.index[-1]:
                measured=historical_risk(adjusted); basis="NOK"
        turnover=None
        if a and a[1]!="Råvarer" and fx is not None and v is not None and quote_prices is not None and s in quote_prices:
            actual=clean(quote_prices[s]).reindex(p.index)
            value=(actual*v.reindex(p.index)*fx).tail(20)
            if value.notna().sum()>=15 and value.median()>0: turnover=float(value.median())
        cautions=list(evidence["cautions"])
        if a and a[2]!="NOK": cautions.append("Valutaeksponering mot NOK")
        if a and a[1]=="Råvarer": cautions.append("Futuresindikator: ingen direkte handel; rullering og produktets giring ikke modellert")
        if basis!="NOK" and a and a[1]!="Råvarer": cautions.append("NOK-risiko ikke tilgjengelig; risiko målt i lokal pris")
        if turnover is not None and turnover<1e6: cautions.append("Lav estimert daglig omsetning (<1 mill. NOK)")
        elif turnover is None and a and a[1]!="Råvarer": cautions.append("Likviditet ikke målt")
        level=LABELS[measured["grade"]]
        rows.append({**record,"Risiko":level,"Risikograd":measured["grade"],"RisikoValuta":basis,"Risikovol":measured["vol63"],"MaksFall":measured["max_dd"],"Stress21":measured["q21"],"ES95":measured["es95"],"RelStyrke":evidence["rel"],"RSI":evidence["rsi"],"VolumRatio":evidence["vol_ratio"],"Bekreftelser":len(evidence["flags"]),"OmsetningNOK":turnover})
        details[s]={**measured,**evidence,"cautions":cautions,"turnover":turnover,"basis":basis,"benchmark":b,"level":level}
    return pd.DataFrame(rows),details

def risk_fundamentals(info):
    def number(key):
        try:
            v=float(info.get(key))
            return v if np.isfinite(v) else None
        except (ValueError,TypeError): return None
    dte=number("debtToEquity"); margin=number("operatingMargins"); fcf=number("freeCashflow"); current=number("currentRatio"); pe=number("trailingPE")
    rows=[]
    sector=str(info.get("sector",""))
    financial=sector.lower()=="financial services"
    if dte is not None: rows.append(("Gjeld/egenkapital",f"{dte:.0f} %","Sektorspesifikk" if financial else "Høy gjeldsgrad" if dte>150 else "Målt"))
    if fcf is not None: rows.append(("Fri kontantstrøm",f"{fcf:,.0f} {info.get('financialCurrency','')}".strip(),"Negativ" if fcf<0 else "Positiv / null"))
    if margin is not None: rows.append(("Driftsmargin",f"{margin:.1%}","Negativ" if margin<0 else "Ikke negativ"))
    if current is not None: rows.append(("Likviditetsgrad",f"{current:.2f}","Sektorspesifikk" if financial else "Under 1" if current<1 else "Minst 1"))
    if pe is not None: rows.append(("Historisk P/E",f"{pe:.1f}","Høy multiplikator (>35); må sammenlignes i sektor" if pe>35 else "Målt"))
    return pd.DataFrame(rows,columns=["Faktor","Nøkkeltall","Observasjon"])
