"""Pure, NOK-based portfolio ledger and point-in-time valuations.

No orders are transmitted. Cash movement uses actual entered prices and fees.
Portfolio history is measured on request, never fabricated for missing quotes.
"""
from __future__ import annotations
from copy import deepcopy
from datetime import datetime, date, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from uuid import uuid4
import math
import pandas as pd
from tracker import ASSETS, FX, FX_CROSS, clean
from risk_engine import fx_factor

ZERO=Decimal("0")
CENT=Decimal("0.01")
QTY=Decimal("0.000001")
MAX_EVENTS=10000
MAX_SNAPSHOTS=3000
ACTIONS={"Innskudd","Uttak","Kjøp","Salg","Utbytte","Splitt"}
MODES={"Papirportefølje","Faktiske handler"}

def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def _dec(value):
    try:
        x=Decimal(str(value))
    except (InvalidOperation,ValueError,TypeError):
        raise ValueError("Ugyldig tall")
    if not x.is_finite() or abs(x)>Decimal("1000000000000"):
        raise ValueError("Ugyldig eller for stort beløp")
    return x

def money(value):
    return _dec(value).quantize(CENT,rounding=ROUND_HALF_UP)

def qty(value):
    return _dec(value).quantize(QTY,rounding=ROUND_HALF_UP)

def _day(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except (ValueError,TypeError):
        raise ValueError("Ugyldig dato")

def _ticker(symbol):
    symbol=str(symbol).strip().upper()
    if symbol not in ASSETS or ASSETS[symbol][1] in ("Råvarer","Egendefinert"):
        raise ValueError("Velg et kjent handelbart instrument i universet")
    return symbol

def new_portfolio(name,mode,capital,start_date=None):
    name=str(name).strip()
    if not 1<=len(name)<=80 or mode not in MODES:
        raise ValueError("Ugyldig porteføljenavn eller type")
    day=_day(start_date or date.today())
    if day>date.today():
        raise ValueError("Startdato kan ikke være i fremtiden")
    capital=money(capital)
    if capital<0:
        raise ValueError("Startkapital kan ikke være negativ")
    p={"schema":1,"id":str(uuid4()),"name":name,"mode":mode,
       "created_at":utc_now(),"start_date":str(day),"events":[],"snapshots":[]}
    if capital>0:
        p=add_event(p,"Innskudd",day,amount=capital)
    return p

def balance(portfolio):
    """Average cost (analytical, not tax basis); validates nonnegative cash/shares."""
    cash=ZERO
    deposits=ZERO
    realized=ZERO
    distributions=ZERO
    total_fees=ZERO
    holdings={}
    for ev in portfolio["events"]:
        a=ev["action"]
        if a in ("Innskudd","Uttak"):
            amount=money(ev["amount"])
            direction=1 if a=="Innskudd" else -1
            cash+=amount*direction
            deposits+=amount*direction
        elif a=="Utbytte":
            amount=money(ev["amount"])
            cash+=amount
            distributions+=amount
        else:
            ticker=_ticker(ev["ticker"])
            h=holdings.setdefault(ticker,{"qty":ZERO,"basis":ZERO,"horizon":""})
            if a=="Splitt":
                if h["qty"]<=0:
                    raise ValueError("Splitt krever en eksisterende posisjon")
                h["qty"]=qty(h["qty"]*_dec(ev["ratio"]))
                if h["qty"]<=0:
                    raise ValueError("Ugyldig antall etter splitt")
            else:
                units=qty(ev["qty"])
                cost=money(ev["price"])
                fee=money(ev["fee"])
                total_fees+=fee
                notional=money(units*cost)
                if a=="Kjøp":
                    cash-=notional+fee
                    h["qty"]+=units
                    h["basis"]+=notional+fee
                    h["horizon"]=ev.get("horizon","") or h["horizon"]
                elif a=="Salg":
                    if units>h["qty"] or h["qty"]<=0:
                        raise ValueError(f"Kan ikke selge flere enn beholdningen i {ticker}")
                    basis_sold=h["basis"] if units==h["qty"] else money(h["basis"]*units/h["qty"])
                    cash+=notional-fee
                    realized+=notional-fee-basis_sold
                    h["qty"]-=units
                    h["basis"]-=basis_sold
                else:
                    raise ValueError("Ukjent handling")
        if cash<0:
            raise ValueError("Ikke nok kontanter til handelen eller uttaket")
    return {"cash":cash,"net_deposits":deposits,"realized":realized,"dividends":distributions,
            "fees":total_fees,"holdings":{s:h for s,h in holdings.items() if h["qty"]>0}}

def earliest_event_date(p):
    days=[_day(p["start_date"])]
    if p["events"]: days.append(_day(p["events"][-1]["date"]))
    if p["snapshots"]: days.append(_day(p["snapshots"][-1]["timestamp"]))
    return max(days)

def add_event(portfolio, action, day, ticker=None, units=0, price=0, fee=0,
              amount=0, ratio=1, horizon=""):
    """Return a new ledger, never mutate persisted input or rewrite old snapshots."""
    p=deepcopy(portfolio)
    if action not in ACTIONS:
        raise ValueError("Ukjent handling")
    if len(p["events"])>=MAX_EVENTS:
        raise ValueError("Maks antall registreringer er nådd")
    day=_day(day)
    if not earliest_event_date(p)<=day<=date.today():
        raise ValueError("Dato må være kronologisk og ikke i fremtiden")
    ev={"id":str(uuid4()),"date":str(day),"logged_at":utc_now(),"action":action}
    if action in ("Innskudd","Uttak","Utbytte"):
        amount=money(amount)
        if amount<=0: raise ValueError("Beløp må være positivt")
        ev["amount"]=str(amount)
        if action=="Utbytte" and ticker:
            ev["ticker"]=_ticker(ticker)
    elif action=="Splitt":
        ev["ticker"]=_ticker(ticker)
        ratio=_dec(ratio)
        if ratio<=0 or ratio>10000:
            raise ValueError("Ugyldig splittforhold")
        ev["ratio"]=str(ratio)
    else:
        ev["ticker"]=_ticker(ticker)
        units,price,fee=qty(units),money(price),money(fee)
        if units<=0 or price<=0 or fee<0 or money(units*price)<=0:
            raise ValueError("Antall og kurs må være positive, og kostnad kan ikke være negativ")
        ev.update(qty=str(units),price=str(price),fee=str(fee),horizon=str(horizon)[:100])
    p["events"].append(ev)
    balance(p)  # refuse overspending or overselling atomically
    return p

def from_proposal(name,trades,capital):
    """Paper-only conversion of hypothetical proposal; no execution implied."""
    today=date.today()
    p=new_portfolio(name,"Papirportefølje",capital,today)
    if trades.empty: raise ValueError("Forslaget er tomt")
    for row in trades.to_dict("records"):
        p=add_event(p,"Kjøp",today,ticker=row["Ticker"],units=int(row["Antall"]),
                    price=row["Referansekurs NOK"],fee=row["Kostnad NOK"],
                    horizon=row["Tidshorisont"])
    return p

def quote_symbols(tickers):
    symbols=list(dict.fromkeys(tickers))
    for s in tickers:
        c=ASSETS[_ticker(s)][2]
        if c in FX_CROSS: symbols.extend([FX["USD"],FX_CROSS[c]])
        elif c in FX: symbols.append(FX[c])
    return list(dict.fromkeys(symbols))

def mark_to_nok(quotes,tickers,as_of=None):
    """One mark per ticker from a recent unadjusted daily close and matching FX."""
    today=pd.Timestamp(as_of or date.today()).normalize()
    marks={}
    for s in tickers:
        _ticker(s)
        if s not in quotes: raise ValueError(f"Mangler dagskurs for {s}")
        series=clean(quotes[s])
        series=series[(series>0)&(series.index<today)]
        if series.empty or (today-series.index[-1]).days>7:
            raise ValueError(f"Mangler fersk avsluttet dagskurs for {s}")
        day=series.index[-1]
        factor=fx_factor(quotes,s,pd.DatetimeIndex([day]))
        if factor is None or not math.isfinite(float(factor.iloc[0])) or factor.iloc[0]<=0:
            raise ValueError(f"Mangler valutakurs for {s}")
        price=float(series.iloc[-1])*float(factor.iloc[0])
        if not math.isfinite(price) or price<=0:
            raise ValueError(f"Ugyldig NOK-kurs for {s}")
        marks[s]={"price":str(money(price)),"date":str(day.date())}
    return marks

def capture(portfolio,marks,timestamp=None):
    """Append a complete as-of snapshot. Any missing mark aborts the whole update."""
    p=deepcopy(portfolio)
    if len(p["snapshots"])>=MAX_SNAPSHOTS:
        raise ValueError("Maks antall verdioppdateringer er nådd")
    b=balance(p); holdings=[]
    invested=ZERO
    open_gain=ZERO
    timestamp=timestamp or utc_now()
    try:
        stamp=datetime.fromisoformat(timestamp)
        if stamp.tzinfo is None: raise ValueError
    except (ValueError,TypeError):
        raise ValueError("Ugyldig oppdateringstidspunkt")
    if p["snapshots"] and stamp<datetime.fromisoformat(p["snapshots"][-1]["timestamp"]):
        raise ValueError("Oppdatering må være kronologisk")
    for s,h in b["holdings"].items():
        if s not in marks: raise ValueError(f"Mangler kurs for {s}; historikken er uendret")
        mark=marks[s]
        price=money(mark["price"]); day=_day(mark["date"])
        if price<=0 or not 0<(stamp.date()-day).days<=7:
            raise ValueError(f"Ugyldig eller foreldet kurs for {s}")
        value=money(h["qty"]*price)
        gain=value-h["basis"]
        invested+=value
        open_gain+=gain
        holdings.append({"ticker":s,"qty":str(h["qty"]),"horizon":h["horizon"],
                         "basis":str(h["basis"]),"price":str(price),"quote_date":str(day),
                         "value":str(value),"gain":str(gain)})
    total=b["cash"]+invested
    snapshot={"timestamp":timestamp,"event_count":len(p["events"]),"cash":str(b["cash"]),
              "invested":str(invested),"value":str(total),"net_deposits":str(b["net_deposits"]),
              "profit":str(total-b["net_deposits"]),"realized":str(b["realized"]),
              "unrealized":str(open_gain),"dividends":str(b["dividends"]),"fees":str(b["fees"]),
              "holdings":holdings}
    p["snapshots"].append(snapshot)
    return p
