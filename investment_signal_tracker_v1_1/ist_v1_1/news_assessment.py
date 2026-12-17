"""Experimental forward-looking ranking, deliberately separate from fitted probabilities."""
from datetime import datetime, timezone, timedelta
from functools import lru_cache
from math import tanh
import re

import event_engine as e
from tracker import ASSETS
from macro_events import classify_hormuz, EXPOSURES
from market_news import discover, scan, fetch_group

# Search vocabulary, transmission channel, positive and inverse exposures.
CHANNELS = {
    "Olje": (("Brent crude","oil prices","oljeprisen","Strait of Hormuz","Hormuzstredet"),
             {s:v for s,v in EXPOSURES.items() if s in ASSETS}),
    "Laks": (("lakseprisen","lakseprisene","salmon prices"),
             {s:1 for s,a in ASSETS.items() if a[3]=="Sjømat"}),
    "Gass": (("natural gas prices","gassprisen","gassprisene"),
             {"EQNR.OL":1,"SHEL.L":1,"NG=F":1,"YAR.OL":-1,"VAR.OL":1,"TTE.PA":1,"ENI.MI":1,"WDS.AX":1}),
    "Metaller": (("copper prices","kobberprisen"),
                  dict.fromkeys(("FCX","BHP.AX","RIO.L","RIO.AX","GLEN.L","HG=F"),1)),
    "Gull": (("gold prices","gullprisen"),dict.fromkeys(("NEM","GLD","GC=F"),1)),
    "Kaffe": (("coffee prices","kaffeprisen"),{"KC=F":1,"SBUX":-1,"NESN.SW":-1}),
    "Aluminium": (("aluminium prices","aluminum prices","aluminiumsprisen","aluminiumsprisene"),
                    {"NHY.OL":1,"AA":1,"RIO.L":1,"RIO.AX":1}),
    "Gjødsel": (("fertilizer prices","urea prices","gjødselprisene","gjødselprisen"),
                {"YAR.OL":1,"CF":1,"MOS":1}),
    "Tankfrakt": (("crude tanker rates","vlcc rates","tankratene","vlcc-ratene"),{"FRO.OL":1}),
    "Produkttank": (("product tanker rates","produkttankratene"),{"HAFNI.OL":1}),
    "Bilfrakt": (("car carrier rates","bilfraktratene"),{"HAUTO.OL":1,"WAWI.OL":1}),
    "Offshorefartøy": (("offshore vessel rates","psv rates","psv-ratene","offshoreratene"),
                      {"DOFG.OL":1,"SOFF.OL":1}),
    "Borerigger": (("drilling rig dayrates","rig dayrates","riggratene"),{"ODL.OL":1}),
    "Forsvar": (("defence spending","defense spending","forsvarsutgiftene","forsvarsbudsjettene"),
                {"KOG.OL":1}),
    "Silisium": (("silicon prices","ferrosilicon prices","silisiumprisen"),{"ELK.OL":1}),
    "Halvledere": (("semiconductor sales","chip sales","halvledersalget"),
                  dict.fromkeys(("NVDA","AMD","AVGO","NOD.OL","005930.KS","000660.KS"),1)),
    "Jernmalm": (("iron ore prices","jernmalmprisen"),
                 dict.fromkeys(("BHP.AX","RIO.L","RIO.AX","FMG.AX","AAL.L"),1)),
    "Byggekostnader": (("byggekostnadene","byggekostnader"),{"VEI.OL":-1,"AFG.OL":-1}),
    "Norsk boligbygging": (("boligbyggingen","boligbygginga"),{"VEI.OL":1,"AFG.OL":1,"MULTI.OL":1}),
}
UP = r"(?:rise|rises|rose|jump|jumps|surge|surges|climb|climbs|stiger|øker|hopper|skyter i været|steg|økte|klatrer|surged|jumped|climbed|increased|increase|increases)"
DOWN = r"(?:fall|falls|fell|drop|drops|slump|slumps|slide|slides|faller|synker|stuper|falt|sank|dropped|declined|decline|declines)"
UNCERTAIN = r"\b(plans?|planned|propos\w*|planlegger|foreslår|forslag|no|might|risk|risks|reportedly|predicted|set to|ventet|anslår|usikker|may|could|would|will|if|forecast\w*|expected|denies|rumou?r\w*|not|never|kan|skal|ventes|dersom|ikke|mulig\w*|avviser|frykter|rykte\w*)\b"


@lru_cache(maxsize=4096)
def channel_event(title):
    t=e.folded(title)
    if "?" in t or re.search(UNCERTAIN,t):
        return None
    if "hormuz" in t:
        d=classify_hormuz(title)
        if d and not re.search(DOWN if d>0 else UP,t):
            return "Olje",d
        return None
    if bool(re.search(r'\b'+UP+r'\b',t)) == bool(re.search(r'\b'+DOWN+r'\b',t)):
        return None
    matches=set()
    for channel,(terms,_) in CHANNELS.items():
        for term in terms:
            m=re.search(r'\b'+re.escape(e.folded(term))+r'\s+('+UP+'|'+DOWN+r')\b',t)
            if m:
                matches.add((channel,1 if re.fullmatch(UP,m[1]) else -1))
    if len(matches)!=1:
        return None
    event=next(iter(matches))
    if event[0]=="Halvledere":
        if owners(title) or not re.search(r"\b(global|worldwide|globale|globalt|verdensbasis)\b",t):
            return None
    if event[0]=="Forsvar" and not re.search(r"\b(nato|norway|norwegian|norge|norske|european|europeiske)\b",t):
        return None
    return event


@lru_cache(maxsize=4096)
def owners(title):
    return {ASSETS[s][0] for s in ASSETS if ASSETS[s][1] not in ("ETF","Råvarer")
            and e.match_title(title,s)}


def collect(symbols, fetch=fetch_group, progress=None):
    symbols=tuple(dict.fromkeys(s for s in symbols if s in ASSETS))
    result=scan(symbols,fetch=fetch,progress=(lambda x:progress(.8*x)) if progress else None)
    for r in result.values():
        r["indirect"]=[]
        r["channels"]=[]
    requests=[]
    for local in (True,False):
        terms=[term for names,mapping in CHANNELS.values() if mapping.keys() & set(symbols)
               for term in names if (" " not in term)==local]
        group=[]
        for term in dict.fromkeys(terms):
            quoted='"'+term+'"'
            if group and (len(group)>=8 or len(" OR ".join(group+[quoted]))>213):
                requests.append(("("+" OR ".join(group)+")",local))
                group=[]
            group.append(quoted)
        if group:
            requests.append(("("+" OR ".join(group)+")",local))
    seen=set()
    for items,status in discover(requests,fetch=fetch):
        for r in result.values():
            r["channels"].append(status[-1])
        for item in items:
            if not isinstance(item,dict):
                continue
            title=str(item.get("title") or "")[:300]
            event=channel_event(title)
            url=e.safe_url(item.get("url"))
            stamp=e.parse_time(item.get("seendate"))
            if not event or not stamp or not url:
                continue
            key=(event,url,title,stamp)
            if key in seen:
                continue
            seen.add(key)
            channel,d=event
            for s,sign in CHANNELS[channel][1].items():
                if s in result:
                    result[s]["indirect"].append((channel,d*sign,title,stamp,url,str(item.get("domain") or "Ukjent")))
    if progress:
        progress(1.)
    return result


def impact(symbol, result, now):
    if not result:
        return 0., "Ikke skannet", []
    evidence={}
    def add(channel, strength, title, ts, url, source, kind):
        if not ts or not timedelta(0)<=now-ts<=timedelta(hours=72):
            return
        if channel in ("Oppjustert forventning / resultat","Resultatvarsel / nedjustering"):
            channel="Resultat / guiding"
        key=(kind,channel,1 if strength>0 else -1)
        # Retain earliest observation for each event type and sign.
        if key in evidence and evidence[key]["UTC"]<=ts.isoformat():
            return
        value=strength*2**(-(now-ts).total_seconds()/86400)
        evidence[key]=dict(Type=kind,Driver=channel,Tittel=title,UTC=ts.isoformat(),
                           Kilde=source,Lenke=url,Bidrag=value)
    for a in result["articles"]:
        if (not a.matched or not a.direction or len(owners(a.title))>1 or
                channel_event(a.title) or "?" in a.title):
            continue
        add(a.category,a.direction/2,a.title,e.parse_time(a.timestamp),a.url,a.source,"Direkte")
    for channel,d,title,ts,url,source in result.get("indirect",[]):
        add(channel,d*.35,title,ts,url,source,"Indirekte")
    rows=list(evidence.values())
    if not rows:
        if result["status"][-1][2] is None:
            return 0., "Kildefeil", []
        return 0., "Ingen retning" if result["articles"] else "Ingen treff", []
    # Conflicting accounts of the same kind do not identify direction.
    for row in rows:
        if any(r["Driver"]==row["Driver"] and r["Bidrag"]*row["Bidrag"]<0 for r in rows):
            row["Konflikt"]=True
    for row in rows:
        if row.get("Konflikt"):
            row["Bidrag"]=0.
    net=sum(r["Bidrag"] for r in rows)
    return net/(1+sum(abs(r["Bidrag"]) for r in rows)), ("Positiv" if net>0 else "Negativ" if net<0 else "Blandet"),rows


def assess(rank, results, limit=15, now=None):
    now=now or datetime.now(timezone.utc)
    if not 0<=limit<=25:
        raise ValueError("Ugyldig nyhetsvekt")
    frame=rank.copy()
    details={}
    for s in frame.Ticker:
        details[s]=impact(s,results.get(s),now)
    frame["Teknisk"]=frame.Score.map(lambda x:100*tanh(x))
    frame["Nyhetsbilde"]=frame.Ticker.map(lambda s:details[s][1])
    frame["Nyhetspoeng"]=frame.Ticker.map(lambda s:limit*details[s][0])
    frame["Samlet"]=(frame.Teknisk+frame.Nyhetspoeng).clip(-100,100)
    frame["Utsikt"]=frame.Samlet.map(lambda x:"Opp" if x>=10 else "Ned" if x<=-10 else "Uavklart")
    for s,(_,_,rows) in details.items():
        divisor=1+sum(abs(row["Bidrag"]) for row in rows)
        for row in rows:
            row["Poeng"]=round(limit*row["Bidrag"]/divisor,3)
    return frame,{s:d[2] for s,d in details.items()}
