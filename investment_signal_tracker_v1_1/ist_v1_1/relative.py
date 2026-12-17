"""Exploratory local benchmark forecasts. Labels become available at exit close."""
import numpy as np
import pandas as pd
from tracker import features
from risk_engine import benchmark_for
from portfolio_builder import order_cost

WINDOWS=(5,10,21)
TRAIN=15
TEST=8


def estimate(returns,states,current,h):
    # Non-overlapping next-close returns. At the next decision, the previous
    # exit is still one session away, so purge the adjacent observation.
    series=pd.Series(returns,dtype=float)
    same=series.where(np.asarray(states)==current)
    def forecast(x):
        past=x.shift(2).expanding(min_periods=TRAIN)
        n=past.count()
        return past.median()*n/(n+TRAIN)
    pred=forecast(same)
    base=forecast(series)
    valid=same.notna() & pred.notna() & base.notna()
    y=same[valid]
    n=int(same.count())
    point=float(same.median()*n/(n+TRAIN)) if n>=TRAIN else None
    result={"Dager":h,"Perioder":n,"Tester":len(y),"Estimat (pp)":None if point is None else 100*point,
            "Bedring (pp)":None,"Treff (%)":None,"Støtte":"For lite data"}
    if len(y)<TEST:
        return result
    err=(y-pred[valid]).abs().mean()
    gain=min(y.abs().mean(),(y-base[valid]).abs().mean())-err
    hits=(pred[valid]*y>0).mean()
    result.update({"Bedring (pp)":100*gain,"Treff (%)":100*hits,"Støtte":"Uavklart"})
    if gain>1e-8 and hits>.5 and abs(point)>1e-8:
        result["Støtte"]="Over" if point>0 else "Under"
    return result


def horizons(prices,symbol,asof):
    b=benchmark_for(symbol)
    if not b or b not in prices or symbol not in prices or pd.isna(asof):
        return []
    day=pd.Timestamp(asof)
    x=prices.loc[prices.index<=day,[symbol,b]].sort_index().dropna(how="all")
    x=x.where(np.isfinite(x)&(x>0))
    if len(x)<210 or x.index.has_duplicates or x.index[-1]!=day or x.iloc[-1].isna().any():
        return []
    try:
        f=features(x[symbol])
    except ValueError:
        return []
    if f.empty or f.index[-1]!=day:
        return []
    state=pd.Series(np.select([(f.vote>=2)&(f["rank"]>0),(f.vote<=-2)&(f["rank"]<0)],
                              [1,-1],0),index=f.index).reindex(x.index)
    rows=[]
    valid=x.notna().all(axis=1)
    gaps=x.index.to_series().diff().dt.days.gt(7)
    for h in WINDOWS:
        ok=valid.rolling(h+2).sum().eq(h+2) & gaps.rolling(h+1).sum().eq(0)
        r=x/x.shift(h)-1
        excess=(r[symbol]-r[b]).where(ok).shift(-h-1).where(state.notna())
        idx=x.index[-h-2::-h][::-1]
        rows.append(estimate(excess.loc[idx].to_numpy(),state.loc[idx].to_numpy(),state.iloc[-1],h))
    return rows


def annotate(table,snap,costs=None):
    out=table.copy()
    history={}
    labels=[]
    # A fresh scan replaces the session snapshot. No database writes.
    cache=snap.setdefault("_relative_v1",{})
    for r in table.itertuples():
        b=benchmark_for(r.Ticker)
        rows=[]
        if r.Handling!="Mangler data" and b and b not in snap["unadjusted"]:
            key=(r.Ticker,r.Dato)
            if key not in cache:
                cache[key]=horizons(snap["prices"],r.Ticker,r.Dato)
            rows=cache[key]
        history[r.Ticker]=rows
        supported=[v for v in rows if v["Støtte"] in ("Over","Under")]
        side="Uavklart" if rows else "Mangler data"
        h=point=net=None
        if supported:
            if len({v["Støtte"] for v in supported})>1:
                side="Sprik"
            else:
                v=supported[0]
                side,h,point=v["Støtte"],v["Dager"],v["Estimat (pp)"]
                if costs and r.Ticker in costs and r.Handling=="Kjøp":
                    net=point-costs[r.Ticker]
        labels.append((side,f"{h} d" if h else "–",point,net))
    out[["Mot indeks","Horisont","Estimat (pp)","Etter kostn. (pp)"]]=pd.DataFrame(labels,index=out.index)
    if not costs:
        out=out.drop(columns="Etter kostn. (pp)")
    return out,history


def round_trip(trades,cfg):
    costs={}
    for symbol,amount in zip(trades.get("Ticker",[]),trades.get("Beløp NOK",[])):
        if amount>0:
            fee=order_cost(amount,cfg["commission"],cfg["commission_bps"],cfg["spread_bps"])
            costs[symbol]=200*float(fee)/float(amount)
    return costs


def candidate_costs(trades,cfg,snap,rank,budget):
    """Price each eligible alternative as if one slot were available."""
    from portfolio_builder import _quote,_money
    from paper_builder import affordable_units
    costs=round_trip(trades,cfg)
    def fee(value):
        return order_cost(value,cfg["commission"],cfg["commission_bps"],cfg["spread_bps"])
    for r in rank.itertuples():
        if r.Ticker in costs or r.Signal!="Kjøpskandidat" or r.Samlet<10:
            continue
        price=_quote(r.Ticker,pd.Timestamp(r.Dato),snap["prices"],snap["quotes"])
        units=affordable_units(price,_money(budget),fee)
        if units:
            value=price*units
            costs[r.Ticker]=200*float(fee(value))/float(value)
    return costs
