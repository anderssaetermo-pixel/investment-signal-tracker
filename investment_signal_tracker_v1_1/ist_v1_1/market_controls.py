"""Separate, opt-in country checks. No effect on Oslo forecasts, eligibility or storage."""
import pandas as pd
import streamlit as st
from daily_prices import fetch,matrices,cutoff
from tracker import ASSETS
from index_selection import run


def sectors(suffix,groups):
    return {s+suffix:g for g,names in groups.items() for s in names.split()}


MARKETS={
    "USA":("USD","SPY",{s:a[3] for s,a in ASSETS.items() if a[1]=="USA"}),
    "Sverige":("SEK","EWD",sectors(".ST",{
        "Industri":"VOLV-B ATCO-A SAND SKF-B ALFA ASSA-B",
        "Finans":"SEB-A SWED-A SHB-A INVE-B", "Teknologi":"ERIC-B TELIA HEXA-B",
        "Forbruk":"HM-B ESSITY-B", "Materialer":"BOL SSAB-A SCA-B"})),
    "Danmark":("DKK","EDEN",sectors(".CO",{
        "Helse":"NOVO-B COLO-B GMAB DEMANT ALK-B AMBU-B",
        "Industri":"VWS FLS ROCK-B NKT", "Transport":"DSV MAERSK-B",
        "Finans":"DANSKE JYSK TRYG", "Forbruk":"CARL-B PNDORA"})),
    "Finland":("EUR","EFNL",sectors(".HE",{
        "Industri":"KNEBV WRT1V KCR METSO VALMT", "Finans":"NDA-FI SAMPO",
        "Teknologi":"NOKIA ELISA", "Materialer":"UPM STERV METSB",
        "Energi":"FORTUM NESTE", "Forbruk":"KESKOB ORNBV"})),
}


def currencies(market,bars):
    currency,ref,groups=MARKETS[market]
    if not bars:
        raise ValueError("Ingen kurser.")
    p,volume,quotes,_=matrices(bars)
    fn=currency+"NOK=X"
    required={ref,fn,"USDNOK=X"}
    if required-set(p) or required.intersection(p.attrs.get("unadjusted",[])):
        raise ValueError("Mangler referanse eller valuta.")
    names=sorted(set(groups)&set(p)-set(p.attrs.get("unadjusted",[])))
    if len(names)<9:
        raise ValueError("Færre enn ni justerte aksjeserier.")
    # Only common trading dates. Never carry forward security or fund prices.
    days=p.index[p[names].notna().any(axis=1)&p[ref].notna()]
    def fx(sym):
        return p[sym].dropna().reindex(days,method="ffill",tolerance=pd.Timedelta(days=4))
    local=fx(fn)
    nok=p.loc[days,names].mul(local,axis=0)
    nok[ref]=p.loc[days,ref]*fx("USDNOK=X")
    return dict(prices=nok,quotes=quotes.loc[days,names].mul(local,axis=0),volumes=volume.loc[days,names],
                unadjusted=[],reference=ref,research_sectors=groups,symbols=names,demo=False)


@st.cache_data(ttl=86400,max_entries=4,show_spinner=False)
def market_data(market,until):
    currency,ref,symbols=MARKETS[market]
    query=list(dict.fromkeys([*symbols,ref,currency+"NOK=X","USDNOK=X"]))
    return currencies(market,fetch(query,"30y",until=until))


def render(h,cfg,active,slots):
    with st.expander("Test samme utvalgsregel i andre markeder"):
        st.caption("En separat historisk kontroll. Hvert marked trenes på egne kurser. De norske signalene påvirkes ikke. Landfondene er sammenligningsgrunnlag, ikke forslag til kjøp.")
        markets=st.multiselect("Kontrollmarkeder",list(MARKETS),default=list(MARKETS),key="control_markets")
        st.caption("Avkastning i NOK på felles handelsdager mot justert fondskurs. Samme hypotetiske kostnader som i Oslo. Faktiske utenlandspriser og valutaspread kan være høyere. Dagens selskapsutvalg og ulike børstider kan gi skjevhet.")
        key=(h,active,slots,tuple(markets),tuple(cfg.get(k) for k in ("cap","capital","fee","rate","spread","sectors")),str(cutoff().date()))
        if st.button("Kjør markedskontroll",disabled=not markets):
            rows=[]
            for market in markets:
                ref=MARKETS[market][1]
                with st.spinner(f"Tester {market} mot {ref} …"):
                    try:
                        snap=market_data(market,cutoff())
                        result=run(snap,h,cfg,active,slots)
                        d=result["log"]
                        rows.append(dict(Marked=market,Fond=ref,Aksjer=len(snap["symbols"]),Fra=str(d.entry.min().date()),
                            Til=str(d.exit.max().date()),Perioder=len(d),Utelatt=result["missing"],
                            **{"Slo fondet":int(d.delta.gt(0).sum()),"Snitt mot fond (pp)":round(100*d.delta.mean(),2)}))
                    except (ValueError,KeyError,RuntimeError,OSError):
                        rows.append(dict(Marked=market,Fond=ref,Status="Utilstrekkelig datadekning"))
            st.session_state.market_check=(key,rows)
        result=st.session_state.get("market_check")
        if result and result[0]==key:
            for r in result[1]:
                if "Perioder" in r:
                    st.write(f"**{r['Marked']}** · {r['Slo fondet']} av {r['Perioder']} slo {r['Fond']} · {r['Snitt mot fond (pp)']:+.2f} pp per periode · {r['Utelatt']} utelatt")
                else:
                    st.caption(r["Marked"]+" · "+r["Status"])
            st.dataframe(pd.DataFrame(result[1]),hide_index=True)
