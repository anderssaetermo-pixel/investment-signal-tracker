"""Risk budgets on a fixed set of eligible names. Never borrow or fill vacant slots."""
from decimal import Decimal
import numpy as np
import pandas as pd
from sklearn.covariance import LedoitWolf
from portfolio_builder import order_cost, _money
from risk_engine import fx_factor

MODES={"risk":"Risikobalansert","tilt":"Risiko og signalstyrke","equal":"Lik fordeling"}


def covariance(prices,symbols,day):
    history=prices.loc[:day]
    p=history[symbols].dropna(how="all").tail(253).copy()
    if len(p)<101 or p.index.has_duplicates or not p.index.is_monotonic_increasing or p.index[-1]!=day:
        return None
    for s in symbols:
        fx=fx_factor(history,s,p.index)
        if fx is None:
            return None
        p[s]=p[s]*fx
    r=p.where(p>0).pct_change(fill_method=None).replace([np.inf,-np.inf],np.nan).dropna()
    if len(r)<100 or (r.std()<1e-6).any():
        return None
    return LedoitWolf().fit(r).covariance_*252


def parity(cov):
    """Coordinate descent for min 0.5 x'Cx - sum(log x)."""
    x=1/np.sqrt(np.diag(cov))
    for _ in range(300):
        for i,d in enumerate(np.diag(cov)):
            b=cov[i]@x-d*x[i]
            x[i]=(np.hypot(b,2*np.sqrt(d))-b)/(2*d)
        if np.max(np.abs(x*(cov@x)-1))<1e-7:
            return x/x.sum()
    return None


def capped(weights,slot,ceiling,floors,fixed):
    """Bounded proportional allocation in integer øre. Equal split is always feasible."""
    n=len(weights)
    floor=np.array([slot if i in fixed else max(slot//2,floors[i]) for i in range(n)])
    cap=np.array([slot if i in fixed else min(ceiling,slot*3//2) for i in range(n)])
    lo,hi=0.,float(cap.max()/weights.min())
    for _ in range(64):
        mid=(lo+hi)/2
        if np.clip(weights*mid,floor,cap).sum()<=slot*n:
            lo=mid
        else:
            hi=mid
    amounts=np.floor(np.clip(weights*lo,floor,cap)).astype(int)
    remaining=slot*n-int(amounts.sum())
    for i in np.argsort(-(weights*lo-amounts)):
        if remaining>0 and amounts[i]<cap[i]:
            amounts[i]+=1
            remaining-=1
    if amounts.sum()>slot*n or (amounts<floor).any():
        raise ValueError("Ugyldig målfordeling.")
    return amounts


def size(prices,trades,capital,cfg,budget,check=None):
    from paper_builder import affordable_units
    if trades.empty:
        return trades,float(capital)
    mode=cfg.get("weighting","equal")
    if mode not in MODES:
        raise ValueError("Ukjent vektingsmetode")
    rows=trades.to_dict("records")
    n=len(rows)
    slot=int(_money(budget)*100)
    cap=_money(capital)
    ceiling=int(cap*Decimal(str(cfg["max_position_pct"])))
    units=[_money(r["Referansekurs NOK"]) for r in rows]
    def fee(amount):
        return order_cost(amount,cfg["commission"],cfg["commission_bps"],cfg["spread_bps"])
    floors=[int(100*(p+fee(p))) for p in units]
    cov=None
    weights=None
    if n>1 and mode!="equal":
        day=pd.Timestamp(min(trades.Kursdato))
        cov=covariance(prices,list(trades.Ticker),day)
        if cov is not None:
            weights=parity(cov)
    used=mode
    if weights is None:
        weights=np.ones(n)/n
        used="equal"
    if used=="tilt":
        weights*=.8+.4*np.clip((trades.Samlet.to_numpy(dtype=float)-10)/90,0,1)
        weights/=weights.sum()
    fixed=set()
    for _ in range(n+1):
        targets=capped(weights,slot,ceiling,floors,fixed)
        output=[]
        retry=set()
        for i,(row,price,target) in enumerate(zip(rows,units,targets)):
            target=Decimal(int(target))/100
            qty=affordable_units(price,target,fee)
            value=price*qty
            cost=fee(value)
            if qty<1 or value+cost>target:
                raise ValueError("Kjøpet overstiger budsjettrammen.")
            if check and not check(row["Ticker"],float(200*cost/value)):
                retry.add(i)
            updated=dict(row)
            updated.update({"Antall":qty,"Beløp NOK":float(value),"Kostnad NOK":float(cost),
                "Vekt":float(value/cap),"Målvekt inkl. gebyr":float(target/cap),
                "Målbudsjett NOK":float(target),"Lik vekt":row["Vekt"],"Lik antall":row["Antall"],
                "Vekting":MODES[used],"Kostnadsvern":i in fixed})
            output.append(updated)
        if not retry:
            break
        if retry & fixed:
            raise ValueError("Kostnadskravet er ikke oppfylt ved endelig fordeling.")
        fixed.update(retry)
    result=pd.DataFrame(output)
    if cov is not None:
        w=result.Vekt.to_numpy()
        result["Årlig volatilitet"]=np.sqrt(np.diag(cov))
        result["Risikobidrag"]=w*(cov@w)/(w@cov@w)
    cash=cap-sum(_money(r["Beløp NOK"])+_money(r["Kostnad NOK"]) for r in output)
    if cash<cap*Decimal(str(cfg["cash_pct"]))/100:
        raise ValueError("Fordelingen gir for liten kontantreserve.")
    return result,float(cash)
