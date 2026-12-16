"""Fixed local-market trend rule. Research signals only, no order routing."""
import numpy as np
import pandas as pd
from tracker import ASSETS

GROUPS={"Oslo Børs":("Oslo Børs",".OL"),"USA":("USA",""),
        "London":("Europa",".L"),"Tokyo":("Asia",".T")}
RULE="RS63-SMA200-v1"

def universe(symbols,group):
    region,end=GROUPS[group]
    return [s for s in dict.fromkeys(symbols) if s in ASSETS and ASSETS[s][1]==region and s.endswith(end)]


def calculate(prices,symbols,unadjusted=(),calendar=None):
    if len(symbols)<5 or len(set(symbols))!=len(symbols):
        raise ValueError("Minst fem ulike aksjer kreves.")
    x=prices.reindex(columns=symbols).sort_index().astype(float)
    if x.index.has_duplicates:
        raise ValueError("Duplikate kursdatoer.")
    x=x.where(np.isfinite(x)&(x>0))
    x.loc[:,x.columns.isin(unadjusted)]=np.nan
    idx=x.dropna(how="all").index
    if calendar is not None and calendar in prices:
        idx=idx.union(prices[calendar].dropna().index).sort_values()
    x=x.reindex(idx)
    if len(x)<201:
        raise ValueError("Trenger minst 201 handelsdager.")
    ma=x.rolling(200).mean()
    mom=x/x.shift(63)-1
    valid=ma.notna()
    n=valid.sum(axis=1)
    coverage=n>=max(5,int(np.ceil(.6*len(symbols))))
    ranks=mom.where(valid).rank(axis=1,ascending=False,method="average")
    top=ranks.le(n//3,axis=0)
    bottom=ranks.gt(n-n//3,axis=0)
    eligible=valid.mul(coverage,axis=0)
    enter=(x>ma)&(mom>0)&top&eligible
    leave=((x<ma)|bottom)&eligible
    return dict(price=x,momentum=mom,gap=x/ma-1,rank=ranks,eligible=eligible,
                enter=enter,leave=leave,count=n)


def action(owned,buy,sell):
    if owned:
        return "Selg" if sell else "Behold"
    return "Kjøp" if buy else "Avvent"


def board(model,holdings,today):
    x=model['price']
    day=x.index[-1]
    today=pd.Timestamp(today).normalize()
    if not 1<=(today-day).days<=4:
        raise ValueError("Uavsluttet eller foreldet kursdag. Oppdater kursene.")
    if not model['eligible'].iloc[-1].any():
        raise ValueError("For få sammenhengende serier. Minst fem og 60 % av utvalget kreves.")
    records=[]
    for s in x:
        owned=s in holdings
        def label(i):
            if not model['eligible'][s].iloc[i]:
                return "Mangler data"
            return action(owned,model['enter'][s].iloc[i],model['leave'][s].iloc[i])
        now,prev=label(-1),label(-2)
        m,g,r=(model[k][s].iloc[-1] for k in ('momentum','gap','rank'))
        if now=="Mangler data":
            reason="Ufullstendig justert historikk"
        elif model['leave'][s].iloc[-1]:
            reason="Under SMA200" if g<0 else "Svakeste tredel"
        elif model['enter'][s].iloc[-1]:
            reason="Sterkeste tredel, positiv utvikling og over SMA200"
        elif g<=0:
            reason="Ikke over SMA200"
        elif m<=0:
            reason="Ikke positivt momentum"
        else:
            reason="Utenfor sterkeste tredel"
        records.append(dict(Ticker=s,Navn=ASSETS[s][0],Signal=now,Eier=owned,
                            Endret=prev!=now and "Mangler data" not in (prev,now),
                            Forrige=prev,Rang=r,Momentum63=m,Avstand200=g,Grunn=reason,
                            Kursdato=str(day.date()),Regel=RULE))
    df=pd.DataFrame(records)
    return df.sort_values(['Signal','Rang'],key=lambda a:a.map({'Selg':0,'Kjøp':1,'Behold':2,'Avvent':3,'Mangler data':4}) if a.name=='Signal' else a)


def simulation(model,sessions=504,bps=30):
    """Separate equal initial sleeves, no rebalancing across stocks. Compare same sleeves."""
    if not 0<=bps<=1000 or sessions<2:
        raise ValueError("Ugyldig kostnad eller lengde.")
    prices=model['price']
    if len(prices)<sessions+201:
        raise ValueError("Velg lengre kurshistorikk eller kortere test.")
    dates=prices.index[-sessions-1:]
    cols=model['eligible'].loc[dates].all()
    if cols.sum()<5:
        raise ValueError("Under fem komplette serier i perioden. Prøv en kortere test.")
    names=cols.index[cols]
    p=prices.loc[dates,names]
    buy=model['enter'].loc[dates,names]
    sell=model['leave'].loc[dates,names]
    # Start flat. Decisions at t execute at t+1 close, earn returns from t+2.
    target=pd.DataFrame(np.where(buy,1.,np.where(sell,0.,np.nan)),index=dates,columns=names)
    exposure=target.ffill().fillna(0.).shift(1,fill_value=0.)
    delta=exposure.diff().fillna(0.)
    passive=pd.DataFrame(1.,index=dates,columns=names)
    passive.iloc[0]=0
    returns=p.pct_change(fill_method=None).fillna(0.)
    def nav(position,fee):
        trades=position.diff().abs().fillna(0.)
        net=(1+returns*position.shift(1,fill_value=0.))*(1-trades*fee/10000)
        return net.cumprod().mean(axis=1)
    curve=pd.DataFrame({'Signal':nav(exposure,bps),'Kjøp og hold':nav(passive,bps),
                        'Signal dobbel kostnad':nav(exposure,2*bps),'Passiv dobbel kostnad':nav(passive,2*bps)})
    # Gross diagnostic only: copy prior-close equity fraction, spread across all stocks.
    # Gross weights are used for both legs to isolate selection before turnover costs.
    gross=(1+returns*exposure.shift(1,fill_value=0.)).cumprod()
    fraction=(gross*exposure).sum(axis=1)/gross.sum(axis=1)
    curve['Signal brutto']=gross.mean(axis=1)
    curve['Samme aksjeandel brutto']=(1+returns.mean(axis=1)*fraction.shift(1,fill_value=0.)).cumprod()
    curve.attrs['allocation']=float(fraction.iloc[:-1].mean())
    log=[]
    for i,j in np.argwhere(delta.to_numpy()!=0):
        log.append(dict(Ticker=names[j],Beslutning=dates[i-1],Utførelse=dates[i],
                        Signal='Kjøp' if delta.iloc[i,j]>0 else 'Selg'))
    return curve,pd.DataFrame(log,columns=['Ticker','Beslutning','Utførelse','Signal']),list(names)
