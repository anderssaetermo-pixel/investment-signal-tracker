"""Descriptive fixed windows of a continuous ledger. Never reset holdings between windows."""
import numpy as np
import pandas as pd


def windows(curve,days,benchmark):
    if days<1 or curve.empty or not curve.index.is_monotonic_increasing or not curve.index.is_unique:
        raise ValueError("Ugyldig testperiode.")
    if not np.isfinite(curve).all().all() or (curve<=0).any().any():
        raise ValueError("Trenger komplette positive porteføljeverdier.")
    # Align at the last observation and omit the earliest incomplete interval.
    tail=(len(curve)-1)%days
    levels=curve.iloc[tail::days]
    returns=levels.pct_change(fill_method=None).iloc[1:]
    if returns.empty:
        raise ValueError("Ikke nok historikk til én hel periode.")
    # Strict comparisons, with a small tolerance for floating-point noise.
    result=pd.DataFrame({
        "I pluss":(returns>1e-12).sum(),
        "I minus":(returns< -1e-12).sum(),
        "Slo kjøp og hold":(returns.sub(returns[benchmark],axis=0)>1e-12).sum(),
        "Median":returns.median(),
        "Svakest":returns.min(),
        "Sterkest":returns.max(),
        "Snitt ved tap":returns.where(returns< -1e-12).mean(),
    })
    result.loc[benchmark,"Slo kjøp og hold"]=np.nan
    returns.index=[f"{a:%d.%m.%Y} – {b:%d.%m.%Y}" for a,b in zip(levels.index,levels.index[1:])]
    return result,returns


def render(curve,benchmark):
    import streamlit as st
    st.markdown("#### Hvor ofte gikk porteføljen i pluss?")
    spans={252:"År",63:"Kvartal",21:"Måned"}
    choices=[n for n in spans if len(curve)-1>=n*3]
    if not choices:
        st.caption("Velg minst 63 handelsdager for å vise tre hele måneder.")
        return
    span=st.radio("Måleperiode",choices,format_func=spans.get,horizontal=True,key="wt_span")
    table,details=windows(curve,span,benchmark)
    st.write(f"**{len(details)} separate perioder à {span} handelsdager** · {len(curve)-1-len(details)*span} dager utelatt i starten")
    st.dataframe(table,column_config={c:st.column_config.NumberColumn(format="percent") for c in table.columns[3:]})
    st.caption("De tre første kolonnene teller perioder. En flat periode er verken gevinst eller tap. "
               "Porteføljen videreføres mellom periodene. OSEBX er før kostnader. Korte historiske serier gir usikre anslag og periodene kan være avhengige av hverandre.")
    with st.expander("Vis avkastning for hver periode"):
        st.dataframe(details,column_config={c:st.column_config.NumberColumn(format="percent") for c in details})
        st.download_button("Last ned periodene",details.to_csv(sep=";",decimal=",").encode("utf-8-sig"),"perioder.csv")
