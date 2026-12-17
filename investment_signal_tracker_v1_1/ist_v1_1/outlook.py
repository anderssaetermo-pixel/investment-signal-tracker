"""Exploratory, date-balanced historical forecasts. No news or current accounts in training."""
import numpy as np
import pandas as pd
from tracker import ASSETS
from risk_engine import benchmark_for

WINDOWS={5:"1 uke",21:"1 mnd.",63:"3 mnd.",126:"6 mnd.",252:"12 mnd."}


def factors(p):
    daily=p.pct_change(fill_method=None)
    vol=daily.rolling(63,min_periods=60).std().replace(0,np.nan)
    mom=sum((p.pct_change(h,fill_method=None)/(vol*np.sqrt(h))).clip(-3,3) for h in (63,126,252))/3
    long=p.rolling(200,min_periods=190).mean()
    short=p.rolling(50,min_periods=48).mean()
    trend=np.sign(p-long)+np.sign(short-long)
    delta=p.diff()
    moves=delta.abs().ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    rsi=100*delta.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean()/moves.replace(0,np.nan)
    sector=pd.DataFrame(index=p.index,columns=p.columns,dtype=float)
    q=p.pct_change(63,fill_method=None)
    for name in set(ASSETS[s][3] for s in p):
        cols=[s for s in p if ASSETS[s][3]==name]
        if len(cols)>=3 and name!="Øvrige":
            peer=q[cols].median(axis=1).where(q[cols].count(axis=1)>=3)
            sector[cols]=q[cols].sub(peer,axis=0)
    score=mom+.25*trend+(.5*sector.fillna(0)/(vol*np.sqrt(63))).clip(-1,1)
    score-=((rsi.fillna(50)-50)/20).clip(-2,2)*.15
    percentile=score.rank(axis=1,pct=True)
    return (percentile*3).apply(np.ceil).where(score.count(axis=1)>=9,axis=0),sector,mom


def summarize(records):
    # One entry per decision date; each date carries equal weight regardless of breadth.
    if len(records)<8:
        return None
    a=np.array(records)
    # For decision i, the exit from i-1 occurs tomorrow and must be purged.
    sums=a.cumsum(axis=0)
    pred=[]; actual=[]
    for i in range(5,len(a)):
        prior=sums[i-2]/(i-1)
        pred.append((prior[:3]*(i-1)+prior[3:]*5)/(i+4))
        actual.append(a[i,:3])
    prior=a.mean(axis=0)
    point=(prior[:3]*len(a)+prior[3:]*5)/(len(a)+5)
    errors=np.array(pred)-np.array(actual)
    base=np.array([sums[i-2,3:]/(i-1) for i in range(5,len(a))])-np.array(actual)
    gain=(base**2-errors**2).mean(axis=0)
    # Fractional outcomes give the same paired Brier gain as individual binaries.
    return dict(up=point[0],ret=point[1],excess=point[2],n=len(a),tests=len(pred),
                bias=errors[:,0].mean(),gain=gain[0],return_gain=gain[1],edge_gain=gain[2],
                supported=bool(len(pred)>=12 and gain[0]>0 and abs(errors[:,0].mean())<.08))


def blend(group,own,n):
    # Shrink sparse stock histories towards the group. Never give them more than half the weight.
    weight=np.where(n>=6,np.minimum(n/(n+18),.5),0.)
    return group+(own/np.maximum(n,1)-group)*weight


def individual(records,returns,summary):
    """Walk forward on this instrument's same-bucket observations only."""
    available=np.isfinite(returns)
    count=int(available.sum())
    if count<6:
        return dict(summary,own=count,personal=False)
    r=np.asarray(returns)
    a=np.asarray(records)
    # Subtract the benchmark return implied by the matched group's two returns.
    y=np.column_stack((r>0,r,r-a[:,1]+a[:,2]))
    total=np.where(available[:,None],y,0.).cumsum(axis=0)
    center=np.array([summary[k] for k in ("up","ret","excess")])
    point=blend(center,total[-1],count)
    idx=np.flatnonzero(available)
    idx=idx[idx>=5]
    prior=idx-2
    size=(idx-1)[:,None]
    history=a.cumsum(axis=0)[prior]
    base=history[:,3:]/size
    grouped=(history[:,:3]+5*base)/(size+5)
    past=available.cumsum()[prior,None]
    use=past[:,0]>=6
    pred=blend(grouped,total[prior],past)
    errors=(pred-y[idx])[use]
    result=dict(up=point[0],ret=point[1],excess=point[2],n=len(a),own=count,
                personal=True,tests=len(errors),supported=False,bias=None)
    if len(errors):
        gain=(((base-y[idx])[use])**2-errors**2).mean(axis=0)
        bias=errors[:,0].mean()
        result.update(bias=bias,gain=gain[0],return_gain=gain[1],edge_gain=gain[2],
                      supported=bool(len(errors)>=12 and gain[0]>0 and abs(bias)<.08))
    return result


def forecasts(prices,names,unadjusted=()):
    result={}
    groups={}
    for s in names:
        b=benchmark_for(s)
        if s in prices and b in prices and s not in unadjusted and b not in unadjusted:
            groups.setdefault(b,[]).append(s)
    for b,cols in groups.items():
        x=prices[cols+[b]].dropna(how="all").sort_index()
        if len(x)<253 or x.index.has_duplicates or pd.isna(x[b].iloc[-1]):
            continue
        x=x.where(np.isfinite(x)&(x>0))
        p=x[cols]
        bucket,sector,mom=factors(p)
        for s in cols:
            result[s]=dict(peer=sector[s].iat[-1],momentum=mom[s].iat[-1],benchmark=b,windows={})
        if len(cols)<9:
            continue
        bad=(x.isna()|x.pct_change(fill_method=None).abs().gt(.6)).to_numpy().cumsum(axis=0)
        gaps=x.index.to_series().diff().dt.days.gt(7).to_numpy().cumsum()
        values=x.to_numpy()
        states=bucket.to_numpy()
        for h in WINDOWS:
            samples={1:[],2:[],3:[]}
            personal={1:[],2:[],3:[]}
            for i in reversed(range(len(x)-h-2,251,-h)):
                end=i+h+1
                if gaps[end]!=gaps[i] or bad[end,-1]!=bad[i-1,-1]:
                    continue
                ret=values[end]/values[i+1]-1
                good=(bad[end,:-1]==bad[i-1,:-1]) & np.isfinite(states[i])
                if good.sum()<9:
                    continue
                def avg(mask):
                    r=ret[:-1][mask]
                    return [(r>0).mean(),r.mean(),r.mean()-ret[-1]]
                base=avg(good)
                for k in samples:
                    mask=(states[i]==k)&good
                    if mask.sum()>=3:
                        samples[k].append(avg(mask)+base)
                        personal[k].append(np.where(mask,ret[:-1],np.nan))
            for k,records in samples.items():
                summary=summarize(records)
                if summary:
                    history=np.array(personal[k])
                    for col in np.flatnonzero(states[-1]==k):
                        result[cols[col]]["windows"][h]=individual(records,history[:,col],summary)
    return result
