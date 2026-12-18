"""Bounded, disposable local cache of public market prices only. One file per symbol."""
from pathlib import Path
import hashlib
import os
import tempfile
from threading import Lock
import numpy as np
import pandas as pd
from daily_prices import fetch,normalize

LOCK=Lock()
LIMIT=128*1024**2


def refresh(symbols,period,until,root,download=None):
    # Only cache identifiers in the public registry. Never cache custom input.
    from tracker import ASSETS
    from risk_engine import BENCHMARKS
    public=set(ASSETS)|set(BENCHMARKS.values())
    root=Path(root)
    root.mkdir(exist_ok=True,parents=True,mode=0o700)
    start=until-pd.DateOffset(years=int(period[:-1]))
    def path(s):
        return root/(hashlib.sha256((s+period).encode()).hexdigest()+".parquet")
    old={}
    for s in symbols:
        if s not in public or not path(s).exists():
            continue
        try:
            frame=pd.read_parquet(path(s),engine="pyarrow").loc[start:]
            if len(frame)>50 and 0<(until-frame.index[-1]).days<28:
                old[s]=frame
        except (OSError,ValueError,KeyError):
            continue
    ready={s:f for s,f in old.items() if f.index[-1]==until-pd.Timedelta(days=1)}
    needed=[s for s in old if s not in ready]
    changed={}
    # Check 45 days of overlap. Corporate actions can revise the entire adjusted series.
    for i in range(0,len(needed),40):
        batch=needed[i:i+40]
        try:
            if download is None:
                import yfinance as yf
                download=yf.download
            raw=download(batch,start=(until-pd.Timedelta(days=45)).date().isoformat(),end=until.date().isoformat(),
                         interval="1d",auto_adjust=False,group_by="ticker",threads=4,progress=False,timeout=15,ignore_tz=True)
            updates=normalize(raw,batch,until)
        except (ValueError,RuntimeError,OSError,TimeoutError):
            updates={}
        for s,new in updates.items():
            prev=old[s]
            common=prev.index.intersection(new.index)
            if len(common)<5 or new.index[-1]<prev.index[-1] or not prev.loc[new.index[0]:].index.isin(new.index).all():
                continue
            if not np.allclose(prev.loc[common],new.loc[common],rtol=1e-6,atol=1e-7,equal_nan=True):
                continue
            if len(new.loc[:prev.index[-1]].index.difference(common)):
                continue
            changed[s]=pd.concat([prev,new.loc[new.index>prev.index[-1]]])
    full=[s for s in symbols if s not in ready and s not in changed]
    if full:
        changed.update(fetch(full,period,download=download,until=until))
    with LOCK:
        for s,f in changed.items():
            if s not in public or len(f)<51 or (s in old and not old[s].index.isin(f.index).all()):
                continue
            target=path(s)
            tmp=None
            try:
                with tempfile.NamedTemporaryFile(dir=root,delete=False) as stream:
                    tmp=Path(stream.name)
                    f.to_parquet(stream,engine="pyarrow",compression="zstd")
                os.replace(tmp,target)
            finally:
                if tmp is not None:
                    tmp.unlink(missing_ok=True)
        files=sorted(root.glob("*.parquet"),key=lambda p:p.stat().st_mtime)
        total=sum(p.stat().st_size for p in files)
        for p in files:
            if total<=LIMIT:
                break
            total-=p.stat().st_size
            p.unlink(missing_ok=True)
    return {**ready,**changed}
