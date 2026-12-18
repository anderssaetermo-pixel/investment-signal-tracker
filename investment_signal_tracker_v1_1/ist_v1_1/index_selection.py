"""Fixed-notional Oslo index-relative research. No trade or account access."""
from collections import Counter
import numpy as np
import pandas as pd
from issuer import exclusions,issuer
from predictive import INDEX,design,fit,gain_ci,roundtrip
from tracker import ASSETS

MONTHS={63:3,126:6,252:12}
MIN_TRAIN=24


def choose(ranks,slots,sector_limit):
    """Freeze names before reading realized outcomes. Empty slots track the index."""
    used=set()
    sectors=Counter()
    picks=[]
    for r in ranks.itertuples():
        key=issuer(r.Ticker)
        if r.beat<=.5 or r.edge<=0 or key in used or sectors[r.sector]>=sector_limit:
            continue
        picks.append(r.Ticker)
        used.add(key)
        sectors[r.sector]+=1
        if len(picks)==slots:
            break
    return picks


def evidence(log,missing):
    if missing or len(log)<12 or (log.picks>0).sum()<12:
        return False
    # Descriptive safeguard, not a significance test across multiple horizons.
    return bool(gain_ci(log.delta)[0]>0 and gain_ci(log.gain)[0]>0)


def run(snap,h,settings,active=30,slots=3,asof=None):
    if h not in MONTHS or not 1<=slots<=10 or not 0<active<=100:
        raise ValueError("Ugyldig horisont eller fordeling.")
    share=min(active/slots,settings.get("cap",30))/100
    amount,cost=roundtrip(dict(settings,reserve=0,k=1,cap=share*100))
    if cost is None or cost>=1:
        raise ValueError("Øk beløpet per plass for å dekke handelskostnadene.")
    omit=exclusions(settings.get("omit",[]))|set(snap["unadjusted"])
    raw=snap["prices"].sort_index()
    members=snap.get("members")
    reference=snap.get("reference",INDEX)
    sectors=snap.get("research_sectors")
    if members and (set(members)-set(raw) or set(members)&set(snap["unadjusted"])):
        raise ValueError("Medlemsfilen inneholder selskaper uten justerte kursserier. Ta med historiske aksjer i dagskursfilen.")
    names=sorted((set(members) if members else {s for s in snap["symbols"] if s in raw and s in ASSETS and ASSETS[s][1]=="Oslo Børs"})-omit)
    if sectors:
        names=sorted((set(sectors)&set(raw))-omit)
    if len(names)<9 or reference not in raw or reference in omit:
        raise ValueError("Krever justert OSEBX og minst ni Oslo-aksjer.")
    if asof is not None:
        raw=raw.loc[:pd.Timestamp(asof)]
    panel=raw[names+[reference]].dropna(how="all")
    panel=panel.where(np.isfinite(panel)&(panel>0))
    if panel.index.has_duplicates or len(panel)<252+h+MIN_TRAIN*21 or pd.isna(panel[reference].iloc[-1]):
        raise ValueError("Velg ti års historikk og oppdater kursene. Siste indekskurs må være tilgjengelig.")
    df=panel[names]
    b=panel[reference]
    X=design(df,b)
    q=snap["quotes"].reindex_like(df)
    v=snap["volumes"].reindex_like(df)
    liquid=((q*v).rolling(20,min_periods=15).median()>=1e6)&q.gt(0)&q.le(amount)
    known=np.isfinite(X).all(axis=2)&liquid.to_numpy()
    terminal=[]
    if members:
        for j,name in enumerate(names):
            meta=members[name]
            eligible=np.zeros(len(df),dtype=bool)
            for a,z in meta["periods"]:
                eligible|=(df.index>=a)&(df.index<=z)
            known[:,j]&=eligible
            if meta["terminal"]:
                day,value=meta["terminal"]
                terminal.append((j,day,value))
                known[:,j]&=df.index<day
    arr=panel.to_numpy()
    # Holding-period returns need observed endpoints, not daily marks. Reject
    # more than two missing sessions even when both endpoints exist.
    bad=(~np.isfinite(arr)).cumsum(axis=0)
    gaps=panel.index.to_series().diff().dt.days.gt(7).cumsum().to_numpy()
    stop=len(df)-1
    folds=list(reversed(range(stop-h-1,251,-h)))+[stop]
    training={}
    def index_issue(t):
        end=t+h+1
        span=panel.index[t:end+1]
        faults=[]
        if gaps[end]!=gaps[t]:
            faults.extend("Kalenderhull før "+str(x.date()) for x in span[1:][np.diff(gaps[t:end+1])>0])
        holes=b.loc[span[1:]]
        dates=holes.index[holes.isna()]
        if len(dates)>2 or span[1] in dates or span[-1] in dates:
            faults.append("OSEBX mangler "+", ".join(str(d.date()) for d in dates[:8]))
        return " · ".join(faults)

    def outcome(t,endpoints=False):
        end=t+h+1
        usable=(bad[end]-bad[t]<=2)&np.isfinite(arr[t+1])&np.isfinite(arr[end])
        if endpoints:
            usable[-1]=np.isfinite(arr[t+1,-1]) and np.isfinite(arr[end,-1])
        if gaps[end]!=gaps[t] or not usable[-1]:
            return np.full(len(names),np.nan),np.nan
        with np.errstate(invalid="ignore",divide="ignore"):
            ret=arr[end]/arr[t+1]-1
        # Only a documented payout can replace a missing terminal price.
        for j,day,value in terminal:
            if panel.index[t+1]<day<=panel.index[end] and np.isfinite(arr[t+1,j]):
                ret[j]=value/arr[t+1,j]-1
                usable[j]=True
        return np.where(usable[:-1],ret[:-1]-cost,np.nan),ret[-1]
    def sample(i):
        if i not in training:
            y,index=outcome(i)
            ok=known[i]&np.isfinite(y)
            n=ok.sum()
            training[i]=(X[i,ok],np.column_stack([y[ok],y[ok]-index]),np.full(n,1/n)) if n>=9 else None
        return training[i]
    tests=[]
    skipped=[]
    extra=[]
    live=None
    for t in folds:
        # Monthly training starts can overlap. All exits must be known by t.
        ids=[i for i in range(t-h-1,251,-21) if sample(i) is not None]
        if len(ids)<MIN_TRAIN:
            continue
        mask=known[t]
        if mask.sum()<9:
            skipped.append((panel.index[t],"Færre enn ni kvalifiserte aksjer på signaldato"))
            continue
        a,y,w=(np.concatenate(part) for part in zip(*(sample(i) for i in ids)))
        forecast=fit(a,y,w,X[t,mask])
        base=np.average(y[:,1]>0,weights=w)
        symbols=np.array(names)[mask]
        ranks=pd.DataFrame(dict(Ticker=symbols,sector=[members[s]["sector"] if members else sectors[s] if sectors else ASSETS[s][3] for s in symbols],
                                up=forecast[:,0],beat=forecast[:,1],edge=forecast[:,2]))
        ranks=ranks.sort_values(["beat","edge","Ticker"],ascending=[False,False,True])
        picks=choose(ranks,slots,settings.get("sectors",2))
        ranks["picked"]=ranks.Ticker.isin(picks)
        if t==stop:
            live=ranks
            break
        net,idx=outcome(t)
        selected=np.isin(names,picks)
        complete=mask&np.isfinite(net)
        if not np.isfinite(idx) or complete.sum()<9 or not np.isfinite(net[selected]).all():
            reason=(index_issue(t) if not np.isfinite(idx) else
                    "Mangler utfall for valgt aksje" if not np.isfinite(net[selected]).all() else
                    "Færre enn ni målbare utfall")
            if not np.isfinite(idx):
                alt,ref=outcome(t,endpoints=True)
                if np.isfinite(ref) and np.isfinite(alt[selected]).all():
                    diff=share*(alt[selected]-ref).sum()
                    extra.append(dict(day=panel.index[t],entry=panel.index[t+1],exit=panel.index[t+h+1],
                        names=", ".join(picks),index_return=ref,combined=ref+diff,delta=diff))
            skipped.append((panel.index[t],reason))
            continue
        actual=(net[complete]>idx).astype(float)
        pred=forecast[complete[mask],1]
        delta=share*(net[selected]-idx).sum()
        tests.append(dict(day=panel.index[t],entry=panel.index[t+1],exit=panel.index[t+h+1],
            last=panel.index[max(ids)+h+1],picks=len(picks),names=", ".join(picks),
            wins=int((net[selected]>idx).sum()),index_return=idx,combined=idx+delta,delta=delta,
            gain=float(np.mean((base-actual)**2-(pred-actual)**2)),missing=int(mask.sum()-complete.sum())))
    if live is None or not tests:
        raise ValueError("For lite sammenhengende historikk eller for få omsettelige aksjer. Prøv ti års data eller høyere beløp per plass.")
    missing=len(skipped)
    log=pd.DataFrame(tests)
    return dict(live=live,log=log,extra=pd.DataFrame(extra),skipped=skipped,date=panel.index[-1],missing=missing,cost=cost,amount=amount,
                share=share,passed=not sectors and evidence(log,missing) and not snap["demo"])
