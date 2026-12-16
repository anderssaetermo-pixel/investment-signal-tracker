"""Budget-constrained paper purchase proposals from the latest technical scan.

Horizon labels correspond to separately assessed model forecast windows, not optimized holding periods.
Only known, eligible instruments with complete NAV/quote currency data are considered.
"""
from __future__ import annotations
import math
from collections import Counter
from decimal import Decimal, ROUND_CEILING, ROUND_DOWN

import numpy as np
import pandas as pd

from validation import passes
from risk_engine import fx_factor
from tracker import ASSETS, clean, probability

HORIZON_DAYS = {"Kort · 5 handelsdager":5, "Mellomlang · 21 handelsdager":21, "Lang · 63 handelsdager":63}
HORIZONS = list(HORIZON_DAYS)
COLUMNS = ["Ticker", "Navn", "Marked", "Sektor", "Handling", "Tidshorisont", "Begrunnelse",
           "Risiko", "Risikograd", "Score", "Oppside P", "Risikokorrigert rang", "Brier", "Brier referanse", "Testobservasjoner", "Antall", "Referansekurs NOK", "Beløp NOK",
           "Kostnad NOK", "Total NOK", "Målbudsjett NOK", "Målvekt", "Vekt", "Stress horisont", "Stress NOK", "Kursdato",
           "Risikoindikatorer"]

def evaluate_candidates(rank, risk, prices, progress=None, audit=None):
    """Assess each eligible ticker/horizon using the existing walk-forward model in NOK."""
    candidates = rank.loc[rank.Signal.eq("Kjøpskandidat"),"Ticker"].unique().tolist()
    estimates, reasons = {}, {}
    for i,s in enumerate(candidates):
        estimates[s] = {}
        a = ASSETS.get(s)
        if not a or a[1] in ("Råvarer","Egendefinert") or risk.get(s,{}).get("basis")!="NOK":
            reasons[s] = "Utenfor kjent handelsunivers eller mangler NOK-risiko"
        else:
            local = clean(prices[s])
            factor = fx_factor(prices,s,local.index)
            if factor is None:
                reasons[s] = "Mangler valutadata"
            else:
                nok = (local*factor).dropna()
                if nok.empty or nok.index[-1]!=local.index[-1]:
                    reasons[s] = "Mangler fersk kurs i NOK"
                else:
                    issues=[]
                    for tag,h in HORIZON_DAYS.items():
                        try:
                            model=probability(nok,h)
                            family=len(rank)*len(HORIZONS)
                            approved=passes(model,family)
                            if audit is not None:
                                audit.append(dict(Ticker=s, Dager=h, N=model["n"], BSS=model["skill"],
                                                  Forecast=model["prob"],BaseRate=model["base_rate"],
                                                  AsOf=str(nok.index[-1].date()),Tag=tag,
                                                  Nedre=model["interval"][0], Øvre=model["interval"][1],
                                                  Blokker=model["blocks"], Godkjent=approved, Tester=family,
                                                  Årsak=("Godkjent" if approved else "Slo ikke basisrate" if not model["better"]
                                                         else "For få blokker" if model["blocks"]<12 else "Ustabil" if not model["stable"]
                                                         else "Intervall dekker null" if model["interval"][0]<=0 else "Ikke positiv uten overlapp"
                                                         if model["nonoverlap"]<=0 else "Flertestkorreksjon")))
                            if not model["better"]:
                                issues.append(f"{h}d: slo ikke basisrate"); continue
                            if not approved:
                                reason = ("for få tidsblokker" if model["blocks"]<12 else
                                          "ustabil mellom perioder" if not model["stable"] else
                                          "usikker effekt etter korreksjon")
                                issues.append(f"{h}d: {reason}"); continue
                            # Matching horizon, as a historical scenario, not a forecast.
                            q=float(nok.pct_change(h,fill_method=None).dropna().tail(252).quantile(.10))
                            estimates[s][tag]={"prob":model["prob"],"brier":model["brier"],
                                               "baseline":model["baseline"],"n":model["n"],"stress":q}
                        except (ValueError,KeyError) as e:
                            if audit is not None:
                                audit.append(dict(Ticker=s,Dager=h,Godkjent=False,Årsak=str(e)))
                            issues.append(f"{h}d: {e}")
                    if issues: reasons[s]="; ".join(issues)
        if progress is not None: progress((i+1)/max(1,len(candidates)))
    return estimates,reasons

def best_horizon(models, horizons, grade, risk_weight, min_probability):
    """Rank by P(up) minus explicit risk penalties, not expected return."""
    options=[]
    for tag,d in models.items():
        if tag not in horizons or not np.isfinite(d["prob"]) or not min_probability <= d["prob"] <= 1 or not np.isfinite(d["stress"]) or not d["brier"] < d["baseline"] or d["n"] < 100:
            continue
        risk_index=(grade/3 + min(1.,max(0.,-d["stress"])/.30))/2
        score=d["prob"]-risk_weight*risk_index
        options.append((score,tag,d))
    return max(options,key=lambda x:(x[0],-HORIZON_DAYS[x[1]])) if options else None

def _money(x, rounding=ROUND_DOWN):
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=rounding)

def order_cost(value, minimum, commission_bps, spread_bps):
    amount=Decimal(str(value))
    commission=max(Decimal(str(minimum)), amount*Decimal(str(commission_bps))/10000)
    return _money(commission+amount*Decimal(str(spread_bps))/10000,ROUND_CEILING)


def _quote(symbol, day, prices, quotes):
    if symbol not in quotes:
        return None
    q = clean(quotes[symbol])
    if q.empty or q.index[-1] != day or q.iloc[-1] <= 0:
        return None
    factor = fx_factor(prices, symbol, pd.DatetimeIndex([day]))
    if factor is None:
        return None
    value = float(q.iloc[-1] * factor.iloc[0])
    if not np.isfinite(value) or value <= 0:
        return None
    # Round up the estimated execution reference, ensuring no overspend.
    return _money(value, ROUND_CEILING)

def _weighted_budgets(scores, budget, ceiling, exponent=2):
    """Allocate a fixed cash budget pro rata with a hard per-position ceiling.

    Capped shares are redistributed proportionally to uncapped names, up to their
    caps. Rounding is down to whole øre; leftover cash is never borrowed.
    exponent=0 yields equal allocation.
    """
    n=len(scores)
    if not n or budget<=0 or ceiling<=0:
        return [Decimal(0)]*n
    remaining=min(budget,ceiling*n)
    allocations=[Decimal(0)]*n
    strength=[Decimal(str(max(0.01,float(score))))**int(exponent) for score in scores]
    pending=list(range(n))
    while pending and remaining>0:
        total_strength=sum((strength[i] for i in pending),Decimal(0))
        caps=[i for i in pending if remaining*strength[i]/total_strength>=ceiling]
        if caps:
            for i in caps:
                allocations[i]=ceiling
                remaining-=ceiling
            pending=[i for i in pending if i not in caps]
        else:
            for i in pending:
                allocations[i]=_money(remaining*strength[i]/total_strength)
            break
    return allocations


def build_proposal(rank, risk, prices, quotes, capital=10000, max_positions=5,
                   cash_pct=10, max_risk=2, commission=29, spread_bps=15,
                   sectors_limit=2, horizons=None, markets=None, now=None,
                   estimates=None, model_errors=None, risk_weight=.20, min_probability=.50,
                   max_position_pct=30, weight_exponent=2, commission_bps=0):
    """Return score-weighted paper buys, estimated cash and excluded candidates.

    Position budgets follow max(0.01, risk-adjusted rank)**weight_exponent.
    Each budget is capped as a percentage of total capital, including fees.
    Fewer eligible positions reduce deployable capital proportionately.
    """
    numbers = [commission_bps,capital, cash_pct, commission, spread_bps, risk_weight, min_probability,
               max_position_pct, weight_exponent]
    if any(not math.isfinite(float(x)) for x in numbers):
        raise ValueError("Innstillingene må være endelige tall")
    if commission_bps<0 or capital <= 0 or not 0 <= cash_pct <= 100 or commission < 0 or spread_bps < 0:
        raise ValueError("Ugyldig kapital, reserve eller handelskostnad")
    if int(max_positions) != max_positions or max_positions < 1 or int(sectors_limit) != sectors_limit or sectors_limit < 1:
        raise ValueError("Antall posisjoner må være positive heltall")
    if not 0<=risk_weight<=1 or not .5<=min_probability<=1:
        raise ValueError("Ugyldig sannsynlighets- eller risikovekt")
    if not 0<max_position_pct<=100 or weight_exponent not in (0,1,2,3):
        raise ValueError("Ugyldig maksimal posisjonsvekt eller vektingsstyrke")
    if max_risk not in (0, 1, 2, 3):
        raise ValueError("Ugyldig risikoklasse")
    selected_horizons = set(HORIZONS if horizons is None else horizons)
    allowed_markets = None if markets is None else set(markets)
    cap = _money(capital)
    investable = _money(cap*(Decimal(100)-Decimal(str(cash_pct)))/Decimal(100))
    ceiling = min(investable,_money(cap*Decimal(str(max_position_pct))/Decimal(100)))
    fixed = _money(commission, ROUND_CEILING)
    rate = Decimal(str(spread_bps)) / Decimal(10000)
    def charge(value):
        return order_cost(value,fixed,commission_bps,spread_bps)
    rows, excluded, qualified = [], [], []
    seen = set()
    now = pd.Timestamp(now or pd.Timestamp.now(tz="UTC").date()).normalize()
    estimates = estimates or {}
    model_errors = model_errors or {}
    candidates=rank.loc[rank.Signal.eq("Kjøpskandidat")].to_dict("records")
    horizon_picks={}
    for r in candidates:
        s=r["Ticker"]; grade=risk.get(s,{}).get("grade",3)
        horizon_picks[s]=best_horizon(estimates.get(s,{}),selected_horizons,grade,risk_weight,min_probability)
    candidates.sort(key=lambda r: (-(horizon_picks[r["Ticker"]][0] if horizon_picks[r["Ticker"]] else -100),-r["Score"],r["Ticker"]))

    def reject(r, reason):
        excluded.append({"Ticker":r["Ticker"],"Navn":r["Navn"],"Årsak":reason})

    for r in candidates:
        s=r["Ticker"]
        if s in seen:
            continue
        seen.add(s)
        a=ASSETS.get(s)
        if not a or a[1] in ("Råvarer","Egendefinert") or (allowed_markets is not None and a[1] not in allowed_markets):
            reject(r,"Utenfor valgt handelbart univers"); continue
        d=risk.get(s,{})
        if d.get("basis")!="NOK" or not np.isfinite(d.get("q21",np.nan)):
            reject(r,"Mangler NOK-risiko"); continue
        grade=d.get("grade",4)
        if grade>max_risk:
            reject(r,"Over valgt risikonivå"); continue
        day=pd.Timestamp(r["Dato"]).normalize()
        if not 0<=(now-day).days<=7:
            reject(r,"Foreldet eller ugyldig kursdato"); continue
        choice=horizon_picks[s]
        if choice is None:
            reject(r,model_errors.get(s,"Ingen validert modell over valgt sannsynlighetsgrense/tidshorisont")); continue
        combined,horizon,model=choice
        price=_quote(s,day,prices,quotes)
        if price is None:
            reject(r,"Mangler aktuell rå sluttkurs eller valuta"); continue
        minimum=price+charge(price)
        if minimum>ceiling:
            reject(r,"Posisjonsgrensen dekker ikke én enhet med kostnader"); continue
        qualified.append(dict(r=r,s=s,a=a,d=d,grade=grade,day=day,combined=combined,
                              horizon=horizon,model=model,price=price,minimum=minimum))

    # Choose by rank, enforce sector counts, then allocate. If one unit is
    # unaffordable at its weighted allocation, advance to next candidate.
    removed=set()
    selected=[]
    budgets=[]
    sector_counts=Counter()
    while True:
        selected=[]
        sector_counts=Counter()
        for item in qualified:
            if item["s"] in removed or sector_counts[item["a"][3]]>=sectors_limit:
                continue
            if len(selected)>=max_positions:
                break
            selected.append(item)
            sector_counts[item["a"][3]]+=1
        budget=_money(investable*Decimal(len(selected))/Decimal(int(max_positions)))
        budgets=_weighted_budgets([item["combined"] for item in selected],budget,ceiling,weight_exponent)
        failed=[item for item,b in zip(selected,budgets) if item["minimum"]>b]
        if not failed:
            break
        for item in failed:
            removed.add(item["s"])
            reject(item["r"],"Tildelt vekt dekker ikke én enhet med kostnader")
    selected_ids={item["s"] for item in selected}
    for item in qualified:
        if item["s"] not in selected_ids and item["s"] not in removed:
            reason="Sektorgrense nådd" if sector_counts[item["a"][3]]>=sectors_limit else "Maks antall posisjoner nådd"
            reject(item["r"],reason)

    for item,budget in zip(selected,budgets):
        r,s,a,d,grade,day,combined,horizon,model,price=(item[k] for k in ("r","s","a","d","grade","day","combined","horizon","model","price"))
        units=int((budget-fixed)/(price*(1+rate))) if budget>fixed else 0
        while units>0:
            notional=units*price
            costs=charge(notional)
            total=notional+costs
            if total<=budget:
                break
            units-=1
        if units<=0:
            reject(r,"Tildelt vekt dekker ikke én enhet med kostnader"); continue
        reason=f"Modell for {HORIZON_DAYS[horizon]}d slo historisk basisrate i walk-forward; rangert etter sannsynlighet og risiko"
        rows.append({"Ticker":s,"Navn":a[0],"Marked":a[1],"Sektor":a[3],
                     "Handling":"Foreslått kjøp","Tidshorisont":horizon,"Begrunnelse":reason,
                     "Risiko":d["level"],"Risikograd":grade,"Score":float(r["Score"]),
                     "Oppside P":model["prob"],"Risikokorrigert rang":combined,
                     "Brier":model["brier"],"Brier referanse":model["baseline"],"Testobservasjoner":model["n"],
                     "Antall":units,"Referansekurs NOK":float(price),"Beløp NOK":float(notional),
                     "Kostnad NOK":float(costs),"Total NOK":float(total),
                     "Målbudsjett NOK":float(budget),"Målvekt":float(budget/cap),
                     "Vekt":float(notional/cap),"Stress horisont":model["stress"],
                     "Stress NOK":float(notional)*model["stress"],"Kursdato":str(day.date()),
                     "Risikoindikatorer":"; ".join(d.get("cautions",[])) or "Ingen ekstra målte varsler"})
    frame=pd.DataFrame(rows,columns=COLUMNS)
    invested=sum((_money(r["Beløp NOK"]) for r in rows),Decimal(0))
    costs=sum((_money(r["Kostnad NOK"]) for r in rows),Decimal(0))
    return {"trades":frame,"capital":float(cap),"invested":float(invested),
            "costs":float(costs),"cash":float(cap-invested-costs),
            "target_budget":float(sum(budgets,Decimal(0))),
            "excluded":pd.DataFrame(excluded,columns=["Ticker","Navn","Årsak"])}
