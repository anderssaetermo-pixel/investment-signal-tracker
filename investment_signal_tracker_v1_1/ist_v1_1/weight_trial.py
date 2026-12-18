"""Controlled historical comparison. Re-use the trading ledger and ranking rules."""
import json
import pandas as pd
import streamlit as st
from position_weights import MODES
from research import replay,comparable_oslo,HOLD,BUFFER
from tracker import ASSETS
from issuer import exclusions


def compare(snap,capital,cfg,periods,step,omit,progress=None):
    omit=exclusions(omit)
    names=[s for s in snap["symbols"] if s in ASSETS and ASSETS[s][1]=="Oslo Børs" and s not in omit]
    prices,chosen,excluded=comparable_oslo(snap["prices"],snap["quotes"],names,periods*step,snap["unadjusted"])
    if len(chosen)<2:
        raise ValueError("For få selskaper har sammenhengende historikk. Prøv en kortere periode.")
    curve,summary,orders,meta=replay(prices,snap["quotes"],chosen,capital,cfg,periods,step,progress,
                                   snap.get("volumes"),ranked=True,compare_weights=True)
    meta.update(excluded=excluded,demo=bool(snap["demo"]))
    return curve,summary,orders,meta


def render(snap,capital,cfg,omit):
    with st.expander("Test de tre vektingene på historiske Oslo-kurser"):
        st.caption("Samme signalregler og kostnader for alle tre. Nyheter og prognosefilter er utelatt. Kontanter får ingen rente. Ingen salg ved sluttdato.")
        st.caption(f"Startbeløp {capital:,.0f} kr · kurtasje {cfg['commission_bps']/100:.3f} % (minst {cfg['commission']:.2f} kr) · spread {cfg['spread_bps']/100:.3f} % per handel")
        a,b=st.columns(2)
        periods=a.selectbox("Antall perioder",[6,12,20,24,36,60],index=1,key="wt_count")
        step=b.selectbox("Handelsdager mellom justeringer",[5,21,63],index=1,key="wt_step")
        st.caption(f"Omtrent {periods*step/252:.1f} år. Velg 20 perioder à 63 dager for fem år med kvartalsvis handel. Krever mer enn seks års kursdata.")
        settings={k:v for k,v in cfg.items() if k!="weighting"}
        key=json.dumps([capital,settings,periods,step,sorted(omit)],sort_keys=True)
        if st.button("Sammenlign vektingene",key="wt_start"):
            snap.pop("_weight_trial",None)
            bar=st.progress(0.,text="Simulerer kjøp og salg ved neste sluttkurs …")
            try:
                result=compare(snap,capital,settings,periods,step,omit,bar.progress)
                snap["_weight_trial"]=(key,result)
            except (ValueError,KeyError) as e:
                st.info(str(e))
            finally:
                bar.empty()
        saved=snap.get("_weight_trial")
        if not saved or saved[0]!=key:
            return
        curve,summary,orders,meta=saved[1]
        selected=[MODES[m] for m in ("equal","risk","tilt")]+[BUFFER,HOLD]
        data=summary.set_index("Strategi").loc[selected].copy()
        data["Årlig svingning"]=curve[selected].pct_change(fill_method=None).std()*252**.5
        st.write(f"**{len(meta['symbols'])} aksjer i utvalget** · {meta['entry']} til {meta['end']} · {len(meta['excluded'])} utelatt")
        if meta["demo"]:
            st.warning("Simulerte kurser. Tallene kan ikke brukes som historiske markedsresultater.")
        for name,r in data.iterrows():
            st.write(f"**{name}** · {100*r.Totalavkastning:+.2f} % · største fall {100*r['Maksimalt verdifall']:.2f} % · {r.Kostnader:.2f} kr i kostnader")
        base,buffer=data.loc[MODES["risk"]],data.loc[BUFFER]
        st.caption("Lavere handelsaktivitet bruker risikobalansering, fem ekstra rangpoeng for kvalifiserte aksjer som allerede eies og kan hoppe over endringer under 3 % av porteføljen. Ved tomt utvalg simuleres salg av alle aksjene.")
        st.write(f"**Forskjell mot vanlig risikobalansering** · {int(buffer.Handler-base.Handler):+d} handler · "
                 f"{buffer.Kostnader-base.Kostnader:+.2f} kr i kostnader · "
                 f"{100*(buffer.Totalavkastning-base.Totalavkastning):+.2f} prosentpoeng i nettoavkastning")
        if meta["index_return"] is not None:
            st.caption(f"OSEBX før kostnader {100*meta['index_return']:+.2f} %")
        else:
            st.caption("Mangler OSEBX ved første handel eller siste kursdato.")
        data["Kostnader / startbeløp"]=data.Kostnader/capital
        data["Mot kjøp og hold"]=data.Totalavkastning-data.loc[HOLD,"Totalavkastning"]
        lines=selected.copy()
        if "OSEBX (brutto)" in curve:
            lines.append("OSEBX (brutto)")
        st.line_chart(curve[lines],height=240)
        from profit_windows import render as show_windows
        show_windows(curve[lines],HOLD)
        st.markdown("#### Avkastning og kostnader for hele testen")
        if len(curve)>252:
            data["Årlig vekst"]=(curve[selected].iloc[-1]/curve[selected].iloc[0])**(252/(len(curve)-1))-1
        st.caption("Mot kjøp og hold viser differansen i avkastning. Kostnader som andel av startbeløpet er allerede trukket fra i resultatet.")
        pct=["Totalavkastning","Mot kjøp og hold","Kostnader / startbeløp","Maksimalt verdifall","Årlig svingning","Snitt kontanter","Første halvdel","Siste halvdel"]
        if "Årlig vekst" in data:
            pct.insert(1,"Årlig vekst")
        st.dataframe(data[pct+["Handler","Kostnader","Sharpe mot kontanter"]].round(4),
                     column_config={c:st.column_config.NumberColumn(format="percent") for c in pct})
        st.caption("Hele aksjer og handler ved neste sluttkurs. Utbytte er anslått fra justerte kurser. Budsjettene utvikler seg ulikt, slik at også antall kjøp kan avvike. Kjøp og hold bruker hele utvalget. Dagens selskaper med sammenhengende historikk kan gi et skjevt resultat.")
        if meta["excluded"]:
            st.dataframe(pd.DataFrame(meta["excluded"].items(),columns=["Utelatt","Årsak"]),hide_index=True)
        st.download_button("Last ned handelshistorikk",orders.to_csv(index=False).encode("utf-8-sig"),"vekting_handler.csv")
