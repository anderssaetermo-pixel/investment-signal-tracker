"""Bounded import. Only selected symbols are retained. No user files on shared disk."""
from io import BytesIO
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

COLUMNS=["Ticker","Date","Open","Close","Adj Close","Volume"]
MAX_BYTES=200_000_000
MAX_ROWS=5_000_000
BATCH=50_000


def parquet(frames):
    out=BytesIO()
    with pq.ParquetWriter(out,pa.schema([("Ticker",pa.string()),("Date",pa.date32())]+
            [(k,pa.float64()) for k in COLUMNS[2:]]),compression="zstd") as writer:
        for sym,f in frames.items():
            writer.write_table(pa.table([pa.array([sym]*len(f)),pa.array(f.index,type=pa.date32())]+
                [pa.array(f[k],type=pa.float64()) for k in COLUMNS[2:]],names=COLUMNS))
    return out.getvalue()


def batches(data):
    if len(data)>MAX_BYTES:
        raise ValueError("Filen er større enn 200 MB.")
    if data.startswith(b"PAR1"):
        file=pq.ParquetFile(BytesIO(data),thrift_string_size_limit=2**22,thrift_container_size_limit=200000)
        schema=file.schema_arrow
        if (file.metadata.num_rows>MAX_ROWS or len(schema)!=len(COLUMNS) or set(schema.names)!=set(COLUMNS)
            or any(pa.types.is_nested(f.type) or pa.types.is_binary(f.type) for f in schema)
            or any(not (pa.types.is_integer(schema.field(k).type) or pa.types.is_floating(schema.field(k).type)) for k in COLUMNS[2:])
            or not pa.types.is_string(schema.field("Ticker").type)
            or not (pa.types.is_date(schema.field("Date").type) or pa.types.is_timestamp(schema.field("Date").type) or pa.types.is_string(schema.field("Date").type))
            or sum(file.metadata.row_group(i).total_byte_size for i in range(file.num_row_groups))>600_000_000):
            raise ValueError("Ugyldig Parquet-format eller for stor utpakket fil.")
        for batch in file.iter_batches(batch_size=BATCH,columns=COLUMNS,use_threads=False):
            yield batch.to_pandas(ignore_metadata=True,date_as_object=False)
    else:
        sep=";" if b";" in data[:512].split(b"\n",1)[0] else ","
        yield from pd.read_csv(BytesIO(data),sep=sep,dtype=str,chunksize=BATCH,encoding="utf-8-sig",keep_default_na=False)


def read(data,symbols,until):
    from daily_prices import normalize
    keep=set(symbols)
    parts={}
    count=0
    for chunk in batches(data):
        count+=len(chunk)
        if count>MAX_ROWS:
            raise ValueError("Mer enn fem millioner rader.")
        chunk.columns=[c.strip() for c in chunk.columns]
        if not set(COLUMNS).issubset(chunk.columns) or chunk.columns.has_duplicates:
            raise ValueError("Krever Ticker, Date, Open, Close, Adj Close og Volume.")
        tickers=chunk.Ticker.str.strip().str.upper()
        f=chunk.loc[tickers.isin(keep),COLUMNS].copy()
        if f.empty:
            continue
        f["Ticker"]=tickers.loc[f.index]
        dates=pd.to_datetime(f.Date,format="%Y-%m-%d",errors="coerce")
        if dates.isna().any() or dates.dt.tz is not None or (dates!=dates.dt.normalize()).any() or (dates>=until).any():
            raise ValueError("Krever avsluttede kursdager i formatet ÅÅÅÅ-MM-DD.")
        f["Date"]=dates.astype("datetime64[ns]")
        for k in COLUMNS[2:]:
            if f[k].dtype==object:
                raw=f[k].str.strip().str.replace(",",".",regex=False)
                val=pd.to_numeric(raw,errors="coerce")
                if (val.isna()&~raw.str.lower().isin(["","nan","na","null","n/a"])).any():
                    raise ValueError("Ugyldig tall i "+k)
                f[k]=val
        for sym,g in f.groupby("Ticker",sort=False):
            parts.setdefault(sym,[]).append(g.set_index("Date")[COLUMNS[2:]])
    result={}
    for sym,groups in parts.items():
        f=pd.concat(groups)
        groups.clear()
        if not f.index.is_unique:
            raise ValueError("Duplikat i ticker og dato.")
        result.update(normalize(f,[sym],until))
    if not result:
        raise ValueError("Ingen kurser for valgte instrumenter.")
    return result
