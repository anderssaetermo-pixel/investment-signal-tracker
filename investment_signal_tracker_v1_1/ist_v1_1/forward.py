"""Local forward-test journal. Score forecasts independently of portfolio inclusion."""
import json
import math
import pandas as pd
from tracker import ASSETS, clean


def freeze(snapshot, audit, trades, settings, created):
    if snapshot['demo']:
        raise ValueError('Testdata kan ikke registreres.')
    rows=[]
    selected=set(zip(trades.Ticker,trades.Tidshorisont))
    for m in audit:
        s=m['Ticker']
        if ASSETS[s][1]!='Oslo Børs' or 'Forecast' not in m:
            continue
        rows.append(dict(symbol=s,h=m['Dager'],asof=m['AsOf'],p=m['Forecast'],
                         base=m['BaseRate'],passed=bool(m['Godkjent']),selected=(s,m['Tag']) in selected))
    return json.dumps(dict(schema='ist-forward-1',created=created,version='4.15.1',
                          universe=list(snapshot['symbols']),settings=settings,rows=rows),
                      ensure_ascii=False,allow_nan=False,sort_keys=True)


def score_file(raw,prices,unadjusted=()):
    if len(raw)>500000:
        raise ValueError
    doc=json.loads(raw)
    if not isinstance(doc,dict) or doc.get('schema')!='ist-forward-1':
        raise ValueError
    created=pd.Timestamp(doc['created'])
    if pd.isna(created) or created.tzinfo is None or created>pd.Timestamp.now(tz='UTC'):
        raise ValueError
    cutoff=created.tz_convert('UTC').tz_localize(None).normalize()
    if not isinstance(doc['rows'],list) or len(doc['rows'])>500:
        raise ValueError
    rows=[]; seen=set()
    for item in doc['rows']:
        s,h=item['symbol'],item['h']
        p,b=float(item['p']),float(item['base'])
        day=pd.Timestamp(item['asof'])
        if (s not in ASSETS or ASSETS[s][1]!='Oslo Børs' or type(h)!=int or h not in (5,21,63)
                or not 0<=p<=1 or not 0<=b<=1 or pd.isna(day) or day>=cutoff
                or (s,h) in seen or type(item['passed'])!=bool or type(item['selected'])!=bool):
            raise ValueError
        seen.add((s,h))
        row=dict(Ticker=s,Dager=h,Kursdato=str(day.date()),P=p,Basis=b,
                 Bestått=item['passed'],Valgt=item['selected'],Status='Mangler kursserie')
        rows.append(row)
        if s not in prices or s in unadjusted:
            continue
        series=clean(prices[s]).loc[day:]
        if series.empty or series.index[0]!=day:
            row.update(Status='Mangler startkurs')
            continue
        if len(series)<=h:
            row.update(Status='Venter')
            continue
        if series.index[h]<=cutoff:
            row.update(Status='For sent registrert')
            continue
        if 'OSEBX.OL' in prices and not prices['OSEBX.OL'].loc[day:series.index[h]].dropna().index.isin(series.index).all():
            row.update(Status='Hull i historikken')
            continue
        if (series.iloc[:h+1]<=0).any():
            row.update(Status='Ugyldig kurs')
            continue
        ret=float(series.iloc[h]/series.iloc[0]-1)
        if not math.isfinite(ret):
            raise ValueError
        y=int(ret>0)
        row.update(Status='Fullført',Sluttdato=str(series.index[h].date()),Utfall=y,
                   Avkastning=ret,Brier=(p-y)**2,Referanse=(b-y)**2,Gevinst=(b-y)**2-(p-y)**2)
    return pd.DataFrame(rows)


def factor_study(prices,symbols,h=21,reports=None,benchmark="OSEBX.OL"):
    """Compare fixed ranks against next-session forward returns; no optimization."""
    from tracker import features
    p=prices[symbols].dropna(how='all').sort_index()
    if len(symbols)<5 or len(p)<300 or p.isna().any().any():
        raise ValueError('Velg minst fem aksjer med sammenhengende felles kurser.')
    fs={s:features(p[s]) for s in symbols}
    ranks={k:pd.DataFrame({s:f[k] for s,f in fs.items()}) for k in ('rank','m126','vol')}
    ranks['vol']=-ranks['vol']
    future=p.shift(-h-1)/p.shift(-1)-1
    rows=[]
    days=p.index[252:-(h+1):h]
    factors={'rank':'Teknisk','m126':'Momentum','vol':'Lav volatilitet'}
    if reports is not None:
        from trials import asof_roe
        ranks['roe']=asof_roe(reports,days,symbols)
        factors['roe']='ROE'
    for day in days:
        regime='Ukjent'
        if benchmark in prices:
            idx=prices[benchmark].loc[:day].dropna().tail(200)
            if len(idx)==200 and idx.index[-1]==day:
                regime='Over SMA200' if idx.iloc[-1]>idx.mean() else 'Under SMA200'
        y=future.loc[day]
        for key,name in factors.items():
            x=ranks[key].reindex(index=[day]).iloc[0]
            if x.isna().any() or x.nunique()<2 or y.nunique()<2:
                continue
            picks=x.nlargest(max(1,len(symbols)//5)).index
            rows.append(dict(Dato=day,Faktor=name,Regime=regime,IC=x.rank().corr(y.rank()),
                             Differanse=y.loc[picks].mean()-y.mean()))
    return pd.DataFrame(rows)
