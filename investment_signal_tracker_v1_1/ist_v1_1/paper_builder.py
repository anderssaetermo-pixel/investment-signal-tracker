"""Independent, explicit paper allocation from RS63. No probability estimates."""
from collections import Counter
from decimal import Decimal
import pandas as pd
from portfolio_builder import _quote, _money, order_cost, HORIZON_DAYS
from trade_signals import universe, calculate, board, RULE
from tracker import ASSETS


def explain(rank,markets,horizons,audit):
    selected=rank.loc[rank.Marked.isin(markets)&rank.Signal.eq("Kjøpskandidat"),"Ticker"]
    names=set(selected)
    days={HORIZON_DAYS[h] for h in horizons}
    rows=[m for m in audit if m["Ticker"] in names and m["Dager"] in days]
    passed={m["Ticker"] for m in rows if m["Godkjent"]}
    counts=Counter(m["Årsak"] if "Årsak" in m else ("Godkjent" if m["Godkjent"] else "Ikke godkjent") for m in rows)
    return len(names),len(rows),len(passed),counts


def paper(snap,capital,cfg,today):
    names=universe(snap['symbols'],'Oslo Børs')
    p=snap['prices']
    model=calculate(p,names,snap['unadjusted'],'OSEBX.OL')
    signals=board(model,[],today)
    candidates=signals[signals.Signal.eq('Kjøp')].sort_values(['Rang','Ticker'])
    return allocate(snap,capital,cfg,candidates)


def ranked_paper(snap,rank,markets,capital,cfg,today):
    """Cross-market paper screen. Scores never substitute for an approved forecast."""
    allowed=set(markets)-{"Råvarer","Egendefinert"}
    names=rank.loc[rank.Marked.isin(allowed) & rank.Ticker.isin(ASSETS)].copy()
    names=names.drop_duplicates("Ticker")
    names=names[names.Signal.eq("Kjøpskandidat")].sort_values(["Samlet","Ticker"],ascending=[False,True])
    names["Rang"]=range(1,len(names)+1)
    names["Kursdato"]=names.Dato
    return allocate(snap,capital,cfg,names,today)


def correlation_reason(prices,symbol,selected,limit,day):
    """Compare synchronous NOK returns only, with no forward fill of stock prices."""
    from risk_engine import fx_factor
    if not selected:
        return None
    for other in selected:
        pair=prices.loc[:day,[symbol,other]].dropna(how="all").tail(127).copy()
        for s in (symbol,other):
            factor=fx_factor(prices,s,pair.index)
            if factor is None:
                return "Mangler valutagrunnlag for korrelasjon"
            pair[s]*=factor
        ret=pair.pct_change(fill_method=None).dropna()
        rho=ret[symbol].corr(ret[other]) if len(ret)>=100 and (ret.std()>0).all() else None
        if pd.isna(rho):
            return f"Utilstrekkelig korrelasjonsgrunnlag mot {other}"
        if rho>limit:
            return f"Korrelasjon {rho:.2f} mot {other} overstiger {limit:.2f}"
    return None


def allocate(snap,capital,cfg,candidates,today=None):
    ranked=today is not None
    p=snap["prices"]
    cap=_money(capital)
    k=cfg['max_positions']
    budget=_money(min(cap*Decimal(100-cfg['cash_pct'])/100/k,cap*Decimal(cfg['max_position_pct'])/100))
    def fee(value):
        return order_cost(value,cfg['commission'],cfg['commission_bps'],cfg['spread_bps'])
    rows=[]; excluded=[]; sectors=Counter(); cash=cap
    for r in candidates.itertuples():
        s=r.Ticker
        sector=ASSETS[s][3]
        risk=snap['risk'].get(s,{})
        price=_quote(s,pd.Timestamp(r.Kursdato),p,snap['quotes'])
        reason=None
        if ranked and s in snap["unadjusted"]:
            reason="Mangler justert kurshistorikk"
        elif ranked and not 1<=(pd.Timestamp(today)-pd.Timestamp(r.Kursdato)).days<=4:
            reason="Foreldet eller uavsluttet kursdag"
        elif ranked and not 10<=r.Samlet<=100:
            reason="Samlet vurdering under 10 poeng"
        elif ranked and (risk.get("turnover") is None or not risk["turnover"]>=1_000_000):
            reason="Omsetning under 1 mill. NOK eller mangler volum"
        elif risk.get('basis')!='NOK' or risk.get('grade') is None:
            reason="Mangler NOK-risiko"
        elif risk['grade']>cfg['max_risk']:
            reason="Over risikogrensen"
        elif price is None:
            reason="Mangler sluttkurs på signaldato"
        elif price+fee(price)>budget:
            reason="For lite per posisjon inklusive gebyr"
        elif sectors[sector]>=cfg['sectors_limit']:
            reason="Sektorgrense"
        elif len(rows)>=k:
            reason="Maks antall posisjoner"
        elif ranked and cfg.get("correlation_limit") is not None:
            reason=correlation_reason(p,s,[x["Ticker"] for x in rows],cfg["correlation_limit"],pd.Timestamp(r.Kursdato))
        if reason:
            excluded.append({'Ticker':s,'Årsak':reason})
            continue
        low,high=1,int(budget/price)
        while low<high:
            mid=(low+high+1)//2
            if mid*price+fee(mid*price)<=budget:
                low=mid
            else:
                high=mid-1
        value=low*price
        cost=fee(value)
        cash-=value+cost
        sectors[sector]+=1
        rows.append({'Ticker':s,'Navn':r.Navn,'Rang':r.Rang,'Sektor':sector,'Risiko':risk['level'],
                     'Antall':low,'Referansekurs NOK':float(price),'Beløp NOK':float(value),
                     'Kostnad NOK':float(cost),'Vekt':float(value/cap),'Kursdato':r.Kursdato,
                     'Tidshorisont':'Ny vurdering etter 5 handelsdager' if ranked else 'Til salgssignal',
                     'Regel':'Rangering-v1' if ranked else RULE,'Demo':bool(snap['demo'])})
        if ranked:
            rows[-1].update(Samlet=r.Samlet,Teknisk=r.Teknisk,Nyhetspoeng=r.Nyhetspoeng,Nyhetsbilde=r.Nyhetsbilde)
    return pd.DataFrame(rows),pd.DataFrame(excluded),float(cash),len(candidates),float(budget)


def show_paper(snap,capital,markets,cfg,rank=None):
    import streamlit as st
    from portfolio_tracking import render_proposal_save
    from research_ui import show_risk
    ranked=rank is not None
    if ranked:
        st.subheader("Rangert papirforslag")
        st.caption("Tekniske kjøpskandidater med minst 10 samlede poeng og målt medianomsetning på minst 1 mill. NOK. "
                   "Høyest samlet poengsum velges først. Ledige plasser forblir kontanter. Ingen modellgodkjenning eller ordre.")
        if not markets:
            st.info("Velg minst ett aksjemarked eller ETF.")
            return
    else:
        st.subheader("Trendbasert papirportefølje · Oslo Børs")
        st.warning("Trendregelen har ligget bak kjøp og hold i Oslo-testen. Ingen modellgodkjenning eller automatisk handel.")
        if 'Oslo Børs' not in markets:
            st.info("Ta med Oslo Børs i skanningen og i byggerens markedsvalg.")
            return
    try:
        today=pd.Timestamp.now(tz='UTC').date()
        trades,excluded,cash,count,budget=(ranked_paper(snap,rank,markets,capital,cfg,today) if ranked
                                           else paper(snap,capital,cfg,today))
    except ValueError as exc:
        st.warning(str(exc))
        return
    a,b,c,d=st.columns(4)
    a.metric("Tekniske kjøpssignaler",count)
    b.metric("Papirposisjoner",len(trades))
    c.metric("Ramme per plass",f"{budget:,.0f} kr")
    d.metric("Kontanter igjen",f"{cash:,.2f} kr")
    if trades.empty:
        if not count:
            st.info("Ingen tekniske kjøpssignaler i valgt marked.")
        else:
            st.info("Ingen posisjoner. " + " · ".join(f"{reason} ({n})" for reason,n in excluded["Årsak"].value_counts().items()))
    else:
        if ranked:
            st.caption("Prøveforslag basert på poeng, uten dokumentert meravkastning. Vurder på nytt etter fem handelsdager.")
        dates=trades["Kursdato"].value_counts()
        st.write("**Kursdato per forslag**  " + " · ".join(f"{day} ({n} stk.)" for day,n in dates.items()))
        table=trades.drop(columns=["Demo","Regel","Tidshorisont"])
        if ranked:
            cols=["Ticker","Navn","Antall","Referansekurs NOK","Beløp NOK","Vekt","Kursdato","Samlet","Nyhetspoeng"]
            table=table[cols+[c for c in table if c not in cols]].round({"Samlet":2,"Teknisk":2,"Nyhetspoeng":2})
        st.dataframe(table,hide_index=True,column_config={"Vekt":st.column_config.NumberColumn(format="percent")})
        if ranked:
            with st.expander("Hvorfor akkurat disse?"):
                for t in trades.itertuples():
                    st.write(f"**{t.Navn}** · {t.Teknisk:.2f} tekniske poeng · {t.Nyhetspoeng:+.2f} nyhetspoeng · risiko {t.Risiko.lower()}")
        st.caption(f"Estimert kjøpskostnad {trades['Kostnad NOK'].sum():.2f} kr. Hele aksjer til siste sluttkurs. Faktisk neste handelspris kan avvike. Følg opp under Kjøp og salg.")
        show_risk(snap['prices'],trades)
        st.download_button("Eksporter papirforslag",trades.to_csv(index=False).encode('utf-8-sig'),"papirforslag.csv")
        render_proposal_save(trades,capital,snap['demo'])
    if not excluded.empty:
        with st.expander("Utelatte kandidater",expanded=trades.empty):
            st.dataframe(excluded,hide_index=True)
