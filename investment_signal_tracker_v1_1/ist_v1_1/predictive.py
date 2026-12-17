"""Oslo 21-session panel model. Fit one cross-section at a time in walk-forward tests."""
import numpy as np
import pandas as pd
from scipy.special import expit
from tracker import ASSETS
from outlook import factors

H=21
INDEX="OSEBX.OL"
WARMUP=24


def design(p,b):
    """Fixed transformations, no fit on the full history or backwards filling."""
    r=p.pct_change(fill_method=None)
    vol=r.rolling(63,min_periods=60).std().replace(0,np.nan)
    parts=[]
    for h in (5,21,63,126,252):
        m=p.pct_change(h,fill_method=None)
        parts.append(m.sub(b.pct_change(h,fill_method=None),axis=0)/(vol*np.sqrt(h)))
    parts.extend([vol*np.sqrt(252),r.rolling(21).std()/vol,
                  p/p.rolling(126,min_periods=120).max()-1,
                  (p/p.rolling(200,min_periods=190).mean()-1)/(vol*np.sqrt(200))])
    a=np.stack([x.to_numpy() for x in parts],axis=2)
    a[~np.isfinite(a)]=np.nan
    return np.clip(a,-5,5)


def fit(x,y,w,current):
    """Date-weighted ridge and two penalized logistic fits. Intercepts unpenalized."""
    center=np.average(x,axis=0,weights=w)
    sd=np.maximum(np.sqrt(np.average((x-center)**2,axis=0,weights=w)),1e-5)
    def matrix(z):
        return np.column_stack([np.ones(len(z)),np.clip((z-center)/sd,-4,4)])
    x=matrix(x)
    query=matrix(current)
    penalty=np.diag([0.]+[2.]*(x.shape[1]-1))
    def logistic(y):
        coef=np.zeros(x.shape[1])
        if np.unique(y).size<2:
            return np.repeat((w@y+1)/(w.sum()+2),len(query))
        for _ in range(20):
            p=expit(x@coef)
            jac=x.T@(w*(p-y))+penalty@coef
            hess=(x.T*(w*p*(1-p)))@x+penalty
            step=np.linalg.solve(hess,jac)
            coef-=step
            if np.max(np.abs(step))<1e-7:
                break
        return expit(query@coef)
    coeff=np.linalg.solve((x.T*w)@x+penalty,x.T@(w*np.clip(y[:,1],-.5,.5)))
    return np.column_stack([logistic(y[:,0]>0),logistic(y[:,1]>0),query@coeff])


def past(t):
    # Entry t+1, exit t+22. No position in training closes later than decision t.
    return range(t-H-1,251,-H)


def baseline(records,states):
    """Reconstruct the existing signal desk's group + personal estimate at the cutoff."""
    out=np.full((len(states),2),np.nan)
    for k in (1,2,3):
        samples=[row[k] for row in records if k in row]
        if len(samples)<8:
            continue
        centers,own=zip(*samples)
        a=np.mean(centers,axis=0)
        group=(a[:2]*len(samples)+5*a[2:])/(len(samples)+5)
        y=np.array(own)
        count=np.isfinite(y[:,:,0]).sum(axis=0)[:,None]
        weight=np.where(count>=6,np.minimum(count/(count+18),.5),0)
        personal=np.nansum(y,axis=0)/np.maximum(count,1)
        mask=states==k
        out[mask]=(group+weight*(personal-group))[mask]
    return out


def gain_ci(delta):
    """Paired date losses, circular three-period block bootstrap."""
    n=len(delta)
    start=np.random.default_rng(510).integers(n,size=(2000,(n+2)//3))
    idx=((start[:,:,None]+np.arange(3))%n).reshape(2000,-1)[:,:n]
    return np.quantile(np.array(delta)[idx].mean(axis=1),[.025,.975])


def run(prices,names,unadjusted=(),asof=None):
    cols=list(dict.fromkeys(s for s in names if s in prices and s not in unadjusted
                            and s in ASSETS and ASSETS[s][1]=="Oslo Børs"))
    if len(cols)<9 or INDEX not in prices or INDEX in unadjusted:
        raise ValueError("Trenger OSEBX og minst ni Oslo-aksjer med justerte kurser.")
    x=prices[cols+[INDEX]].sort_index()
    if asof is not None:
        x=x.loc[:pd.Timestamp(asof)]
    x=x.dropna(how="all")
    x=x.where(np.isfinite(x)&(x>0))
    if x.index.has_duplicates or len(x)<800 or pd.isna(x[INDEX].iat[-1]):
        raise ValueError("Velg 5 eller 10 års kurshistorikk og oppdater kurser. Siste indekskurs må være tilgjengelig.")
    p,b=x[cols],x[INDEX]
    X=design(p,b)
    states=factors(p)[0].to_numpy()
    bad=(x.isna()|x.pct_change(fill_method=None).abs().gt(.6)).to_numpy().cumsum(axis=0)
    gaps=x.index.to_series().diff().dt.days.gt(7).to_numpy().cumsum()
    values=x.to_numpy()
    stop=len(x)-1
    folds=list(reversed(past(stop)))+[stop]
    # For each forecast date the reference uses the same grid as outlook.forecasts.
    dates=set(folds[:-1]).union(*(past(t) for t in folds))
    history={}; trained={}; outcomes={}
    for i in sorted(dates):
        end=i+H+1
        if gaps[end]!=gaps[i] or bad[end,-1]!=bad[i-1,-1]:
            continue
        ret=values[end]/values[i+1]-1
        valid=bad[end,:-1]==bad[i-1,:-1]
        y=np.column_stack((ret[:-1],ret[:-1]-ret[-1]))
        outcomes[i]=np.where(valid[:,None],y,np.nan)
        good=valid & np.isfinite(states[i])
        if good.sum()>=9:
            ref=np.column_stack((ret[:-1]>0,y[:,1]))
            base=ref[good].mean(axis=0)
            history[i]={}
            for k in (1,2,3):
                mask=good&(states[i]==k)
                if mask.sum()>=3:
                    history[i][k]=(np.r_[ref[mask].mean(axis=0),base],np.where(mask[:,None],ref,np.nan))
        ok=valid & np.isfinite(X[i]).all(axis=1)
        if ok.sum()>=9:
            trained[i]=(X[i,ok],y[ok],np.full(ok.sum(),1/ok.sum()))
    tests=[]; live=None; skipped=0
    calibration=[]
    for t in folds:
        ids=[i for i in past(t) if i in trained]
        if len(ids)<WARMUP:
            continue
        query=np.isfinite(X[t]).all(axis=1)
        if not query.any():
            continue
        a,y,w=(np.concatenate(v) for v in zip(*(trained[i] for i in ids)))
        pred=fit(a,y,w,X[t,query])
        ref=baseline([history[i] for i in past(t) if i in history],states[t])[query]
        rates=np.average(y>0,weights=w,axis=0)
        if t==stop:
            live=pd.DataFrame({"Ticker":np.array(cols)[query],"Oppgang":pred[:,0],"Slå OSEBX":pred[:,1],
                               "Mot indeks (pp)":100*pred[:,2],"Dagens metode (pp)":100*ref[:,1]})
            break
        if t not in outcomes:
            skipped+=1
            continue
        actual=outcomes[t][query]
        complete=np.isfinite(actual).all(axis=1)
        common=complete&np.isfinite(ref).all(axis=1)
        if common.sum()<9:
            skipped+=1
            continue
        y0=actual[common]
        u,e,edge=pred[common].T
        up,beat=(y0>0).T
        calibration.append(pd.DataFrame(dict(p=e,actual=beat,day=x.index[t],weight=1/len(e))))
        def loss(z):
            return float(np.mean(z**2))
        tests.append(dict(day=x.index[t],last=x.index[max(ids)+H+1],exit=x.index[t+H+1],
                     n=len(u),missing=int((~complete).sum()),up=loss(u-up),old=loss(ref[common,0]-up),
                     naive=loss(rates[0]-up),beat=loss(e-beat),base=loss(rates[1]-beat),
                     mae=np.abs(edge-y0[:,1]).mean(),old_mae=np.abs(ref[common,1]-y0[:,1]).mean(),
                     zero_mae=np.abs(y0[:,1]).mean(),bias=(e-beat).mean()))
    if live is None or len(tests)<8:
        raise ValueError("For få sammenlignbare testperioder. Prøv 10 års historikk og et større Oslo-utvalg.")
    log=pd.DataFrame(tests)
    ci=gain_ci(log.base-log.beat)
    return dict(date=x.index[-1],train=len(ids),observations=len(w),log=log,live=live,
                skipped=skipped,ci=ci,calibration=pd.concat(calibration,ignore_index=True))
