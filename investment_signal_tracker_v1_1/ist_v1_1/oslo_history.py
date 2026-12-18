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


def membership(data):
    """Each line describes a closed interval of index membership, not a price filter."""
    if len(data)>2_000_000:
        raise ValueError("Medlemsfilen er for stor.")
    table=pd.read_csv(StringIO(data.decode("utf-8-sig")),sep=None,engine="python",dtype=str,keep_default_na=False)
    if not {"Ticker","From","To","Name","Sector"}.issubset(table) or table.empty:
        raise ValueError("Krever Ticker, From, To, Name og Sector.")
    members={}
    for r in table.to_dict("records"):
        sym=r["Ticker"].strip().upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9._-]{0,19}",sym) or sym==SYMBOL:
            raise ValueError("Ugyldig ticker i medlemsfil.")
        def stamp(value):
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",value):
                raise ValueError("Bruk ÅÅÅÅ-MM-DD i medlemsfil.")
            return pd.Timestamp(value)
        start=stamp(r["From"])
        end=stamp(r["To"]) if r["To"] else pd.Timestamp("2200-01-01")
        name=r["Name"].strip()
        sector=r["Sector"].strip()
        m=members.setdefault(sym,dict(name=name,sector=sector,periods=[],terminal=None))
        if (not name or not sector or name!=m["name"] or sector!=m["sector"] or end<start or
                any(start<=b and end>=a for a,b in m["periods"])):
            raise ValueError("Kontroller navn, sektor og overlapp i medlemsperioder.")
        m["periods"].append((start,end))
        if r.get("ExitDate") or r.get("ExitAdjClose"):
            day=stamp(r.get("ExitDate",""))
            val=float(r.get("ExitAdjClose",""))
            if not np.isfinite(val) or val<0 or m["terminal"] is not None:
                raise ValueError("Ugyldig sluttoppgjør.")
            m["terminal"]=(day,val)
    for m in members.values():
        if m["terminal"] and m["terminal"][0]<max(b for a,b in m["periods"]):
            raise ValueError("Avnotering før siste medlemsdato.")
    return members


def coverage(snap):
    """Register missing index observations against observed Oslo equity sessions."""
    from tracker import ASSETS
    p=snap["prices"]
    names=sorted(snap.get("members") or [s for s in snap["symbols"] if s in ASSETS and ASSETS[s][1]=="Oslo Børs"])
    active=p.reindex(columns=names).notna().sum(axis=1)
    idx=p.reindex(columns=[SYMBOL])[SYMBOL].dropna()
    days=idx.index
    observations=active[active.gt(0)&~active.index.isin(days)]
    holes=pd.DataFrame({"Dato":observations.index.strftime("%Y-%m-%d"),"Aksjer med kurs":observations.values,
        "Dekning":["Innenfor indeksserien" if len(days) and days[0]<d<days[-1] else "Utenfor indeksserien" for d in observations.index]})
    rows=[]
    for s in names:
        adjusted=s not in snap["unadjusted"]
        prices=p[s].dropna() if adjusted and s in p else pd.Series(dtype=float)
        a,z=prices.first_valid_index(),prices.last_valid_index()
        ref=days[(days>=a)&(days<=z)] if a is not None else days[:0]
        rows.append({"Ticker":s,"Fra":str(a.date()) if a is not None else "",
            "Til":str(z.date()) if z is not None else "","Justerte kurser":len(prices),
            "Mangler på indeksdager":len(ref.difference(prices.index)) if len(ref) else None,
            "Dager med volum":int(snap["volumes"][s].gt(0).sum()) if s in snap["volumes"] else 0,
            "Status":("Kun ujustert" if not adjusted else "Ingen serie" if a is None else
                      "Historisk medlem" if s not in snap["symbols"] else
                      "Uten aktuell vurdering" if s in snap.get("errors",{}) else "Tilgjengelig")})
    return pd.DataFrame(rows),holes
