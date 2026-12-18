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

VERSION = "5.4.1"
BUILDER = "Modell med usikkerhetsfilter"
RANKED = "Rangert uten nyheter"
BUFFER = "Lavere handelsaktivitet"
SLOW = "Hver tredje periode"
FILLED = "Fordel ledige plasser"
MOM63 = "Momentum 63"
HOLD = "Kjøp og hold"
EQUAL = "Lik vekt"
MOM = "Momentum 126"
TREND = "Over SMA200"
INV = "Invers volatilitet"
CASH = "Kontanter"
TECH = "Teknisk rangering"
MINVAR = "Minste varians"
ERC = "Lik risiko"
STRATEGIES = (BUILDER, HOLD, EQUAL, MOM, TECH, TREND, INV, MINVAR, ERC, CASH)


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


def ranked_inputs(prices,quotes,symbols,day,volumes):
    from news_assessment import assess
    history=prices.loc[:day]
    raw=quotes.loc[:day]
    rank,errors=screen(history,symbols,now=day)
    if errors or rank.empty or volumes is None:
        raise ValueError("Mangler historiske kurs- eller volumdata.")
    rank,risk=enrich(history,volumes.loc[:day],rank,raw)
    rank,_=assess(rank,{},limit=0)
    snap=dict(prices=history,quotes=raw,unadjusted=[],demo=False,risk=risk)
    return snap,rank


def ranked_targets(prices,quotes,symbols,day,capital,cfg,volumes,inputs=None,held=None,fill=False):
    from paper_builder import ranked_paper
    snap,rank=inputs if inputs is not None else ranked_inputs(prices,quotes,symbols,day,volumes)
    settings={"sectors_limit":2,"max_position_pct":30,**cfg}
    if held:
        # A retention bonus changes priority only, never eligibility.
        rank=rank.assign(Prioritet=rank.Samlet+5*rank.Ticker.isin(held))

    trades,excluded,*_=ranked_paper(snap,rank,["Oslo Børs"],capital,settings,day+pd.Timedelta(days=1))
    if fill and 0<len(trades)<settings["max_positions"]:
        settings["max_positions"]=len(trades)
        chosen=rank[rank.Ticker.isin(trades.Ticker)]
        trades,excluded,*_=ranked_paper(snap,chosen,["Oslo Børs"],capital,settings,day+pd.Timedelta(days=1))
    return dict(trades=trades.reindex(columns=["Ticker","Antall"]),excluded=excluded)


def suppress_small_trades(targets,held,prices,nav,cfg):
    """Keep only small size deviations. Never delay a full exit or violate target caps."""
    adjusted=dict(targets)
    ceiling=nav*cfg.get("max_position_pct",30)/100
    available=nav*(1-cfg["cash_pct"]/100)
    def committed(s,n):
        value=n*prices[s]
        return value+cost(value,cfg)
    total=sum(committed(s,n) for s,n in targets.items())
    for s,n in sorted(targets.items(),key=lambda item:item[1]<=held.get(item[0],0)):
        old=held.get(s,0)
        if old<=0 or n<=0 or abs(old-n)*prices[s]>=.03*nav:
            continue
        retained=committed(s,old)
        trial=total+retained-committed(s,n)
        if retained<=ceiling and trial<=available:
            adjusted[s]=old
            total=trial
    return adjusted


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


def risk_weights(history, name):
    """Long-only reference portfolios, estimated from the last 252 returns."""
    from scipy.optimize import minimize
    from sklearn.covariance import LedoitWolf
    r=history.tail(253).pct_change(fill_method=None).dropna()
    if len(r)<100:
        raise ValueError("For kort historikk for risikovekter.")
    cov=LedoitWolf().fit(r).covariance_
    n=len(r.columns)
    scale=np.trace(cov)/n
    if scale<=0:
        return pd.Series(1/n,index=r.columns)
    c=cov/scale+np.eye(n)*1e-6
    if name==MINVAR:
        result=minimize(lambda w:.5*w@c@w,np.ones(n)/n,jac=lambda w:c@w,
                        bounds=[(0.,1.)]*n,constraints={"type":"eq","fun":lambda w:w.sum()-1},
                        method="SLSQP",options={"ftol":1e-11})
    else:
        result=minimize(lambda w:.5*w@c@w-np.log(w).sum(),np.ones(n),
                        jac=lambda w:c@w-1/w,bounds=[(1e-8,None)]*n,
                        method="L-BFGS-B",options={"ftol":1e-12})
    if not result.success or not np.isfinite(result.x).all():
        raise ValueError("Risikoberegningen konvergerte ikke.")
    return pd.Series(result.x/result.x.sum(),index=r.columns)


def global_index(prices, dates):
    if not {'VT','USDNOK=X'}<=set(prices) or 'VT' in prices.attrs.get('unadjusted',[]):
        return None
    pair=prices[['VT','USDNOK=X']].sort_index()
    aligned=pd.concat([pair[s].dropna().reindex(dates,method='ffill',tolerance=pd.Timedelta(days=4))
                       for s in pair],axis=1)
    if not np.isfinite(aligned).all().all() or (aligned<=0).any().any():
        return None
    return aligned.prod(axis=1)


def reference(name, history, quote, nav, cfg):
    if name==CASH:
        return {}
    last=history.iloc[-1]
    weights=pd.Series(1.,index=last.index)
    if name in (MOM,MOM63):
        momentum=last/history.iloc[-127 if name==MOM else -64]-1
        weights=weights.loc[momentum[momentum>0].nlargest(cfg['max_positions']).index]
    if name==TECH:
        score=pd.Series({s:features(history[s])['rank'].iloc[-1] for s in history})
        weights=weights.loc[score[score>0].nlargest(cfg['max_positions']).index]
    if name==TREND:
        weights=weights[last>history.tail(200).mean()]
    if name==INV:
        weights=1/history.tail(64).pct_change(fill_method=None).std().replace(0,np.nan)
        weights=weights.dropna()
    if name in (MINVAR,ERC):
        weights=risk_weights(history,name)
    budgets=weights/weights.sum()*nav*(1-cfg['cash_pct']/100)
    out={}
    for s,budget in budgets.items():
        units=int(budget/quote[s])
        while units and units*quote[s]+cost(units*quote[s],cfg)>budget:
            units-=1
        out[s]=units
    return out


def comparable_oslo(prices,quotes,symbols,span,unadjusted=()):
    """Explicit complete-case sensitivity sample. Selection uses the whole test window."""
    panel=prices.reindex(columns=symbols).dropna(how="all").sort_index()
    if span<1 or len(panel)<span+261:
        raise ValueError("Velg lengre historikk eller færre perioder.")
    panel=panel.tail(span+261)
    raw=quotes.reindex(index=panel.index,columns=symbols)
    changes=(raw.shift()*panel/panel.shift()/raw-1).tail(span)
    excluded={}
    for s in symbols:
        if s in unadjusted:
            excluded[s]="Ujustert serie"
        elif not (np.isfinite(panel[s]) & np.isfinite(raw[s]) & (raw[s]>0) & (panel[s]>0)).all():
            excluded[s]="Mangler sammenhengende kurser"
        elif changes[s].abs().max()>.20:
            excluded[s]="Justeringsavvik over 20 %"
    return prices.loc[panel.index[0]:panel.index[-1]],[s for s in symbols if s not in excluded],excluded


def replay(prices, quotes, symbols, capital, cfg, periods=12, step=21, progress=None, volumes=None, annual_cash=0., ranked=False, compare_weights=False):
    from position_weights import MODES
    if compare_weights and not ranked:
        raise ValueError("Vekttest krever rangering.")
    if not 0<=annual_cash<=.5:
        raise ValueError("Ugyldig kontantrente.")
    if not symbols or len(set(symbols))!=len(symbols) or any(ASSETS[s][1]!='Oslo Børs' for s in symbols):
        raise ValueError("Velg ulike Oslo-aksjer.")
    if step<1 or periods<1 or capital<=0:
        raise ValueError("Ugyldig simulering.")
    p=prices[symbols].dropna(how='all').sort_index()
    q=quotes.reindex(index=p.index,columns=symbols)
    if not p.index.is_unique or not np.isfinite(p).all().all() or not np.isfinite(q).all().all() or (q<=0).any().any() or (p<=0).any().any():
        raise ValueError("Mangler felles, positive Oslo-kurser. Velg færre aksjer med sammenhengende historikk.")
    start=len(p)-1-periods*step
    if start<(260 if ranked else 800):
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
    primary=RANKED if ranked else BUILDER
    variants=(BUFFER,SLOW,FILLED,MOM63) if ranked else ()
    references=STRATEGIES[1:]
    if compare_weights:
        primary=MODES["equal"]
        variants=(MODES["risk"],MODES["tilt"],BUFFER)
        references=(HOLD,CASH)
    books={name:(float(capital),{}) for name in (primary,*variants,*references)}
    cash_path={name:[] for name in books}
    ledger=[]; rows=[]; audits=[]; decisions=[]; pending={}
    for i in range(start,len(p)):
        day=p.index[i]; px=q.iloc[i]; row={}
        for name, (cash,units) in books.items():
            if i>start:
                cash*=(1+annual_cash)**((day-p.index[i-1]).days/365)
                cash+=sum(n*payouts.at[day,s] for s,n in units.items())
            if name in pending:
                cash,units=execute((cash,units),pending[name],px,cfg,day,ledger,name,p.index[i-1])
            books[name]=cash,units
            row[name]=cash+sum(n*px[s] for s,n in units.items())
            if i>start:
                cash_path[name].append(cash/row[name])
        rows.append(row); pending={}
        if (i-start)%step or i==len(p)-1:
            continue
        audit=[]
        inputs=ranked_inputs(prices,quotes,symbols,day,volumes) if ranked else None
        plan=(ranked_targets(prices,quotes,symbols,day,row[primary],cfg,volumes,inputs) if ranked
              else decide(prices,quotes,symbols,day,row[primary],cfg,audit,volumes))
        audits.extend([dict(Dato=str(day.date()),**item) for item in audit])
        pending[primary]=dict(zip(plan['trades'].Ticker,plan['trades'].Antall))
        decisions.append(dict(Dato=str(day.date()),Mål=pending[primary],
                              Utelatt=plan['excluded'].to_dict('records')))
        if compare_weights:
            for mode in ("risk","tilt"):
                variant=MODES[mode]
                trades=ranked_targets(prices,quotes,symbols,day,row[variant],dict(cfg,weighting=mode),volumes,inputs)["trades"]
                pending[variant]=dict(zip(trades.Ticker,trades.Antall))
            held={s:n for s,n in books[BUFFER][1].items() if n>0}
            trades=ranked_targets(prices,quotes,symbols,day,row[BUFFER],dict(cfg,weighting="risk"),
                                  volumes,inputs,held=held)["trades"]
            pending[BUFFER]=suppress_small_trades(dict(zip(trades.Ticker,trades.Antall)),held,px,row[BUFFER],cfg)
            decisions[-1]["Varianter"]={v:pending[v] for v in variants}
        elif ranked:
            held={s:n for s,n in books[BUFFER][1].items() if n>0}
            for variant in (BUFFER,SLOW,FILLED):
                if variant==SLOW and (i-start)%(3*step):
                    continue
                trades=ranked_targets(prices,quotes,symbols,day,row[variant],cfg,volumes,inputs,
                                      held=held if variant==BUFFER else None,fill=variant==FILLED)["trades"]
                target=dict(zip(trades.Ticker,trades.Antall))
                if variant==BUFFER:
                    target=suppress_small_trades(target,held,px,row[variant],cfg)
                pending[variant]=target
            pending[MOM63]=reference(MOM63,p.iloc[:i+1],px,row[MOM63],cfg)
            decisions[-1]["Varianter"]={v:pending[v] for v in variants if v in pending}
        for name in references:
            if name!=HOLD or i==start:
                pending[name]=reference(name,p.iloc[:i+1],px,row[name],cfg)
        if progress:
            progress(((i-start)//step+1)/periods)
    curve=pd.DataFrame(rows,index=p.index[start:])
    index_return=None
    if 'OSEBX.OL' in prices:
        idx=prices['OSEBX.OL'].reindex(curve.index)
        endpoints=idx.iloc[[1,-1]]
        if np.isfinite(endpoints).all() and (endpoints>0).all():
            index_return=float(endpoints.iloc[1]/endpoints.iloc[0]-1)
        if np.isfinite(idx).all() and (idx>0).all():
            curve['OSEBX (brutto)']=idx/idx.iloc[1]*capital
            curve.iloc[:2,-1]=capital
    global_nok=global_index(prices,curve.index)
    if global_nok is not None:
        curve['VT i NOK (brutto)']=global_nok/global_nok.iloc[1]*capital
        curve.iloc[:2,-1]=capital
    log=pd.DataFrame(ledger,columns=['Strategi','Beslutning','Utført dato','Ticker','Antall','Kurs','Kostnad','Status'])
    summary=[]
    for name, levels in curve.items():
        orders=log[log.Strategi==name]
        fees=orders.Kostnad.sum() if name in books else np.nan
        traded=(orders.Antall.abs()*orders.Kurs).sum()
        extra=sum(o.Kostnad*(1+annual_cash)**((curve.index[-1]-o[2]).days/365)
                  for o in orders.itertuples(index=False))
        excess=levels.pct_change(fill_method=None)-curve[CASH].pct_change(fill_method=None)
        ratio=excess.mean()/excess.std()*np.sqrt(252) if excess.std()>1e-10 else np.nan
        summary.append(dict(Strategi=name,Sluttverdi=levels.iloc[-1],Kostnader=fees,
                            **{"Snitt kontanter":float(np.mean(cash_path[name])) if name in books else np.nan,
                               "Ved doble kostnader":levels.iloc[-1]-extra if name in books else np.nan,
                               "Handlet / snittkapital":traded/levels.mean() if name in books else np.nan,
                               "Sharpe mot kontanter":ratio},
                            Handler=int((orders.Antall!=0).sum()),**stats(levels.pct_change(fill_method=None))))
    # Calendar-time descriptive split. Same strategy and trading book across the boundary.
    middle=(len(curve)-1)//2
    if middle>0:
        for item in summary:
            levels=curve[item["Strategi"]]
            item["Første halvdel"]=levels.iloc[middle]/levels.iloc[0]-1
            item["Siste halvdel"]=levels.iloc[-1]/levels.iloc[middle]-1
    digest=hashlib.sha256()
    for frame in (p,q,prices.filter(items=['OSEBX.OL','VT','USDNOK=X']),
                  volumes.reindex(index=p.index,columns=symbols) if volumes is not None else pd.DataFrame()):
        digest.update(pd.util.hash_pandas_object(frame,index=True).values.tobytes())
    code=hashlib.sha256()
    for file in ['research.py','tracker.py','risk_engine.py','portfolio_builder.py','validation.py','paper_builder.py','position_weights.py','news_assessment.py']:
        code.update(Path(__file__).with_name(file).read_bytes())
    manifest=dict(version=VERSION,compare_weights=compare_weights,strategy=primary,index_return=index_return,entry=str(curve.index[1].date()),code=code.hexdigest(),data=digest.hexdigest(),symbols=symbols,
                  start=str(curve.index[0].date()),end=str(curve.index[-1].date()),
                  periods=periods,step=step,capital=capital,settings=cfg,annual_cash=annual_cash,sklearn=sklearn.__version__,
                  pandas=pd.__version__,numpy=np.__version__,decisions=decisions,models=audits)
    return curve,pd.DataFrame(summary),log,manifest


def snapshot_archive(snap,symbols):
    """User-initiated export stays in memory, with no portfolio, account or credential data."""
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for key in ("prices","quotes","volumes"):
            if key in snap:
                frame=snap[key].filter(items=list(symbols)+["OSEBX.OL","VT","USDNOK=X"])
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
