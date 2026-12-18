"""Optional reference file. No forward filling, scaling or substitution with other indices."""
import csv
from io import StringIO
import re
import numpy as np
import pandas as pd

URL="https://live.euronext.com/en/popout-page/getHistoricalPrice/NO0007035327-XOSL"
SYMBOL="OSEBX.OL"


def reference(data,until):
    if len(data)>8_000_000:
        raise ValueError("Indeksfilen overskrider 8 MB.")
    try:
        text=data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text=data.decode("cp1252")
    lines=text.splitlines()
    for i,line in enumerate(lines[:15]):
        if "date" in line.lower() and ("close" in line.lower() or "last" in line.lower()):
            break
    else:
        raise ValueError("Indeksfilen må ha Date og Close eller Last.")
    sep=max((";",",","\t"),key=line.count)
    table=csv.DictReader(StringIO("\n".join(lines[i:])),delimiter=sep)
    table.fieldnames=[c.strip().lower() for c in table.fieldnames]
    date=next((c for c in ("date","trade date","trading date") if c in table.fieldnames),None)
    price=next((c for c in ("close","last","close price","last price","closing price","price close") if c in table.fieldnames),None)
    if not date or not price:
        raise ValueError("Velg Euronext CSV med Date og Close eller Last.")
    rows={}
    for record in table:
        if None in record or (record.get("isin") or "").strip() not in ("","NO0007035327"):
            raise ValueError("Feil indeks eller skilletegn i indeksfilen.")
        d=(record.get(date) or "").strip()
        if not d:
            continue
        value=re.sub(r"\s","",record[price] or "")
        if "," in value and "." in value:
            value=value.replace("," if value.rfind(".")>value.rfind(",") else ".","")
        try:
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}",d):
                day=pd.Timestamp(d)
            else:
                a,b,y=re.split(r"[/.-]",d)
                day=pd.Timestamp(year=int(y)+(2000 if int(y)<70 else 1900 if int(y)<100 else 0),month=int(b),day=int(a))
            x=float(value.replace(",","."))
        except (ValueError,TypeError):
            raise ValueError("Bruk dag/måned/år og numerisk sluttkurs.") from None
        if day>=until:
            continue
        if day in rows or day.weekday()>4 or not np.isfinite(x) or x<=0:
            raise ValueError("Ugyldig dato, duplikat eller kurs i indeksfilen.")
        rows[day]=x
    if not rows:
        raise ValueError("Ingen avsluttede indeksdager.")
    return pd.Series(rows).sort_index()


def supplement(bars,series):
    if SYMBOL not in bars or bars[SYMBOL]["Adj Close"].dropna().empty:
        raise ValueError("Mangler justert OSEBX for å kontrollere indeksfilen.")
    old=bars[SYMBOL]
    close=old["Adj Close"].dropna()
    shared=series.index.intersection(close.index)
    if len(shared)<20 or (series[shared]/close[shared]-1).abs().max()>.001:
        raise ValueError("Indeksfilen må ha minst 20 felles kurser med OSEBX og høyst 0,1 % avvik. Velg OSEBX GR uten rebasing.")
    new=series.index.difference(close.index)
    out=old.reindex(old.index.union(new)).copy()
    out.loc[new,"Adj Close"]=series[new]
    out.loc[new,"Close"]=series[new]
    return {**bars,SYMBOL:out.sort_index()},len(new)
