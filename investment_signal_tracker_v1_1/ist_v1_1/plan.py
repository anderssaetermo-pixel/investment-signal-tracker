"""Decision support for a new, simulated portfolio. No account or order access."""
from decimal import Decimal
import pandas as pd
from paper_builder import ranked_paper
from relative import candidate_costs
from tracker import ASSETS
from issuer import exclusions


def evaluate(f,fee_pp):
    """Local forecast vs local benchmark, at unchanged FX and equal exit notional."""
    if not f or fee_pp is None:
        return None,None
    return f["ret"]*100-fee_pp,f["excess"]*100-fee_pp


def propose(snap,rank,capital,markets,cfg,today,estimates,h,strict=False,omit=(),margin_pp=0.):
    if not 0<=margin_pp<=5:
        raise ValueError("Velg en sikkerhetsmargin fra 0 til 5 prosentpoeng.")
    omit=exclusions(omit)
    pool=rank[rank.Marked.isin(markets)&rank.Ticker.isin(ASSETS)&rank.Signal.eq("Kjøpskandidat")].copy()
    selection=dict(cfg,weighting="equal")
    initial=ranked_paper(snap,rank,markets,capital,selection,today)
    costs=candidate_costs(initial[0],cfg,snap,pool,initial[4])
    blocked={}
    for symbol in pool.Ticker:
        f=estimates.get(symbol,{}).get("windows",{}).get(h)
        net,edge=evaluate(f,costs.get(symbol))
        if symbol in omit:
            blocked[symbol]="Valgt bort"
        elif strict and symbol in costs:
            if net is None:
                blocked[symbol]="Mangler prognose for perioden"
            elif net<=0:
                blocked[symbol]="Estimat dekker ikke kostnadene"
            elif edge<=0:
                blocked[symbol]="Ingen estimert meravkastning etter kostnader"
            elif not (net>margin_pp and edge>margin_pp):
                blocked[symbol]="Under eller lik sikkerhetsmarginen"
    trades,excluded,cash,count,budget=initial
    if blocked:
        eligible=pool[~pool.Ticker.isin(blocked)]
        trades,excluded,cash,_,budget=ranked_paper(snap,eligible,markets,capital,selection,today)
        excluded=pd.concat([excluded,pd.DataFrame(list(blocked.items()),columns=["Ticker","Årsak"])],ignore_index=True)
    from position_weights import size
    def passes(symbol,fee_pp):
        f=estimates.get(symbol,{}).get("windows",{}).get(h)
        net,edge=evaluate(f,fee_pp)
        return net is not None and net>margin_pp and edge>margin_pp
    trades,cash=size(snap["prices"],trades,capital,cfg,budget,passes if strict else None)
    rows=[]
    for row in trades.to_dict("records"):
        s=row["Ticker"]
        info=estimates.get(s,{})
        f=info.get("windows",{}).get(h)
        amount=row["Beløp NOK"]
        fee=2*row["Kostnad NOK"]
        net,edge=evaluate(f,fee*100/amount)
        rows.append(dict(row,roundtrip=fee,hurdle=fee*100/amount,net=net,edge=edge,
                         forecast=f,benchmark=info.get("benchmark")))
    invested=sum(r["Beløp NOK"] for r in rows)
    fees=sum(r["Kostnad NOK"] for r in rows)
    if abs(cash+invested+fees-capital)>.005 or cash<0:
        raise ValueError("Beløp og kostnader stemmer ikke med budsjettet.")
    return dict(rows=rows,trades=trades,excluded=excluded,cash=cash,count=count,budget=budget,
                invested=invested,fees=fees,drag=200*fees/invested if invested else None)


def scenarios(plan):
    """Hypothetical exit of all positions at a common NOK price shock."""
    from portfolio_builder import order_cost
    cfg=plan["cfg"]
    for change in (-10,0,10):
        gain=-Decimal(str(round(plan["fees"],2)))
        for row in plan["rows"]:
            value=Decimal(str(row["Beløp NOK"]))
            move=value*change/100
            gain+=move-order_cost(value+move,cfg["commission"],cfg["commission_bps"],cfg["spread_bps"])
        yield change,float(gain)


def diagnostics(rows,extra_pp=.25):
    """Sensitivity to an extra round-trip friction, not a confidence interval."""
    from collections import Counter
    amounts=Counter()
    for row in rows:
        amounts[row["Sektor"]]+=row["Beløp NOK"]
    largest,total=amounts.most_common(1)[0]
    margins=[min(r["net"],r["edge"]) for r in rows if r["net"] is not None and r["edge"] is not None]
    return dict(positive=sum(m>0 for m in margins),robust=sum(m>extra_pp for m in margins),
                supported=sum(bool(r["forecast"] and r["forecast"]["supported"]) for r in rows),
                missing=len(rows)-len(margins),sector=largest,share=total/sum(amounts.values()))
