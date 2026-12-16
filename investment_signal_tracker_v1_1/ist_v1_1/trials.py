"""Exploratory studies only. No coupling to live allocations."""
import io
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from validation import diagnostics


def calibration_trial(obs,h):
    """Outer folds use only base predictions whose realized outcome predates the fold."""
    x=obs.reset_index(drop=True).copy()
    if not x.Dato.is_monotonic_increasing or x.Dato.duplicated().any():
        raise ValueError("Ugyldig rekkefølge.")
    p=x.P.to_numpy().clip(1e-6,1-1e-6)
    z=np.log(p/(1-p)).reshape(-1,1)
    x["Kalibrert"]=np.nan
    for start in range(252+h,len(x),63):
        train=x.Sluttdato<x.Dato.iloc[start]
        if train.sum()<252 or x.Utfall[train].nunique()<2:
            continue
        model=LogisticRegression(C=1.,max_iter=500).fit(z[train],x.Utfall[train])
        x.loc[start:start+62,"Kalibrert"]=model.predict_proba(z[start:start+63])[:,1]
    x=x.dropna(subset=["Kalibrert"]).copy()
    if len(x)<100:
        return pd.DataFrame(),x
    x['Halvveis']=(x.P+x.Basis)/2
    rows=[]
    for key in ['Basis','P','Halvveis','Kalibrert']:
        d=diagnostics(x[key],x.Utfall,x.Basis,h,x.Dato)
        rows.append(dict(Variant=key,Brier=((x[key]-x.Utfall)**2).mean(),BSS=d['skill'],
                         Logloss=d['logloss'],N=len(x),Nedre=d['interval'][0],Øvre=d['interval'][1]))
    return pd.DataFrame(rows),x


def read_reports(raw,symbols):
    """ROE in decimal form. Require publication date and original filing reference."""
    cols=['Ticker','PeriodEnd','Published','ROE','Source']
    data=pd.read_csv(io.BytesIO(raw),dtype=str)
    if list(data)!=cols or data.empty or len(data)>25000 or data.isna().any().any():
        raise ValueError
    if not data.Ticker.isin(symbols).all() or not data.Source.str.fullmatch(r'https://[^\s]+').all():
        raise ValueError
    for k in cols[1:3]:
        data[k]=pd.to_datetime(data[k],format='%Y-%m-%d',errors='raise')
    data['ROE']=pd.to_numeric(data.ROE,errors='raise')
    if (not np.isfinite(data.ROE).all() or data[['Published','PeriodEnd']].isna().any().any()
            or (data.Published<data.PeriodEnd).any() or data.duplicated(cols[:3]).any()):
        raise ValueError
    return data.sort_values(['PeriodEnd','Published'])


def asof_roe(data,days,symbols):
    # Reports become usable first on a subsequent exchange session.
    rows=[]
    for day in days:
        known=data[(data.Published<day)&(data.PeriodEnd>=day-pd.Timedelta(days=450))]
        rows.append(known.drop_duplicates('Ticker',keep='last').set_index('Ticker').ROE.reindex(symbols))
    return pd.DataFrame(rows,index=days,columns=symbols)
