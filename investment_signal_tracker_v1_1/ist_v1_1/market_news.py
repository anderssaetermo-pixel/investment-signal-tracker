"""Market-wide discovery. Queries contain curated names only."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree
import re
import time

import event_engine as e


def query_for_group(group):
    terms = list(dict.fromkeys(term for _, names in group for term in names))
    return terms[0] if len(terms) == 1 else "(" + " OR ".join(terms) + ")"


def batches(symbols, max_chars=215, max_names=8):
    group = []
    for symbol in dict.fromkeys(symbols):
        names = re.findall(r'"[^"]+"', e.query_for(symbol))
        entry = (symbol, names)
        if group and (len(group) >= max_names or
                      len(query_for_group(group + [entry])) > max_chars):
            yield group
            group = []
        group.append(entry)
    if group:
        yield group


def parse_rss(raw):
    if len(raw) > 3000000 or b'<!DOCTYPE' in raw.upper():
        raise ValueError("Ugyldig RSS")
    channel = ElementTree.fromstring(raw).find("channel")
    if channel is None:
        raise ValueError("Mangler RSS-kanal")
    rows = []
    for item in channel.findall("item"):
        source = item.findtext("source") or "Ukjent"
        title = (item.findtext("title") or "").removesuffix(" - " + source)
        try:
            stamp = parsedate_to_datetime(item.findtext("pubDate") or "")
            if stamp.tzinfo is None:
                continue
        except (TypeError, ValueError, OverflowError):
            continue
        rows.append(dict(title=title, url=item.findtext("link"), domain=source,
                         seendate=stamp.isoformat()))
    if not rows and channel.find("item") is not None:
        raise ValueError("Ugyldige tidsstempler")
    return rows


def fetch_group(provider, query, days, norwegian):
    if provider == "Google News":
        region = ("no", "NO", "NO:no") if norwegian else ("en-US", "US", "US:en")
        params = dict(q=f"{query} when:{days}d", hl=region[0], gl=region[1], ceid=region[2])
        req = Request("https://news.google.com/rss/search?" + urlencode(params),
                      headers={"User-Agent": "InvestmentSignalTracker/4.13.1"})
        with urlopen(req, timeout=7) as response:
            return parse_rss(response.read(3000001))
    with e.GDELT_LOCK:
        time.sleep(max(0, 5 - (time.monotonic() - e._last_gdelt)))
        e._last_gdelt = time.monotonic()
        data = e.get_json(e.GDELT_URL, dict(query=query, mode="artlist", format="json",
                          maxrecords=250, timespan=f"{days}d", sort="datedesc"), timeout=8)
    if not isinstance(data, dict) or not isinstance(data.get("articles"), list):
        raise ValueError("Ugyldig GDELT-svar")
    return data["articles"]


def discover(requests, days=3, fetch=fetch_group, progress=None, failed=None):
    failed = {} if failed is None else failed
    for i, (query, norwegian) in enumerate(requests):
        attempts = []
        for provider, limit in (("Google News", 100), ("GDELT", 250)):
            if failed.get(provider, 0) >= 2:
                attempts.append((provider, "Pauset etter feil", None))
                continue
            try:
                items = fetch(provider, query, days, norwegian)
            except Exception as exc:
                failed[provider] = 2 if getattr(exc, "code", None) == 429 else failed.get(provider, 0)+1
                attempts.append((provider, "Utilgjengelig", None))
                continue
            failed[provider] = 0
            attempts.append((provider, "Treffgrense" if len(items)>=limit else "OK", len(items)))
            yield items, attempts
            break
        else:
            yield [], attempts
        if progress:
            progress((i+1)/len(requests))


def refined(groups, days, fetch, progress):
    """Split saturated groups once. Retain initial results even if the retry fails."""
    failed={}
    queries=[(query_for_group(g),local) for g,local in groups]
    for i, ((group,local),(items,status)) in enumerate(zip(
            groups,discover(queries,days,fetch,failed=failed),strict=True)):
        if status[-1][1]=="Treffgrense" and len(group)>1:
            mid=len(group)//2
            for half in (group[:mid],group[mid:]):
                q=query_for_group(half)
                more,extra=next(discover([(q,local)],days,fetch,failed=failed))
                if extra[-1][2] is not None:
                    yield half,[(items,status[-1][0]),(more,extra[-1][0])],status+extra
                else:
                    yield half,[(items,status[-1][0])],status+extra+[status[-1]]
        else:
            yield group,[(items,status[-1][0])],status
        if progress:
            progress((i+1)/len(groups))


def scan(symbols, days=3, progress=None, fetch=fetch_group):
    symbols = list(dict.fromkeys(symbols))
    groups = [(g, local) for local in (True, False)
              for g in batches(s for s in symbols if (e.ASSETS[s][1]=="Oslo Børs")==local)]
    results = {}
    for group, feeds, status in refined(groups,days,fetch,progress):
        for symbol, _ in group:
            articles = []
            for items,provider in feeds:
                kind = "Publisert" if provider == "Google News" else "Først sett"
                for item in items:
                    if not isinstance(item, dict) or not e.match_title(item.get("title"), symbol):
                        continue
                    a = e.article(symbol, item.get("title"), item.get("url"), item.get("domain"),
                                  item.get("seendate"), kind, provider)
                    if a and a.timestamp and a.matched:
                        articles.append(a)
            unique = e.merge_articles([articles], days)
            results[symbol] = dict(articles=unique, status=status, summary=e.summary(unique))
    return results


def timeline(results):
    rows = {}
    for s, result in results.items():
        for a in result["articles"]:
            key = e.folded(a.title)
            row = rows.setdefault(key, {"Ticker": [], "Tittel": a.title, "UTC": a.timestamp,
                                        "Tidstype": a.time_kind, "Kilde": a.source, "Lenke": a.url,
                                        "Hendelse": a.category})
            row["Ticker"].append(s)
    return sorted(rows.values(), key=lambda r: r["UTC"], reverse=True)
