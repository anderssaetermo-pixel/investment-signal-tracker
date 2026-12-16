"""Reproduce the local-currency review from a frozen adjusted-close CSV (Date + tickers)."""
import argparse
import hashlib
from pathlib import Path
import pandas as pd
from tracker import ASSETS, probability
from validation import passes
from trials import calibration_trial

GROUPS={"Oslo":("Oslo Børs",".OL"),"USA":("USA",""),"London":("Europa",".L"),
        "Tokyo":("Asia",".T"),"Tyskland":("Europa",".DE")}


def review(prices,group,cutoff):
    market,suffix=GROUPS[group]
    symbols=[s for s,a in ASSETS.items() if a[1]==market and s.endswith(suffix)]
    prices=prices.sort_index().loc[:cutoff]
    if prices.index.has_duplicates:
        raise ValueError("Duplikate kursdatoer")
    for s in symbols:
        for h in (5,21,63):
            row=dict(Marked=group,Ticker=s,Dager=h,Slutt=cutoff)
            if s not in prices or prices[s].last_valid_index()!=cutoff:
                yield dict(row,Status="Mangler sluttkurs")
                continue
            try:
                m=probability(prices[s],h)
            except ValueError as error:
                yield dict(row,Status=str(error))
                continue
            row.update(Status="OK",N=m["n"],BSS=m["skill"],Bestått=passes(m,len(symbols)*3))
            if h==21:
                trial,_=calibration_trial(m["observations"],h)
                row.update({"Ytre_"+r.Variant:r.BSS for r in trial.itertuples()})
            yield row


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("market",choices=GROUPS)
    parser.add_argument("csv",type=Path)
    parser.add_argument("cutoff",type=pd.Timestamp)
    args=parser.parse_args()
    p=pd.read_csv(args.csv,index_col=0,parse_dates=True)
    rows=pd.DataFrame(review(p,args.market,args.cutoff))
    rows["SHA256"]=hashlib.sha256(args.csv.read_bytes()).hexdigest()
    print(rows.to_csv(index=False),end="")
