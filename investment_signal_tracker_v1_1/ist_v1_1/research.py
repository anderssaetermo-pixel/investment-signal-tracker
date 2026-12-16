"""Point-in-time replay of builder targets on Oslo sessions, with a paper ledger."""
import hashlib
import io
import zipfile
from pathlib import Path
import numpy as np
import pandas as pd
import sklearn
from tracker import ASSETS, screen, stats, features
from risk_engine import enrich
from portfolio_builder import build_proposal, evaluate_candidates, order_cost

VERSION = "4.4"
BUILDER = "Porteføljebygger"
HOLD = "Kjøp og hold"
EQUAL = "Lik vekt"
MOM = "Momentum 126"
TREND = "Over SMA200"
INV = "Invers volatilitet"
CASH = "Kontanter"
TECH = "Teknisk rangering"
STRATEGIES = (BUILDER, HOLD, EQUAL, MOM, TECH, TREND, INV, CASH)


def decide(prices, quotes, symbols, day, capital, settings, audit, volumes=None):
    """Common scan → risk → forecast → target. Never pass a future row to a model."""
    history = prices.loc[:day]
    raw = quotes.loc[:day]
    vol = pd.DataFrame() if volumes is None else volumes.loc[:day]
    rank, errors = screen(history, symbols, now=day)
    if errors or rank.empty:
        raise ValueError(f"Ufullstendig skann {day.date()}: {', '.join(errors)}")
    rank, risk = enrich(history, vol, rank, raw)
    estimates, reasons = evaluate_candidates(rank, risk, history, audit=audit)
    return build_proposal(rank, risk, history, raw, capital=capital, now=day,
                          estimates=estimates, model_errors=reasons, **settings)


def cost(amount, cfg):
    return float(order_cost(amount, cfg['commission'], cfg['commission_bps'], cfg['spread_bps']))


def execute(book, targets, prices, cfg, day, log, name, decision):
    """Sell first. Quantities decided at t, reduced only if unaffordable at t+1."""
    cash, units = book
    for side in (-1, 1):
        for s in dict.fromkeys([*targets, *units]):
            qty = targets.get(s, 0)-units.get(s, 0)
            if side*qty <= 0:
                continue
            price = float(prices[s])
            if side < 0 and -qty*price <= cost(-qty*price,cfg):
                log.append([name,decision,day,s,0,price,0.,'Salg mindre enn gebyr'])
                continue
            if side > 0:
                qty = min(qty, int(cash/price))
                while qty and qty*price+cost(qty*price,cfg)>cash:
                    qty -= 1
                if not qty:
                    log.append([name,decision,day,s,0,price,0.,'Ikke dekning'])
                    continue
            fee = cost(abs(qty)*price,cfg)
            cash -= qty*price+fee
            units[s] = units.get(s,0)+qty
            log.append([name,decision,day,s,qty,price,fee,'Utført' if units[s]==targets.get(s,0) else 'Redusert'])
    return cash, units


def reference(name, history, quote, nav, cfg):
    if name==CASH:
        return {}
    last=history.iloc[-1]
    weights=pd.Series(1.,index=last.index)
    if name==MOM:
        momentum=last/history.iloc[-127]-1
        weights=weights.loc[momentum[momentum>0].nlargest(cfg['max_positions']).index]
    if name==TECH:
        score=pd.Series({s:features(history[s])['rank'].iloc[-1] for s in history})
        weights=weights.loc[score[score>0].nlargest(cfg['max_positions']).index]
    if name==TREND:
        weights=weights[last>history.tail(200).mean()]
    if name==INV:
        weights=1/history.tail(64).pct_change(fill_method=None).std().replace(0,np.nan)
        weights=weights.dropna()
    budgets=weights/weights.sum()*nav*(1-cfg['cash_pct']/100)
    out={}
    for s,budget in budgets.items():
        units=int(budget/quote[s])
        while units and units*quote[s]+cost(units*quote[s],cfg)>budget:
            units-=1
        out[s]=units
    return out


def replay(prices, quotes, symbols, capital, cfg, periods=12, step=21, progress=None, volumes=None):
    if not symbols or len(set(symbols))!=len(symbols) or any(ASSETS[s][1]!='Oslo Børs' for s in symbols):
        raise ValueError("Velg ulike Oslo-aksjer.")
    if step<1 or periods<1 or capital<=0:
        raise ValueError("Ugyldig simulering.")
    p=prices[symbols].dropna(how='all').sort_index()
    q=quotes.reindex(index=p.index,columns=symbols)
    if not p.index.is_unique or not np.isfinite(p).all().all() or not np.isfinite(q).all().all() or (q<=0).any().any() or (p<=0).any().any():
        raise ValueError("Mangler felles, positive Oslo-kurser. Velg færre aksjer med sammenhengende historikk.")
    start=len(p)-1-periods*step
    if start<800:
        raise ValueError("For kort historikk. Velg 5–10 år eller færre perioder.")
    if 'OSEBX.OL' in prices:
        missing=prices['OSEBX.OL'].dropna().loc[p.index[0]:p.index[-1]].index.difference(p.index)
        if len(missing):
            raise ValueError("Mangler Oslo-kurser på indeksdager. Kontroller handelskalender og datakilde.")
    # Dividend-equivalent cash per share inferred from adjusted vs. split-adjusted close.
    payouts=(q.shift()*p/p.shift()-q).iloc[start+1:]
    payouts=payouts.mask(payouts.abs()<.001,0.)
    if (payouts.abs()/q.loc[payouts.index]>.2).any().any():
        raise ValueError("Stort avvik i justeringsfaktor. Kontroller selskapshendelser.")
    books={name:(float(capital),{}) for name in STRATEGIES}
    ledger=[]; rows=[]; audits=[]; decisions=[]; pending={}
    for i in range(start,len(p)):
        day=p.index[i]; px=q.iloc[i]; row={}
        for name, (cash,units) in books.items():
            if i>start:
                cash+=sum(n*payouts.at[day,s] for s,n in units.items())
            if name in pending:
                cash,units=execute((cash,units),pending[name],px,cfg,day,ledger,name,p.index[i-1])
            books[name]=cash,units
            row[name]=cash+sum(n*px[s] for s,n in units.items())
        rows.append(row); pending={}
        if (i-start)%step or i==len(p)-1:
            continue
        audit=[]
        plan=decide(prices,quotes,symbols,day,row[BUILDER],cfg,audit,volumes)
        audits.extend([dict(Dato=str(day.date()),**item) for item in audit])
        pending[BUILDER]=dict(zip(plan['trades'].Ticker,plan['trades'].Antall))
        decisions.append(dict(Dato=str(day.date()),Mål=pending[BUILDER],
                              Utelatt=plan['excluded'].to_dict('records')))
        for name in STRATEGIES[1:]:
            if name!=HOLD or i==start:
                pending[name]=reference(name,p.iloc[:i+1],px,row[name],cfg)
        if progress:
            progress(((i-start)//step+1)/periods)
    curve=pd.DataFrame(rows,index=p.index[start:])
    if 'OSEBX.OL' in prices:
        idx=prices['OSEBX.OL'].reindex(curve.index)
        if idx.iloc[1]>0 and idx.iloc[-1]>0:
            curve['OSEBX (brutto)']=idx.ffill()/idx.iloc[1]*capital
            curve.iloc[:2,-1]=capital
    log=pd.DataFrame(ledger,columns=['Strategi','Beslutning','Utført dato','Ticker','Antall','Kurs','Kostnad','Status'])
    summary=[]
    for name, levels in curve.items():
        orders=log[log.Strategi==name]
        summary.append(dict(Strategi=name,Sluttverdi=levels.iloc[-1],Kostnader=orders.Kostnad.sum(),
                            Handler=int((orders.Antall!=0).sum()),**stats(levels.pct_change(fill_method=None))))
    digest=hashlib.sha256()
    for frame in (p,q,prices.filter(items=['OSEBX.OL']).reindex(p.index),
                  volumes.reindex(index=p.index,columns=symbols) if volumes is not None else pd.DataFrame()):
        digest.update(pd.util.hash_pandas_object(frame,index=True).values.tobytes())
    code=hashlib.sha256()
    for file in ['research.py','tracker.py','risk_engine.py','portfolio_builder.py','validation.py']:
        code.update(Path(__file__).with_name(file).read_bytes())
    manifest=dict(version=VERSION,code=code.hexdigest(),data=digest.hexdigest(),symbols=symbols,
                  start=str(curve.index[0].date()),end=str(curve.index[-1].date()),
                  periods=periods,step=step,capital=capital,settings=cfg,sklearn=sklearn.__version__,
                  pandas=pd.__version__,numpy=np.__version__,decisions=decisions,models=audits)
    return curve,pd.DataFrame(summary),log,manifest


def snapshot_archive(snap,symbols):
    """User-initiated export stays in memory, with no portfolio, account or credential data."""
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for key in ("prices","quotes","volumes"):
            if key in snap:
                frame=snap[key].filter(items=list(symbols)+["OSEBX.OL"])
                z.writestr(key+".csv",frame.to_csv(index_label="Date"))
    return buffer.getvalue()



def portfolio_risk(prices,weights):
    """NOK covariance, holding cash at zero risk. Contributions sum to portfolio volatility."""
    from sklearn.covariance import LedoitWolf
    from risk_engine import fx_factor
    data={}
    for symbol in weights:
        series=prices[symbol].dropna()
        data[symbol]=series*fx_factor(prices,symbol,series.index)
    returns=pd.DataFrame(data).dropna().pct_change(fill_method=None).dropna().tail(252)
    if len(returns)<100 or len(weights)<2:
        return None
    cov=LedoitWolf().fit(returns).covariance_*252
    w=np.array(list(weights.values()))
    vol=float(np.sqrt(w@cov@w))
    if vol<=0:
        return None
    return vol,returns.corr(),pd.Series(w*(cov@w)/vol,index=returns.columns,name='Risikobidrag')
