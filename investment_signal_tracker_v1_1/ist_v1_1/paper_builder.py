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
    order="Prioritet" if "Prioritet" in names else "Samlet"
    names=names[names.Signal.eq("Kjøpskandidat")].sort_values([order,"Ticker"],ascending=[False,True])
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


def show_paper(snap,capital,markets,cfg,rank=None,signal_area=None,details=None):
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
    if ranked and signal_area is not None:
        from decisions import show_decisions
        with signal_area:
            st.caption(f"Papirportefølje · {capital:,.0f} kr · maks {cfg['max_positions']} aksjer · {cfg['cash_pct']} % reserve")
            show_decisions(snap,rank,markets,cfg['max_risk'],(trades,excluded),details)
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


def rebalance_preview(snap,rank,capital,cfg,held,today):
    """Manual Oslo paper positions. Capital includes the positions already held."""
    from research import suppress_small_trades, cost
    names=[s for s in snap['symbols'] if s in ASSETS and ASSETS[s][1]=='Oslo Børs']
    data=rank.loc[rank.Ticker.isin(names)].set_index('Ticker')
    if not held or not set(held).issubset(names) or any(type(q) is not int or q<=0 for q in held.values()):
        raise ValueError("Velg Oslo-aksjer og positive, hele antall.")
    if not set(held).issubset(data.index) or set(held)&set(snap['unadjusted']):
        raise ValueError("Mangler justerte kurser for beholdningen. Ingen endringer beregnet.")
    day=pd.Timestamp(data.Dato.max())
    if not 1<=(pd.Timestamp(today)-day).days<=4:
        raise ValueError("Oppdater kursene før ny vurdering.")
    # No stale or unavailable quote can trigger a disposal.
    prices={}
    for symbol in held:
        price=_quote(symbol,day,snap['prices'],snap['quotes'])
        risk=snap['risk'].get(symbol,{})
        if (pd.Timestamp(data.at[symbol,'Dato'])!=day or price is None or
                risk.get('basis')!='NOK' or risk.get('grade') is None or
                not pd.notna(risk.get('turnover'))):
            raise ValueError(f"Ufullstendige data for {symbol}. Ingen endringer beregnet.")
        prices[symbol]=float(price)
    before=capital-sum(n*prices[s] for s,n in held.items())
    if before<0:
        raise ValueError("Investeringsbeløpet må inkludere verdien av alle aksjene du allerede eier.")
    latest=rank[rank.Dato.eq(str(day.date()))].copy()
    latest['Prioritet']=latest.Samlet+5*latest.Ticker.isin(held)
    target,excluded,*_=ranked_paper(snap,latest,['Oslo Børs'],capital,cfg,today)
    if not excluded.empty and excluded['Årsak'].str.contains("Utilstrekkelig|Mangler").loc[excluded.Ticker.isin(held)].any():
        raise ValueError("Manglende data for eksisterende posisjon. Ingen endringer beregnet.")
    if target.empty:
        raise ValueError("Ingen kvalifiserte målposisjoner. Vurder beholdningen manuelt.")
    prices.update(dict(zip(target.Ticker,target['Referansekurs NOK'])))
    raw=dict(zip(target.Ticker,target.Antall))
    plan=suppress_small_trades(raw,held,prices,capital,cfg)
    ending=before
    rows=[]
    for s in sorted(set(plan)|set(held)):
        old=held.get(s,0)
        qty=plan.get(s,0)
        change=qty-old
        value=prices[s]*change
        fee=cost(abs(value),cfg) if change else 0.
        if change<0 and -value<=fee:
            raise ValueError("Et salg er mindre enn kostnaden. Vurder beholdningen manuelt.")
        ending-=value+fee
        rows.append(dict(Ticker=s,Før=old,Mål=qty,Endring=change,
                         Handling="Øk" if change>0 else "Reduser" if change<0 else "Behold",
                         Kostnad=fee,Småhandel_unngått=qty!=raw.get(s,0)))
    if ending+1e-6<capital*cfg['cash_pct']/100:
        raise ValueError("Forslaget dekker ikke kontantreserve og kostnader. Ingen endringer beregnet.")
    return pd.DataFrame(rows).sort_values("Endring"),round(ending,2)


def show_rebalance(snap,rank,capital,cfg):
    import streamlit as st
    st.subheader("Juster en papirportefølje · Oslo Børs")
    st.caption("Oppgi total verdi inkludert kontanter som investeringsbeløp. Fyll inn alle posisjonene. "
               "Dette er en separat simulering i økten. Ingen lagring eller ordre.")
    symbols=[s for s in snap["symbols"] if s in ASSETS and ASSETS[s][1]=="Oslo Børs"]
    chosen=st.multiselect("Aksjer i papirporteføljen",symbols)
    if not chosen:
        return
    cols=st.columns(3)
    held={s:cols[i%3].number_input(f"Antall {s}",1,10000000,1,key="balance_"+s) for i,s in enumerate(chosen)}
    st.caption("Kvalifiserte aksjer du eier får fem poeng ekstra i rangeringen. Små endringer under 3 % av totalverdien kan utelates. "
               "Aksjer som faller ut kan få mål null. Nyhetspoeng inngår når de er aktive.")
    try:
        result,cash=rebalance_preview(snap,rank,capital,cfg,held,pd.Timestamp.now(tz='UTC').date())
    except ValueError as exc:
        st.info(str(exc))
        return
    st.dataframe(result,hide_index=True)
    st.caption(f"Kontanter etter foreslåtte endringer {cash:,.2f} kr · estimerte kostnader {result.Kostnad.sum():,.2f} kr. Siste sluttkurser er brukt.")
