"""Streamlit view for portfolio planning."""
from html import escape
import pandas as pd
import streamlit as st
from tracker import ASSETS
from position_weights import MODES
from risk_engine import LABELS
from outlook import forecasts,WINDOWS
from plan import propose,scenarios,diagnostics
from paper_builder import show_rebalance
from portfolio_tracking import render_proposal_save
from research_ui import show_risk

COLORS=["#56dfbd","#76baff","#a999fd","#ffc16e","#eb96b8","#62d6ee","#92ce71"]
CSS="""<style>
.ist-plan{font-variant-numeric:tabular-nums;background:#101e2d;color:#f0f6fb;border:1px solid #25394b;border-radius:17px;overflow:hidden;container-type:inline-size}
.ist-plan .summary{display:grid;grid-template-columns:1.3fr 1fr 1fr;gap:16px;padding:21px 23px 18px;background:linear-gradient(110deg,#112a37,#101e2d)}
.ist-plan .sum{font-size:clamp(18px,3cqw,28px);letter-spacing:-.6px;font-weight:680;line-height:1.3}
.ist-plan .sub{font-size:12px;color:#acc2d5;display:block;font-weight:400;letter-spacing:0}
.ist-plan .bar{grid-column:1/-1;display:flex;border-radius:6px;background:#34465a;overflow:hidden;height:9px}
.ist-plan .bar i{display:block;border-right:2px solid #101e2d}
.ist-plan .item{border-top:1px solid #25394b;background:#0e1b29}
.ist-plan summary{display:grid;grid-template-columns:1.6fr .95fr 1fr 1fr 1fr 14px;align-items:center;gap:14px;padding:15px 22px;cursor:pointer;font-size:15px;font-weight:620}
.ist-plan summary:hover,.ist-plan details[open] summary{background:#162b3c}
.ist-plan summary::-webkit-details-marker{display:none}
.ist-plan summary:after{content:'＋';color:#9cb7ca}
.ist-plan details[open] summary:after{content:'−'}
.ist-plan .asset{display:flex;gap:10px;align-items:center;min-width:0}
.ist-plan .asset i{height:32px;width:4px;flex-shrink:0;border-radius:3px}
.ist-plan .desc{padding:14px 22px 19px;color:#c3d6e6;font-size:14px;line-height:1.7;overflow-wrap:anywhere}
.ist-plan .desc b{color:#eff8ff}
.ist-plan .val{text-align:right;white-space:nowrap}
.ist-plan .up{color:#6de4c5}.ist-plan .down{color:#ff9eab}
.ist-plan .foot{font-size:12px;color:#afc3d5;padding:12px 22px;border-top:1px solid #25394b}
.ist-plan .compact{display:none}
@container(max-width:720px){.ist-plan .compact{display:block}.ist-plan summary{grid-template-columns:1.5fr 1fr 1fr 14px;padding:13px;gap:7px;font-size:14px}.ist-plan .more{display:none}.ist-plan .summary{padding:15px;gap:9px}}
@container(max-width:450px){.ist-plan .summary{grid-template-columns:1fr 1fr}.ist-plan .summary>div:first-child{grid-column:1/-1}.ist-plan summary{grid-template-columns:1.2fr 1fr 14px}.ist-plan .edge{display:none}.ist-plan .foot{padding:12px}}
</style>"""


def fmt(x,n=0):
    return f"{x:,.{n}f}".replace(","," ").replace(".",",")


def signed(x,unit="%"):
    return "–" if x is None else ("+" if x>0 else "")+fmt(x,2)+" "+unit


def display(plan,h,news):
    rows=plan["rows"]
    total=plan["invested"]+plan["cash"]+plan["fees"]
    bars=[]; items=[]
    for i,r in enumerate(rows):
        c=COLORS[i%len(COLORS)]
        sym=r["Ticker"]
        ticker=escape(sym.removesuffix(".OL"))
        f=r["forecast"]
        bars.append(f'<i style="width:{100*r["Vekt"]:.5f}%;background:{c}" title="{ticker}"></i>')
        note="Mangler tilstrekkelig sammenlignbar historikk for denne perioden."
        if f:
            source="Egen historikk og gruppe" if f.get("personal") else "Kun gruppehistorikk"
            support="Lavere Brier-feil enn grunnraten og lite gjennomsnittlig avvik" if f["supported"] else "Svak teststøtte for oppgangsanslaget"
            note=(f'{source} · {f["tests"]} tester · {support}.<br>Estimert oppgangssannsynlighet {f["up"]:.0%}. '
                  f'Før kostnader {signed(100*f["ret"])}. Etter kostnader {signed(r["net"])} og {signed(r["edge"],"pp")} mot {escape(str(r["benchmark"]))}.')
        why=f"Mål inkl. gebyr {fmt(100*r['Målvekt inkl. gebyr'],1)} %. Faktisk aksjeandel av totalbeløpet {fmt(100*r['Vekt'],1)} %. Ved lik fordeling {fmt(100*r['Lik vekt'],1)} %."
        if "Risikobidrag" in r:
            why+=f" Historisk årlig volatilitet {fmt(100*r['Årlig volatilitet'],1)} %. Bidrag til samlet risiko {fmt(100*r['Risikobidrag'],1)} %."
        if r["Kostnadsvern"]:
            why+=" Lik ramme ble beholdt for å oppfylle kostnadskravet."
        headlines="".join('<br>• '+escape(str(a["Tittel"]))+' ('+signed(a["Poeng"],"poeng")+')' for a in news.get(sym,[])[:3])
        def color(x):
            return "" if x is None else "up" if x>0 else "down"
        items.append(f"""<details class="item"><summary>
        <div class="asset"><i style="background:{c}"></i><div>{ticker}<span class="sub">{escape(r['Navn'])}</span><span class="sub compact">{fmt(100*r["Vekt"],1)} %</span></div></div>
        <div class="val more">{fmt(100*r["Vekt"],1)} %<span class="sub">Vekt</span></div>
        <div class="val">{fmt(r['Beløp NOK'])} kr<span class="sub">{r['Antall']} stk. · à {fmt(r['Referansekurs NOK'],2)} kr</span></div>
        <div class="val more {color(r['net'])}">{signed(r['net'])}<span class="sub">Est. netto</span></div>
        <div class="val edge {color(r['edge'])}">{signed(r['edge'],'pp')}<span class="sub">Mot indeks</span></div></summary>
        <div class="desc"><b>{escape(r['Sektor'])} · {escape(r['Risiko'])} historisk risiko</b><br>
        {why}<br>
        Positiv trend · {fmt(r['Teknisk'],1)} tekniske poeng · {signed(r['Nyhetspoeng'],'nyhetspoeng')} · {fmt(r['Samlet'],1)} totalt.<br>
        {r['Antall']} × {fmt(r['Referansekurs NOK'],2)} kr per {escape(str(r['Kursdato']))}. Med kjøpskostnad blir beløpet {fmt(r['Beløp NOK']+r['Kostnad NOK'],2)} kr.<br>
        <b>Kostnadsgrense</b> · Kursen må stige omtrent {fmt(r['hurdle'],2)} % for å dekke kjøp og salg ({fmt(r['roundtrip'],2)} kr).<br>
        {note}{headlines}</div></details>""")
    return CSS+f"""<div class="ist-plan"><div class="summary">
    <div><span class="sub">I aksjer · {fmt(100*plan['invested']/total,1)} %</span><div class="sum">{fmt(plan['invested'],2)} kr</div></div>
    <div><span class="sub">Kontanter igjen</span><div class="sum">{fmt(plan['cash'],2)} kr</div></div>
    <div><span class="sub">Kjøpskostnad</span><div class="sum">{fmt(plan['fees'],2)} kr</div></div>
    <div class="bar">{''.join(bars)}</div></div>{''.join(items)}
    <div class="foot">Velg en rad for begrunnelse og risiko. Estimatene gjelder {WINDOWS[h]} etter kjøp og salg ved uendret valuta. Grått felt viser kontanter og gebyrer.</div></div>"""


# Nordic equity rates in NOK and percent per order. Spread is independent.
PRESETS={"Nordnet Mini":(29.,.15),"Nordnet Normal":(79.,.049),"Simuler null kurtasje":(0.,0.)}


def apply_rates(label):
    st.session_state.plan5_fee,st.session_state.plan5_rate=PRESETS[label]


def reset():
    for key in list(st.session_state):
        if key.startswith("plan5_"):
            del st.session_state[key]


def render(snap,rank,details,adjust,open_page,choose):
    markets=[m for m in rank.Marked.unique() if m not in ("Råvarer","Egendefinert")]
    if not markets or (adjust and "Oslo Børs" not in markets):
        st.info("Velg Oslo Børs og oppdater kursene." if adjust else "Velg et aksjemarked og oppdater kursene.")
        return
    if adjust:
        markets=["Oslo Børs"]
    st.caption("Skriv inn totalverdien av beholdning og kontanter." if adjust else
               f"Papirportefølje · {len(rank)} analysert · siste kursdato {rank.Dato.max()} · ingen ordre sendes")
    prev=st.session_state.get("plan5_saved",{})
    a,b,c,d=st.columns([1.25,1,1,1.1] if not adjust else [1,1,1,1])
    capital=a.number_input("Totalverdi i kr" if adjust else "Beløp i kr",100,10000000,prev.get("capital",25000),1000,key="plan5_capital")
    n=b.number_input("Antall aksjer, maks",1,15,prev.get("k",5),key="plan5_k",help="Antall ulike selskaper. Ledige plasser beholdes som kontanter.")
    risk=c.selectbox("Maks risiko",range(4),index=prev.get("risk",2),format_func=lambda x:LABELS[x],key="plan5_risk")
    h=prev.get("h",21)
    if not adjust:
        h=d.selectbox("Prognose",list(WINDOWS),index=list(WINDOWS).index(h),format_func=WINDOWS.get,key="plan5_h",
                      help="Vis estimater for denne perioden. Kjøpssignalene bør vurderes på nytt etter fem handelsdager.")
    mode=st.selectbox("Fordeling av pengene",list(MODES),index=list(MODES).index(prev.get("mode","risk")),
                      format_func=MODES.get,key="plan5_weight",
                      help="Risikobalansert søker likt risikobidrag fra hver aksje. Risiko og signalstyrke gir sterkere signaler noe mer vekt. Lik fordeling gir samme kjøpsramme per plass.")
    margin=prev.get("margin",0.)
    strict=False
    if not adjust:
        strict=st.toggle("Vis bare aksjer med positiv nettoavkastning og meravkastning i prognosen",value=prev.get("strict",False),key="plan5_strict",
                         help="Bare kandidater med begge estimater over null får plass. Svakt testede gruppeanslag kan inngå. Dette kan gi få eller ingen aksjer.")
        if strict:
            margin=st.slider("Sikkerhetsmargin i prosentpoeng",0.,5.,margin,.25,key="plan5_margin",
                             help="Krever at både forventet nettoavkastning og meravkastning overstiger marginen. Dette er et valgt krav, ikke en statistisk feilmargin.")
    with st.expander("Tilpass kostnader, reserve og utvalg"):
        st.caption("Nordnet ASK har vanlig aksjekurtasje. Velg en sats for Oslo eller oppgi egne priser. Knappene endrer bare beregningen. [Prisliste](https://www.nordnet.no/kundeservice/prisliste)")
        for col,label in zip(st.columns(3),PRESETS):
            col.button(label,on_click=apply_rates,args=(label,),key="plan5_preset_"+label)
        a,b,c=st.columns(3)
        fee=a.number_input("Minstekurtasje i kr",0.,10000.,prev.get("fee",29.),step=1.,key="plan5_fee")
        rate=b.number_input("Kurtasje i %",0.,10.,prev.get("rate",0.),step=.01,format="%.3f",key="plan5_rate")
        spread=c.number_input("Spread og valuta i %",0.,10.,prev.get("spread",.15),step=.01,format="%.3f",key="plan5_spread")
        st.caption("Per handel brukes høyeste av minste- og prosentkurtasje, pluss spread og valuta. Sjekk din kurtasjeklasse. ASK-tilgang for den enkelte aksjen er ikke kontrollert.")
        if not fee and not rate:
            st.info("Scenario uten kurtasje. Spread og valuta beregnes fortsatt med satsen over.")
        a,b,c=st.columns(3)
        reserve=a.slider("Kontantreserve i %",0,100,prev.get("reserve",10),key="plan5_reserve")
        cap=b.slider("Maks per aksje i %",5,100,prev.get("cap",30),key="plan5_cap")
        sectors=c.number_input("Maks per sektor",1,15,prev.get("sectors",2),key="plan5_sectors")
        corr=st.checkbox("Unngå aksjer med høy samvariasjon",value=prev.get("corr",False),key="plan5_corr",help="Krever 100 felles dagsavkastninger i NOK for hvert par.")
        limit=st.slider("Maks korrelasjon",.30,.95,prev.get("limit",.80),.05,key="plan5_limit") if corr else None
        selection=prev.get("markets")
        omit=prev.get("omit",[])
        if not adjust:
            if len(markets)>1 or selection is not None:
                visible=markets
                defaults=visible if selection is None else [m for m in visible if m in selection]
                markets=st.multiselect("Markeder",visible,default=defaults,key="plan5_markets")
                selection=None if set(markets)==set(visible) else markets
            symbols=sorted(s for s in snap["symbols"] if s in ASSETS)
            hidden=[s for s in omit if s not in symbols]
            omit=hidden+st.multiselect("Utelat selskaper",symbols,default=[s for s in omit if s in symbols],
                                format_func=lambda s:f"{ASSETS[s][0]} · {s}",key="plan5_omit",
                                help="Gjelder også tilknyttede aksjeklasser og noteringer som modellen kjenner til.")
        st.button("Gjenopprett standardvalg",on_click=reset)
    st.session_state.plan5_saved=dict(mode=mode,capital=capital,k=n,risk=risk,h=h,fee=fee,rate=rate,spread=spread,
                                     reserve=reserve,cap=cap,sectors=sectors,corr=corr,
                                     limit=limit if corr else prev.get("limit",.80),
                                     strict=prev.get("strict",False) if adjust else strict,
                                     omit=omit,markets=selection,margin=margin)
    cfg=dict(weighting=mode,max_positions=n,cash_pct=reserve,max_risk=risk,commission=fee,commission_bps=round(rate*100,5),
             spread_bps=round(spread*100,5),sectors_limit=sectors,max_position_pct=cap)
    if limit is not None:
        cfg["correlation_limit"]=limit
    if set(markets)-{"Oslo Børs"}:
        st.caption("Samme satser brukes for alle valgte markeder. Kurtasje og valuta kan avvike utenfor Oslo.")
    if adjust:
        show_rebalance(snap,rank,capital,cfg)
        return
    if not markets:
        st.info("Velg et marked under Tilpass kostnader, reserve og utvalg.")
        return
    if "_outlook501" not in snap:
        snap["_outlook501"]=forecasts(snap["prices"],snap["symbols"],snap["unadjusted"])
    try:
        plan=propose(snap,rank,capital,markets,cfg,pd.Timestamp.now(tz="UTC").date(),snap["_outlook501"],h,strict,omit,margin)
    except ValueError as error:
        st.warning(str(error))
        return
    plan["cfg"]=cfg
    rows=plan["rows"]
    excluded=plan["excluded"]
    st.session_state.ranked_settings=cfg
    st.session_state.ranked_capital=capital
    st.caption(f"Kurtasje per handel · minst {fmt(fee,2)} kr eller {fmt(rate,3)} % · spread og valuta {fmt(spread,3)} %")
    if rows:
        info=diagnostics(rows)
        st.subheader(f"Forslag · {len(rows)} av {n} plasser")
        caveats=[]
        if not info["supported"]:
            caveats.append("Ingen av aksjene har god teststøtte for oppgangssannsynligheten.")
        else:
            caveats.append(f"{info['supported']} av {len(rows)} oppgangsanslag har støtte i historiske tester.")
        if info["missing"]:
            caveats.append(f"{info['missing']} mangler estimat.")
        if info["share"]>.5 and len(rows)>1:
            caveats.append(f"{fmt(info['share']*100)} % av aksjebeløpet er i {info['sector'].lower()}.")
        if info["positive"]>info["robust"]:
            caveats.append(f"Øker handelskostnadene med 0,25 prosentpoeng, passerer bare {info['robust']} begge kravene.")
        st.write(f"**{info['positive']} av {len(rows)}** har positivt estimat etter gebyrer og ligger over indeks. "+" ".join(caveats))
        if mode!="equal" and rows[0]["Vekting"]==MODES["equal"]:
            st.caption("Kun én aksje kvalifiserer. Ledige plasser beholdes som kontanter." if len(rows)==1 else "Lik fordeling brukes fordi datagrunnlaget for samvariasjon er for svakt.")
        st.html(display(plan,h,details))
        with st.expander("Hvorfor disse vektene?"):
            st.write(f"**{rows[0]['Vekting']}** · Vekt viser aksjens andel av hele beløpet, inkludert pengene som står i kontanter.")
            if "Risikobidrag" in rows[0]:
                st.caption("Beregningen søker like risikobidrag fra aksjene basert på svingninger og samvariasjon i NOK. Bruker minst 100 felles dagsavkastninger fra de siste 252 handelsintervallene. Negativt bidrag betyr at aksjen demper samlet risiko.")
                if mode=="tilt":
                    st.caption("Før justering for grensene multipliseres risikovekten med en faktor fra 0,8 ved 10 poeng til 1,2 ved 100 poeng. Poeng er ikke sannsynligheter.")
            st.caption("Mål inkluderer kjøpsgebyr. Faktisk vekt avhenger av hele aksjer. Lik fordeling viser samme aksjeutvalg med like budsjetter. Hver ramme kan variere fra halv til halvannen gang lik ramme, innenfor maksgrensen.")
            compare=plan["trades"][["Ticker","Lik vekt","Målvekt inkl. gebyr","Vekt"]+[k for k in ["Årlig volatilitet","Risikobidrag"] if k in plan["trades"]]].copy()
            st.dataframe(compare,hide_index=True,width="stretch",column_config={k:st.column_config.NumberColumn(format="percent") for k in compare if k!="Ticker"})
        st.caption("Signalpoeng avgjør rekkefølgen. Estimatene er usikre. Vurder signalene på nytt om fem handelsdager.")
        if plan["cash"]>capital*(reserve/100+.05):
            st.info(f"{fmt(plan['cash'])} kr står igjen. Grunnrammen er {fmt(plan['budget'])} kr per plass før vekting. Ubrukte plasser fordeles ikke på de andre aksjene.")
        if plan["drag"]>=1:
            st.caption(f"Kjøp og salg koster ca. {fmt(2*plan['fees'],2)} kr ved uendret kurs. Aksjene må samlet stige omtrent {fmt(plan['drag'],2)} % for å dekke det. Færre posisjoner kan senke kurtasjen, men øker konsentrasjonen.")
        with st.expander("Hva kan jeg tape?"):
            st.caption("Hvis alle aksjene endrer seg like mye i NOK og du selger alt. Begge handler er inkludert. Kontanter gir ingen rente. Skatt er utelatt. Større tap er mulig.")
            for col,(shock,gain) in zip(st.columns(3),scenarios(plan)):
                col.metric(f"Kursendring {shock:+d} %",fmt(gain,2)+" kr")
            sectors=plan["trades"].groupby("Sektor")["Vekt"].sum().sort_values(ascending=False)
            st.write(" · ".join(f"{s} {w:.1%}" for s,w in sectors.items()))
            show_risk(snap["prices"],plan["trades"])
        with st.expander("Lagre eller last ned forslaget"):
            export=plan["trades"].copy()
            export["Prognose handelsdager"]=h
            export["Prognosefilter"]=strict
            export["Sikkerhetsmargin (pp)"]=margin if strict else None
            export["Estimat netto (%)"]=[r["net"] for r in rows]
            export["Mot indeks netto (pp)"]=[r["edge"] for r in rows]
            st.download_button("Last ned CSV",export.to_csv(index=False).encode("utf-8-sig"),"papirforslag.csv")
            render_proposal_save(plan["trades"],capital,snap["demo"])
    else:
        st.subheader("Ingen kjøp med disse valgene")
        if reserve==100:
            st.info("Hele beløpet er satt av som kontanter. Reduser reserven for å åpne for kjøp.")
        elif strict:
            st.info("Ingen oppfyller alle krav. Slå av estimatkravet for å sammenligne med signalene alene, eller behold kontantene.")
        elif plan["count"]:
            st.info(f"Det er plass til {fmt(plan['budget'],2)} kr per aksje med gebyr. Se hvilke grenser som stopper kjøp nedenfor.")
        else:
            st.info("Ingen tekniske kjøpssignaler i valgte markeder. Se signaloversikten for hold og selg.")
    if not excluded.empty:
        with st.expander(f"Hvorfor falt {len(excluded)} kandidater ut?",expanded=not rows):
            for reason,num in excluded["Årsak"].value_counts().items():
                st.write(f"**{num}** · {reason}")
            names=excluded.copy()
            names["Selskap"]=names.Ticker.map(lambda s:ASSETS[s][0])
            st.dataframe(names[["Selskap","Ticker","Årsak"]],hide_index=True,width="stretch")
    with st.expander("Slik velges aksjene"):
        st.write(f"{plan['count']} tekniske kjøpskandidater. Grunnramme {fmt(plan['budget'],2)} kr per plass før vekting, {reserve} % reserve, maks {cap} % per aksje og {cfg['sectors_limit']} kjøp per sektor.")
        st.write("Krever minst 10 samlede poeng, justerte kurser, risiko innenfor grensen og median dagsomsetning på minst 1 mill. kr. Aksjene sorteres etter tekniske poeng og eventuelle nyhetspoeng. Estimatkravet er valgfritt.")
        st.caption("Prognoser beregnes som på Signaler. Mot indeks vises i prosentpoeng mot lokal indeks uten gebyrer. Kostnadsanslaget for salg bruker samme beløp som kjøpet. Faktisk kurs og valutakurs kan avvike. Kun én posisjon per kjent gruppe av aksjeklasser og parallelle noteringer. Koblingene er manuelle og kan være ufullstendige.")
        if rows:
            selected=st.selectbox("Undersøk et selskap",[r["Ticker"] for r in rows],format_func=lambda s:ASSETS[s][0])
            st.button("Åpne selskapsanalyse",on_click=choose,args=(selected,))
    if "Oslo Børs" in markets:
        from weight_trial import render as render_trial
        render_trial(snap,capital,cfg,omit)
    st.button("Se alle signaler",on_click=open_page,args=("Signaler",))
