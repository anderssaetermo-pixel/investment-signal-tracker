"""Small replace-only cache of public daily bars. No portfolio identifiers or uploads."""
import zlib
import numpy as np
import pandas as pd
from psycopg import connect
from daily_prices import FIELDS, cutoff
from tracker import ASSETS, FX, FX_CROSS, OSLO_EXTRA
from risk_engine import BENCHMARKS
from portfolio_store import _safe_dsn

ALLOWED=frozenset(ASSETS).difference(OSLO_EXTRA).union(FX.values(),FX_CROSS.values(),BENCHMARKS.values())
MAX_DAYS=1300
MAX_BYTES=49152
MIB=1024**2
TABLE_LIMIT=24*MIB
DB_LIMIT=100*MIB
DTYPE=np.dtype([("day","<i4"),("values","<f8",(4,))])


def encode(frame):
    block=frame.loc[:,list(FIELDS)].tail(MAX_DAYS)
    if not block.index.is_monotonic_increasing or not block.index.is_unique:
        raise ValueError("Ugyldig kurskalender")
    data=np.empty(len(block),dtype=DTYPE)
    data["day"]=block.index.values.astype('datetime64[D]').astype('int32')
    data["values"]=block.to_numpy(dtype=float)
    return zlib.compress(data.tobytes(),3)


def decode(payload,n,day):
    if not 210<=n<=MAX_DAYS or len(payload)>MAX_BYTES:
        raise ValueError("Ugyldig størrelse")
    reader=zlib.decompressobj()
    raw=reader.decompress(payload,n*DTYPE.itemsize+1)
    if not reader.eof or reader.unused_data or len(raw)!=n*DTYPE.itemsize:
        raise ValueError("Ugyldig arkiv")
    data=np.frombuffer(raw,dtype=DTYPE)
    idx=pd.to_datetime(data["day"],unit="D")
    if not idx.is_unique or not idx.is_monotonic_increasing or idx[-1].date()!=day:
        raise ValueError("Feil dato i arkiv")
    return pd.DataFrame(data["values"].copy(),index=idx,columns=FIELDS)


def usable(frame,today):
    if frame is None or frame.empty or not 1<=(today-frame.index[-1]).days<=4:
        return False
    recent=frame.iloc[-1][["Open","Close","Adj Close"]]
    return bool(np.isfinite(recent).all() and (recent>0).all() and frame["Adj Close"].count()>=210)


def sync(dsn,frames,requested,period,today=None):
    today=cutoff() if today is None else today
    names=sorted(ALLOWED.intersection(requested))
    result=dict(frames)
    report=dict(saved=0,restored=[],paused=False)
    if not names:
        return result,report
    with connect(_safe_dsn(dsn),connect_timeout=6) as conn:
        conn.execute("SET LOCAL statement_timeout='5s'")
        lock=conn.execute("SELECT pg_try_advisory_xact_lock(41509731)").fetchone()[0]
        size,total=conn.execute("SELECT pg_total_relation_size('public.ist_daily_v1'), pg_database_size(current_database())").fetchone()
        report.update(size=size,paused=(not lock or size>=TABLE_LIMIT or total>=DB_LIMIT))
        rows=conn.execute("SELECT symbol,last_day,sessions FROM public.ist_daily_v1 WHERE symbol=ANY(%s)",(names,)).fetchall()
        known={s:(day,n) for s,day,n in rows}
        writes=[]
        restore=[]
        for s in names:
            f=frames.get(s)
            good=usable(f,today)
            old,n=known.get(s,(None,0))
            if old and 1<=(today.date()-old).days<=4 and (not good or f.index[-1].date()<old):
                restore.append(s)
                continue
            if report["paused"] or not good:
                continue
            day=f.index[-1].date()
            length=min(MAX_DAYS,len(f))
            if old and (day<=old or length<n*.95):
                continue
            payload=encode(f)
            if len(payload)<=MAX_BYTES:
                writes.append((s,day,length,payload))
        if restore:
            stored=conn.execute("SELECT symbol,last_day,sessions,bars FROM public.ist_daily_v1 WHERE symbol=ANY(%s)",(restore,))
            for s,day,n,payload in stored:
                try:
                    cached=decode(payload,n,day)
                    cached=cached.loc[today-pd.DateOffset(years=int(period[:-1])):]
                    if usable(cached,today):
                        result[s]=cached
                        report["restored"].append(s)
                except (ValueError,zlib.error,OverflowError):
                    continue
        if writes:
            # Conservative headroom for TOAST pages, indexes and row versions.
            allowance=min(TABLE_LIMIT-size,DB_LIMIT-total)
            count=max(0,allowance//(MAX_BYTES*2))
            if len(writes)>count:
                report["paused"]=True
                writes=writes[:count]
            with conn.cursor() as cur:
                if writes:
                    cur.executemany("""INSERT INTO public.ist_daily_v1 AS q (symbol,last_day,sessions,bars)
                        VALUES (%s,%s,%s,%s) ON CONFLICT (symbol) DO UPDATE SET
                        last_day=excluded.last_day,sessions=excluded.sessions,bars=excluded.bars
                        WHERE excluded.last_day>q.last_day AND excluded.sessions>=q.sessions*0.95""",writes)
                    report["saved"]=cur.rowcount
            report["size"]=conn.execute("SELECT pg_total_relation_size('public.ist_daily_v1')").fetchone()[0]
    return result,report
