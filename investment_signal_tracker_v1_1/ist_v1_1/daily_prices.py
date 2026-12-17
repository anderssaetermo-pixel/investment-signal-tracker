"""Daily exchange-date OHLC subset for Streamlit and local CSV snapshots."""
from pathlib import Path
import argparse
import io
import os
import tempfile
import numpy as np
import pandas as pd
import yfinance as yf
from tracker import ASSETS

FIELDS=("Open","Close","Adj Close","Volume")


def cutoff():
    return pd.Timestamp.now(tz="UTC").normalize().tz_localize(None)


def normalize(raw,symbols,until):
    out={}
    if raw is None or raw.empty:
        return out
    for symbol in symbols:
        if isinstance(raw.columns,pd.MultiIndex):
            if symbol in raw.columns.get_level_values(0):
                frame=raw[symbol]
            elif symbol in raw.columns.get_level_values(1):
                frame=raw.xs(symbol,axis=1,level=1)
            else:
                continue
        elif len(symbols)==1:
            frame=raw
        else:
            continue
        frame=frame.reindex(columns=FIELDS).apply(pd.to_numeric,errors="coerce")
        frame.index=pd.to_datetime(frame.index).tz_localize(None).normalize()
        frame=frame.loc[frame.index<until].sort_index()
        frame=frame.loc[~frame.index.duplicated(keep="last")].replace([np.inf,-np.inf],np.nan)
        frame=frame.where(frame>0)
        frame=frame.dropna(subset=["Close","Adj Close"],how="all")
        if not frame.empty:
            out[symbol]=frame
    return out


def fetch(symbols,period="5y",download=None,until=None):
    """Retry only symbols with missing/partial bars once, never splice adjusted vintages."""
    until=cutoff() if until is None else until
    download=download or yf.download
    def request(batch,retry=False):
        window=({"start":(until-pd.DateOffset(years=int(period[:-1]))).date().isoformat(),
                 "end":until.date().isoformat()} if retry else {"period":period})
        try:
            raw=download(list(batch),**window,interval="1d",auto_adjust=False,
                         group_by="ticker",threads=4,progress=False,timeout=15,ignore_tz=True)
        except (OSError,ValueError,RuntimeError,TimeoutError):
            return {}
        return normalize(raw,batch,until)
    def quality(frame):
        recent=frame.iloc[-1]
        return (frame.index[-1],int(pd.notna(recent["Adj Close"])),
                int(pd.notna(recent["Close"])),int(pd.notna(recent["Open"])),
                frame["Adj Close"].count(),frame["Close"].count())
    result=request(symbols)
    expected=until-pd.offsets.BDay(1)
    retry=[s for s in symbols if s not in result or
           result[s].iloc[-1][["Open","Close","Adj Close"]].isna().any() or
           result[s].index[-1]<expected or result[s]["Adj Close"].count()<210]
    for i in range(0,len(retry),12):
        for s,f in request(retry[i:i+12],retry=True).items():
            if s in result and result[s]["Adj Close"].count()>=210 and f["Adj Close"].count()<210:
                continue
            if s not in result or quality(f)>quality(result[s]):
                result[s]=f
    return result


def matrices(frames):
    def matrix(field):
        return pd.DataFrame({s:f[field] for s,f in frames.items()}).sort_index()
    adj,volume,close,opening=map(matrix,["Adj Close","Volume","Close","Open"])
    missing=[s for s in close if not adj[s].notna().any()]
    for s in missing:
        adj[s]=close[s]
    adj.attrs["unadjusted"]=missing
    return adj,volume,close,opening


def to_csv(frames):
    return pd.concat(frames,names=["Ticker","Date"]).reset_index().to_csv(
        index=False,date_format="%Y-%m-%d").encode("utf-8")


def read_csv(data,symbols,until=None):
    until=cutoff() if until is None else until
    if len(data)>50_000_000:
        raise ValueError("CSV er større enn 50 MB.")
    frame=pd.read_csv(io.BytesIO(data),dtype={"Ticker":str},nrows=500001)
    if len(frame)>500000 or list(frame)!=["Ticker","Date",*FIELDS]:
        raise ValueError("Bruk en uendret dagskursfil fra appen eller daily_prices.py.")
    frame=frame[frame.Ticker.isin(symbols)].copy()
    frame.Date=pd.to_datetime(frame.Date,format="%Y-%m-%d",errors="coerce")
    if (frame.empty or frame.Date.isna().any() or (frame.Date>=until).any()
            or frame.duplicated(["Ticker","Date"]).any()):
        raise ValueError("Kontroller markedsvalg, datoer og duplikater.")
    result={}
    for s,f in frame.groupby("Ticker",sort=False):
        result.update(normalize(f.set_index("Date"),[s],until))
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--market",default="Oslo Børs",choices=sorted({v[1] for v in ASSETS.values()}))
    parser.add_argument("--period",default="5y",choices=["2y","5y","10y"])
    parser.add_argument("--output",type=Path,default=Path("daily_prices.csv"))
    args=parser.parse_args()
    from risk_engine import benchmark_for
    from tracker import FX,FX_CROSS
    names=[s for s,v in ASSETS.items() if v[1]==args.market]
    extra=[benchmark_for(s) for s in names]+["USDNOK=X","OSEBX.OL","SPY","VT"]
    for s in names:
        currency=ASSETS[s][2]
        extra.extend([FX.get(currency),FX_CROSS.get(currency)])
    frames=fetch(list(dict.fromkeys(names+[s for s in extra if s])),args.period)
    missing=[s for s in names if s not in frames or frames[s].iloc[-1][["Open","Close","Adj Close"]].isna().any()
             or (cutoff()-frames[s].index[-1]).days>4]
    print(f"{len(names)-len(missing)}/{len(names)} komplette siste kurspar.")
    print("Siste datoer:",pd.Series([frames[s].index[-1].date() for s in names if s in frames]).value_counts().to_dict())
    if missing:
        print("Mangler eller foreldet:",", ".join(missing))
    if all(s not in frames for s in names):
        raise SystemExit("Ingen markedsdata. Forrige fil beholdt.")
    path=args.output
    if missing and path.exists():
        raise SystemExit("Ufullstendig oppdatering. Bruk nytt filnavn for å beholde delvise data.")
    if path.exists():
        previous=read_csv(path.read_bytes(),list(ASSETS)+list(frames))
        if any(s not in frames or frames[s].index[-1]<f.index[-1] or
               frames[s]["Adj Close"].count()<.95*f["Adj Close"].count() for s,f in previous.items()):
            raise SystemExit("Ny historikk er kortere eller eldre. Forrige fil beholdt.")
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        tmp.write(to_csv(frames))
    os.replace(tmp.name,path)


if __name__=="__main__":
    main()
