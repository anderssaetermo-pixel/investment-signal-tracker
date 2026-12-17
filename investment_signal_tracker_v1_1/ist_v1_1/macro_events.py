"""Indirect macro-event hypotheses. No calibrated trade probabilities."""
import re
from datetime import datetime, timezone, timedelta
from event_engine import folded, parse_time, safe_url

# Direct producer exposure only; integrated/refining/shipping effects are ambiguous.
EXPOSURES = dict.fromkeys(("EQNR.OL","AKRBP.OL","VAR.OL","BNOR.OL","DNO.OL",
                          "XOM","CVX","COP","EOG","TTE.PA","ENI.MI","SHEL.L","BP.L","WDS.AX",
                          "BZ=F","CL=F","USO"),1)
EXPOSURES["NAS.OL"]=-1
QUERY = '("Strait of Hormuz" OR "Hormuz Strait" OR "Hormuzstredet")'

def classify_hormuz(title):
    t = folded(title)
    if "hormuz" not in t or "?" in t:
        return None
    if re.search(r"\b(may|might|could|would|if|threat\w*|fear\w*|risk\w*|reportedly|denies|not|never|kan|truer|frykt\w*|ikke|dersom|mulig)\b", t):
        return None
    closed = bool(re.search(r"\b(closed|closes|closure|shut|blocks|blocked|blockade|stengt|stenger|blokker\w*)\b", t))
    opened = bool(re.search(r"\b(reopen\w*|opens|opened|lift\w*|gjenåpn\w*|åpnet|åpner)\b", t))
    if closed == opened:
        return None
    return 1 if closed else -1

def hypotheses(items, now=None):
    now = now or datetime.now(timezone.utc)
    rows = []
    seen = set()
    for item in items:
        title = str(item.get("title", ""))[:300]
        stamp = parse_time(item.get("seendate"))
        url = safe_url(item.get("url"))
        direction = classify_hormuz(title)
        key = folded(title)
        if not direction or not stamp or not url or key in seen or not timedelta(0) <= now-stamp <= timedelta(days=3):
            continue
        seen.add(key)
        rows.append({"Tittel": title, "Kilde": str(item.get("domain","Ukjent")), "Først sett UTC": stamp.isoformat(), "Lenke": url, "Oljehypotese": direction})
    return rows

def fetch_hormuz():
    import event_engine as e
    import time
    with e.GDELT_LOCK:
        elapsed = time.monotonic()-e._last_gdelt
        if elapsed < 5:
            time.sleep(5-elapsed)
        e._last_gdelt = time.monotonic()
        data = e.get_json(e.GDELT_URL, {"query":QUERY,"mode":"artlist","format":"json","maxrecords":50,"timespan":"3d","sort":"datedesc"})
    if not isinstance(data,dict) or not isinstance(data.get("articles"),list):
        raise ValueError("Ingen gyldig artikkelliste fra GDELT")
    return hypotheses(data["articles"])

def exposure_rows(events, prices=None):
    directions = {r["Oljehypotese"] for r in events}
    if len(directions)!=1:
        return []
    direction = directions.pop()
    def move(symbol):
        if prices is None or symbol not in prices:
            return None
        s = prices[symbol].dropna()
        return float(s.iloc[-1]/s.iloc[-2]-1) if len(s)>=2 and s.iloc[-2]>0 else None
    oil = move("BZ=F")
    return [{"Ticker":s,"Hypotese":"Positiv" if direction*sign>0 else "Negativ",
             "Brent siste dagsendring":oil,"Aksje siste dagsendring":move(s),
             "Status":"Uvalidert hendelseshypotese"} for s,sign in EXPOSURES.items()]
