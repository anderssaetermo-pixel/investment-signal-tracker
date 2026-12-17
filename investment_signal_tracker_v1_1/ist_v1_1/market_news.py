"""Batched market-wide headline discovery using the existing free GDELT source."""
import time
import event_engine as e

def batches(symbols, max_chars=220, max_names=8):
    group=[]
    for symbol in dict.fromkeys(symbols):
        term=e.query_for(symbol)
        candidate=group+[(symbol,term)]
        query="("+" OR ".join(t for _,t in candidate)+")"
        if group and (len(query)>max_chars or len(candidate)>max_names):
            yield group
            group=[]
        group.append((symbol,term))
    if group:
        yield group

def scan(symbols,days=3,progress=None):
    symbols=list(dict.fromkeys(symbols))
    results={s:{"articles":[],"status":[]} for s in symbols}
    groups=list(batches(symbols))
    for i,group in enumerate(groups):
        query="("+" OR ".join(t for _,t in group)+")"
        try:
            with e.GDELT_LOCK:
                elapsed=time.monotonic()-e._last_gdelt
                if elapsed<5:
                    time.sleep(5-elapsed)
                e._last_gdelt=time.monotonic()
                payload=e.get_json(e.GDELT_URL,{"query":query,"mode":"artlist","format":"json","maxrecords":250,"timespan":f"{days}d","sort":"datedesc"})
            if not isinstance(payload,dict) or not isinstance(payload.get("articles"),list):
                raise ValueError("Ugyldig svar")
            items=payload["articles"]
            for s,_ in group:
                articles=[]
                for item in items:
                    if not isinstance(item,dict) or not e.match_title(item.get("title",""),s):
                        continue
                    a=e.article(s,item.get("title"),item.get("url"),item.get("domain"),item.get("seendate"),"Først sett (UTC)","GDELT")
                    if a:
                        articles.append(a)
                results[s]["articles"]=e.merge_articles([articles],days)
                results[s]["status"]=[("GDELT gruppe","OK",len(items))]
        except Exception:
            for s,_ in group:
                results[s]["status"]=[("GDELT gruppe","Utilgjengelig / begrenset",None)]
        if progress:
            progress((i+1)/len(groups))
    for result in results.values():
        result["summary"]=e.summary(result["articles"])
    return results
