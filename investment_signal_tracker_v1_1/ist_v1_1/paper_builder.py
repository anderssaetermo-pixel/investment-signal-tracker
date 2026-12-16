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
        if risk.get('basis')!='NOK' or risk.get('grade') is None:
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
                     'Tidshorisont':'Til salgssignal','Regel':RULE,'Demo':bool(snap['demo'])})
    return pd.DataFrame(rows),pd.DataFrame(excluded),float(cash),len(candidates),float(budget)


def show_paper(snap,capital,markets,cfg):
    import streamlit as st
    from portfolio_tracking import render_proposal_save
    from research_ui import show_risk
    st.subheader("Trendbasert papirportefølje · Oslo Børs")
    st.warning("Eksperimentell sammenligning for en ny papirportefølje. Regelen har ligget bak kjøp og hold i Oslo-testen. Ingen modellgodkjenning eller automatisk handel.")
    if 'Oslo Børs' not in markets:
        st.info("Ta med Oslo Børs i skanningen og i byggerens markedsvalg.")
        return
    st.caption("Bruker kjøpssignalene fra Kjøp og salg uten eksisterende beholdning. De sterkest rangerte velges først. Hver plass får likt budsjett opp til vektgrensen. Ubrukte plasser blir kontanter. Resultatet for hele signaluniverset er ikke en test av denne begrensede porteføljen.")
    try:
        trades,excluded,cash,count,budget=paper(snap,capital,cfg,pd.Timestamp.now(tz='UTC').date())
    except ValueError as exc:
        st.warning(str(exc))
        return
    a,b,c,d=st.columns(4)
    a.metric("Tekniske kjøpssignaler",count)
    b.metric("Papirposisjoner",len(trades))
    c.metric("Ramme per plass",f"{budget:,.0f} kr")
    d.metric("Kontanter igjen",f"{cash:,.2f} kr")
    if trades.empty:
        st.info("Ingen tekniske kjøpssignaler." if not count else "Alle signaler ble utelatt. Se årsakene nedenfor.")
    else:
        st.dataframe(trades.drop(columns=['Demo','Regel','Tidshorisont']).style.format({'Vekt':'{:.1%}'}),hide_index=True)
        st.caption(f"Estimert kjøpskostnad {trades['Kostnad NOK'].sum():.2f} kr. Hele aksjer til siste sluttkurs. Faktisk neste handelspris kan avvike. Følg opp under Kjøp og salg.")
        show_risk(snap['prices'],trades)
        st.download_button("Eksporter papirforslag",trades.to_csv(index=False).encode('utf-8-sig'),"papirforslag.csv")
        render_proposal_save(trades,capital,snap['demo'])
    if not excluded.empty:
        with st.expander("Utelatte trendkandidater",expanded=trades.empty):
            st.dataframe(excluded,hide_index=True)
