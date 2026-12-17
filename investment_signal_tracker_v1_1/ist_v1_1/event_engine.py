"""On-demand, no-key news surveillance. Headline heuristics, not forecasts."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from datetime import datetime, timezone, timedelta
from urllib.parse import urlencode, urlsplit, urlunsplit, parse_qsl
from urllib.request import Request, urlopen
import json
import re
import threading
import time
import unicodedata
from tracker import ASSETS

GDELT_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
GDELT_LOCK = threading.Lock()
_last_gdelt = 0.0
ALIASES = {
    "BP.L": ("BP plc","BP shares","BP stock","British Petroleum"),
    "SHEL.L": ("Shell plc","Shell shares","Shell stock","Shell oil"),
    "ODF.OL": ("Odfjell SE","Odfjell Tankers"),
    "ENTRA.OL": ("Entra ASA","Entra eiendom","Entra-aksjen"),
    "EQNR.OL": ("Equinor",), "AKRBP.OL": ("Aker BP",), "VAR.OL": ("Vår Energi","Var Energi"),
    "MOWI.OL": ("Mowi",), "SALM.OL": ("SalMar",), "LSG.OL": ("Lerøy Seafood","Leroy Seafood"),
    "BAKKA.OL": ("Bakkafrost",), "AUSS.OL": ("Austevoll Seafood",),
    "GSF.OL": ("Grieg Seafood",), "NHY.OL": ("Norsk Hydro",), "YAR.OL": ("Yara International","Yara"),
    "AAPL": ("Apple Inc","Apple stock","Apple shares","iPhone maker Apple"),
    "META": ("Meta Platforms","Meta stock","Meta shares"), "GOOGL": ("Alphabet Inc","Google parent Alphabet","Alphabet stock"),
    "V": ("Visa Inc","Visa stock","Visa shares"), "CAT": ("Caterpillar Inc","Caterpillar stock"),
    "AA": ("Alcoa",), "TSLA": ("Tesla",), "AMZN": ("Amazon.com","Amazon stock","Amazon shares"),
    "TGS.OL": ("TGS ASA","TGS seismic"), "AKER.OL": ("Aker ASA","Aker shares"),
    "FRO.OL": ("Frontline shipping","Frontline Ltd"), "DBA": ("Invesco DB Agriculture Fund","agricultural commodity"),
    "UNG": ("natural gas futures","US natural gas"), "NG=F": ("natural gas futures","US natural gas"),
    "CL=F": ("WTI crude oil","US crude oil"), "BZ=F": ("Brent crude oil","Brent oil"),
    "ZW=F": ("wheat futures","wheat crop","wheat harvest"), "ZC=F": ("corn futures","corn crop","maize harvest"),
    "ZS=F": ("soybean futures","soybean crop","soybean harvest"), "KC=F": ("coffee futures","coffee harvest","coffee crop"),
    "CC=F": ("cocoa futures","cocoa harvest","cocoa crop"), "SB=F": ("sugar futures","sugar harvest","sugar crop"),
    "HG=F": ("copper futures","copper prices"), "GC=F": ("gold futures","gold prices"),
    "SI=F": ("silver futures","silver prices"), "PL=F": ("platinum futures","platinum prices"),
    "USO": ("WTI crude oil","US crude oil"), "GLD": ("gold prices","gold futures"),"SLV":("silver prices","silver futures"),
    "DBC":("commodity prices","commodity futures"), "SPY":("S&P 500","S and P 500"),"VT":("global stock markets","world stock markets"),
    "DNO.OL":("DNO ASA","DNO oil"),"DNB.OL":("DNB Bank","DNB ASA"),"KOG.OL":("Kongsberg Gruppen","Kongsberg Group"),
    "SATS.OL":("SATS ASA","SATS fitness"),"AUTO.OL":("AutoStore",),"TOM.OL":("Tomra",),
}
# Conservative explicit phrases. General sector/geopolitics are context only.
RULES = [
    ("Godkjenning", 2, r"\b(receives? fda approval|wins? regulatory approval|får markedsføringstillatelse)\b"),
    ("Godkjenning", -2, r"\b(fda rejects|regulator rejects|avslag på markedsføringstillatelse)\b"),
    ("Driftsavvik / hendelse", 1, r"\b(resumes production|restarts production|gjenopptar produksjonen)\b"),
    ("Analytikerendring", 1, r"\b(upgraded to buy|raises? price target|hever kursmålet|oppgraderer til kjøp)\b"),
    ("Analytikerendring", -1, r"\b(downgraded to sell|cuts? price target|senker kursmålet|nedgraderer til salg)\b"),
    ("Utbytte", 1, r"\b(raises? dividend|dividend hike|øker utbyttet|høyere utbytte)\b"),
    ("Utbytte", -1, r"\b(cuts? dividend|suspends? dividend|kutter utbyttet|stanser utbytte)\b"),
    ("Kontrakt / ordre", -1, r"\b(loses? contract|contract cancelled|mister kontrakt|kansellerer kontrakt)\b"),
    ("Resultatvarsel / nedjustering", -2, r"\b(profit warning|cuts? (?:full.year )?(?:guidance|outlook|forecast)|lowers? (?:guidance|outlook)|miss(?:es|ed) (?:earnings|estimates|expectations)|nedjuster\w*|resultatvarsel|svakere enn ventet)\b"),
    ("Oppjustert forventning / resultat", 2, r"\b(raises? (?:full.year )?(?:guidance|outlook|forecast)|upgrades? guidance|beats? (?:earnings|estimates|expectations)|above expectations|oppjuster\w*|bedre enn ventet)\b"),
    ("Kontrakt / ordre", 1, r"\b(wins? (?:a |new |major )?contract|awarded (?:a |new |major )?contract|secures? (?:a |new )?contract|contract award|tildelt (?:en )?kontrakt|vinner (?:en )?kontrakt|inngår (?:en )?kontrakt)\b"),
    ("Tilbakekjøp", 1, r"\b(share buyback|stock buyback|repurchase program(?:me)?|tilbakekjøp(?:sprogram)?)\b"),
    ("Finansiering / utvanning", -1, r"\b(equity offering|share issue|rights issue|capital raise|dilution|emisjon|rettet emisjon|kapitalinnhenting)\b"),
    ("Driftsavvik / hendelse", -2, r"\b(production halt|production shutdown|plant shutdown|cyberattack|recall|bankruptcy|insolven\w*|produksjonsstans|driftsstans|konkurs|cyberangrep|tilbakekalling)\b"),
    ("Oppkjøp / transaksjon", 0, r"\b(acquisition|takeover|merger|oppkjøp|fusjon|bud på)\b"),
    ("Resultat / rapport", 0, r"\b(quarterly results|earnings report|quarterly report|resultatrapport|kvartalsrapport|kvartalsresultat)\b"),
    ("Rente / makro", 0, r"\b(rate cut|rate hike|interest rates|inflation|rentekutt|renteheving|inflasjon|central bank)\b"),
    ("Vær / råvare / geopolitikk", 0, r"\b(drought|flood\w*|hurricane|storm\w*|heatwave|oil price\w*|tariffs?|sanctions?|tørke|flom|oljepris\w*|sanksjon\w*)\b"),
]

@dataclass(frozen=True)
class Article:
    title: str
    url: str
    source: str
    timestamp: str
    time_kind: str
    provider: str
    matched: bool
    category: str
    direction: int | None
    label: str

def folded(s):
    return " ".join(unicodedata.normalize("NFKC",str(s)).casefold().split())

def aliases(symbol):
    if symbol not in ASSETS:
        raise ValueError("Velg et instrument i det kuraterte universet.")
    return ALIASES.get(symbol,(ASSETS[symbol][0],))

def query_for(symbol):
    # All text comes from a curated local map, never from a fetched headline.
    terms = [re.sub(r'[^\w .&-]', ' ', a).strip() for a in aliases(symbol)]
    terms = ['"' + a + '"' for a in terms if len(a) >= 3]
    if not terms:
        raise ValueError("Ingen entydig navnemapping.")
    return terms[0] if len(terms)==1 else "("+" OR ".join(terms)+")"

def match_title(title,symbol):
    text=folded(title)
    return any(re.search(r"(?<!\w)"+re.escape(folded(a))+r"(?!\w)",text) for a in aliases(symbol))

def classify(title):
    text=folded(title)
    # Questions, speculative predictions, denial and negation are not verified events.
    if "?" in text or re.search(r"\b(may|could|might|if|would|reportedly|fears?|no|uten|frykter|dersom|unngår|avoids?|rumou?r|denies|no longer|not|kan|mulig|rykte\w*|avviser|ikke)\b",text):
        return "Ubekreftet / kontekst", None, "Uklart"
    if (re.search(r"\b(buyback|repurchase|tilbakekjøp\w*)\b",text) and
            re.search(r"\b(status|ongoing|transactions?|weekly|update|progress|completed|completion|tranche|transje|gjennomført|oppdatering|ukentlig|avsluttet|fullført|løpende)\b",text)):
        return "Pågående tilbakekjøp",0,"Kontekst"
    hits=[(name,n) for name,n,pat in RULES if re.search(pat,text,re.I)]
    if not hits: return "Øvrig omtale",None,"Uklart"
    signs={n>0 for _,n in hits if n}
    if len(signs)>1: return " / ".join(dict.fromkeys(n for n,_ in hits)),None,"Blandet"
    name,score=max(hits,key=lambda x:abs(x[1]))
    return name,score,"Mulig positiv" if score>0 else "Mulig negativ" if score<0 else "Kontekst"

def safe_url(value):
    try:
        p=urlsplit(str(value))
        if p.scheme not in ("https","http") or not p.hostname or p.username or p.password: return None
        # Keep essential query parameters, omit common tracking parameters and fragments.
        qs=urlencode([(k,v) for k,v in parse_qsl(p.query,keep_blank_values=True) if not k.lower().startswith("utm_") and k.lower() not in {"fbclid","gclid","guccounter"}])
        return urlunsplit((p.scheme,p.netloc,p.path,qs,""))
    except (ValueError,TypeError): return None

def parse_time(value):
    try:
        if isinstance(value,(int,float)): return datetime.fromtimestamp(value,tz=timezone.utc)
        s=str(value).strip()
        if re.fullmatch(r"\d{8}T\d{6}Z",s): return datetime.strptime(s,"%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        d=datetime.fromisoformat(s.replace("Z","+00:00"))
        return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)
    except (ValueError,TypeError,OverflowError,OSError): return None

def article(symbol,title,url,source,ts,time_kind,provider):
    title=str(title or "").strip()[:300]
    url=safe_url(url); stamp=parse_time(ts)
    if not url or not title: return None
    match=match_title(title,symbol)
    category,direction,label=classify(title) if match else ("Søketreff – ikke bekreftet i tittel",None,"Uklart")
    return Article(title,url,str(source or "Ukjent")[:100],stamp.isoformat() if stamp else "",time_kind,provider,match,category,direction,label)

def unpack_gdelt(payload,symbol):
    if not isinstance(payload,dict) or "articles" not in payload: raise ValueError("GDELT returnerte ikke en artikkelliste.")
    items=payload["articles"]
    if not isinstance(items,list): raise ValueError("Uventet artikkelformat fra GDELT.")
    return [a for e in items[:50] if isinstance(e,dict) and (a:=article(symbol,e.get("title"),e.get("url"),e.get("domain"),e.get("seendate"),"Først sett (UTC)","GDELT"))]

def unpack_yahoo(items,symbol):
    out=[]
    for e in items[:25]:
        if not isinstance(e,dict): continue
        a=e.get("content",e)
        if not isinstance(a,dict): continue
        def geturl(key):
            x=a.get(key); return x.get("url") if isinstance(x,dict) else None
        prov=a.get("provider"); prov=prov.get("displayName") if isinstance(prov,dict) else None
        row=article(symbol,a.get("title"),geturl("canonicalUrl") or geturl("clickThroughUrl") or a.get("link"),prov or a.get("publisher"),a.get("pubDate") or a.get("providerPublishTime"),"Publisert (UTC)","Yahoo Finance")
        if row: out.append(row)
    return out

def merge_articles(groups,days=7,now=None):
    now=now or datetime.now(timezone.utc); cutoff=now-timedelta(days=days)
    seen_urls=set(); seen_titles=set(); out=[]
    flat=[a for group in groups for a in group]
    # Prefer reported publication timestamp over GDELT's observation timestamp.
    flat.sort(key=lambda a:(a.provider!="Yahoo Finance",not bool(a.timestamp),a.title))
    for a in flat:
        d=parse_time(a.timestamp)
        if d is not None and (d<cutoff or d>now): continue
        key=re.sub(r"[^\w]+"," ",folded(a.title)).strip()
        if a.url in seen_urls or key in seen_titles: continue
        seen_urls.add(a.url);seen_titles.add(key);out.append(a)
    return sorted(out,key=lambda a:a.timestamp,reverse=True)

def summary(articles,now=None):
    now=now or datetime.now(timezone.utc)
    evidence=[a for a in articles if a.matched and a.direction not in (None,0) and (stamp:=parse_time(a.timestamp)) is not None and stamp<=now]
    # Average signed heuristic points, exponential age weighting. Not a probability.
    weights=[2**(-max(0,(now-parse_time(a.timestamp)).total_seconds()/86400)/3) for a in evidence]
    score=50*sum(a.direction*w for a,w in zip(evidence,weights))/sum(weights) if weights else None
    return {"articles":len(articles),"matched":sum(a.matched for a in articles),"positive":sum(a.direction is not None and a.direction>0 for a in evidence),
            "negative":sum(a.direction is not None and a.direction<0 for a in evidence),"classified":len(evidence),"score":score}

def get_json(url,params=None,timeout=18,max_bytes=3_000_000):
    if params: url+="?"+urlencode(params)
    request=Request(url,headers={"User-Agent":"InvestmentSignalTracker/4.3 (personal research)","Accept":"application/json"})
    with urlopen(request,timeout=timeout) as response:
        data=response.read(max_bytes+1)
    if len(data)>max_bytes: raise ValueError("For stort svar fra datakilden.")
    return json.loads(data)

def fetch_gdelt(symbol,days):
    global _last_gdelt
    # Public no-key endpoint only. Global minimum interval across sessions, no retry storms.
    with GDELT_LOCK:
        elapsed=time.monotonic()-_last_gdelt
        if elapsed<5.0: time.sleep(5.0-elapsed)
        _last_gdelt=time.monotonic()
        data=get_json(GDELT_URL,{"query":query_for(symbol),"mode":"artlist","format":"json","maxrecords":40,"timespan":f"{days}d","sort":"datedesc"})
    return unpack_gdelt(data,symbol)

def fetch_yahoo(symbol):
    import yfinance as yf
    return unpack_yahoo(yf.Ticker(symbol).get_news(count=15) or [],symbol)
