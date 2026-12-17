"""Holding-aware rule indications, independent of account size or portfolio capacity."""
import numpy as np
import pandas as pd
from tracker import ASSETS, features
from risk_engine import benchmark_for


def decisions(snap,rank,markets,today,held=(),max_risk=2):
    rows=[]
    held=set(held)
    for r in rank.sort_values("Samlet",ascending=False).itertuples():
        s=r.Ticker
        if r.Marked not in markets or r.Marked in ("Råvarer","Egendefinert") or s not in ASSETS:
            continue
        date=pd.Timestamp(r.Dato)
        risk=snap["risk"].get(s,{})
        quotes=snap["quotes"]
        reason=None
        if s in snap["unadjusted"]:
            reason="Mangler justerte kurser"
        elif not 1<=(pd.Timestamp(today)-date).days<=4:
            reason="Foreldet eller uavsluttet kursdag"
        elif (s not in quotes or quotes[s].last_valid_index()!=date or
              not np.isfinite(quotes.at[date,s]) or quotes.at[date,s]<=0):
            reason="Mangler sluttkurs på signaldato"
        elif not np.isfinite(r.Samlet):
            reason="Mangler poenggrunnlag"
        if reason:
            entry=owned="Mangler data"
        else:
            entry,owned="Avvent","Hold"
            if r.Signal=="Salgskandidat / unngå" and r.Samlet<=-10:
                owned="Selg"
                reason="Negativ trend og samlet score ≤ −10"
            elif r.Signal=="Kjøpskandidat" and r.Samlet>=10:
                turnover=risk.get("turnover")
                if risk.get("basis")!="NOK" or risk.get("grade") is None:
                    reason="Mangler risiko i NOK"
                elif risk["grade"]>max_risk:
                    reason="Over valgt risikogrense"
                elif not pd.notna(turnover) or turnover<1e6:
                    reason="Omsetning under 1 mill. NOK eller ukjent"
                else:
                    entry="Kjøp"
                    reason="Positiv trend og samlet score ≥ 10"
            elif r.Signal=="Avvent":
                reason="Trendkrav ikke oppfylt"
            else:
                reason="Samlet score bekrefter ikke trenden"
        rows.append({"Ticker":s,"Navn":r.Navn,"Handling":owned if s in held else entry,
                     "Hvis du eier":owned,"Hvis du ikke eier":entry,"Eier":s in held,
                     "Grunn":reason,"Poeng":r.Samlet,"Nyheter":r.Nyhetspoeng,
                     "Risiko":r.Risiko,"Dato":r.Dato})
    seen={r["Ticker"] for r in rows}
    for s in snap["symbols"]:
        if s not in seen and s in ASSETS and ASSETS[s][1] in markets and ASSETS[s][1]!="Råvarer":
            rows.append({"Ticker":s,"Navn":ASSETS[s][0],"Handling":"Mangler data",
                         "Hvis du eier":"Mangler data","Hvis du ikke eier":"Mangler data",
                         "Eier":s in held,"Grunn":snap.get("errors",{}).get(s,"Ingen analyse")})
    return pd.DataFrame(rows)


def index_history(prices,symbol,asof,h=5):
    """Historical raw matched trend excess. No fitted forecast, no today's news."""
    benchmark=benchmark_for(symbol)
    if not benchmark or benchmark not in prices or symbol not in prices:
        return None
    day=pd.Timestamp(asof)
    x=prices.loc[:day,[symbol,benchmark]].dropna(how="all").sort_index()
    if len(x)<211 or x.index.has_duplicates or x.index[-1]!=day or x.iloc[-1].isna().any():
        return None
    x=x.where(np.isfinite(x)&(x>0))
    if x.iloc[-1].isna().any():
        return None
    try:
        feat=features(x[symbol])
    except ValueError:
        return None
    if feat.empty or feat.index[-1]!=day:
        return None
    side=pd.Series(np.select([(feat.vote>=2)&(feat["rank"]>0),(feat.vote<=-2)&(feat["rank"]<0)],
                             [1,-1],default=0),index=feat.index).reindex(x.index)
    valid=x.notna().all(axis=1)
    trailing=None
    if len(x)>=64 and valid.iloc[-64:].all():
        perf=x.iloc[-1]/x.iloc[-64]-1
        trailing=float(perf.iloc[0]-perf.iloc[1])
    # Fixed grid anchored on asof. Each interval starts one close after the decision.
    returns=x.shift(-h-1)/x.shift(-1)-1
    complete=valid.rolling(h+2).sum().shift(-h-1).eq(h+2)
    excess=(returns[symbol]-returns[benchmark]).where(complete & side.eq(side.iloc[-1]))
    observed=excess.iloc[-h-2::-h].dropna()
    return {"Indeks":benchmark,"Siste 63 d":trailing,"Perioder":len(observed),
            "Median 5 d":float(observed.median()) if len(observed)>=20 else None,
            "Slo indeks":float((observed>0).mean()) if len(observed)>=20 else None}


def show_decisions(snap,rank,markets,max_risk,proposal=None,details=None,costs=None):
    import streamlit as st
    from signal_ui import read_holdings
    names=[s for s in snap["symbols"] if s in ASSETS and ASSETS[s][1] in markets and ASSETS[s][1]!="Råvarer"]
    if not names:
        st.info("Velg et aksjemarked for å få indikasjoner.")
        return
    st.subheader("Kjøp · Hold · Selg")
    held=read_holdings(names,snap["demo"],"felles")
    if held is None:
        return
    table=decisions(snap,rank,markets,pd.Timestamp.now(tz="UTC").date(),held,max_risk)
    if table.empty:
        return
    if not held:
        table["Handling"]=table["Hvis du eier"].where(table["Hvis du ikke eier"]!="Kjøp","Kjøp")
    buys=table[table.Handling.eq("Kjøp")]
    sells=table[table.Handling.eq("Selg")]
    if "Poeng" in table:
        sells=sells.sort_values("Poeng")
    keep=table[table.Handling.eq("Hold")]
    def examples(frame):
        return ", ".join(frame.Ticker.head(3).str.removesuffix(".OL")) or "Ingen"
    for col,label,frame in zip(st.columns(3),["Kjøp","Hold" if held else "Hold hvis eid","Selg" if held else "Selg hvis eid"],[buys,keep,sells]):
        col.metric(label,len(frame))
        col.caption(examples(frame))
    if not held:
        st.caption("Uten valgt beholdning vises én generell indikasjon per aksje. Hold og Selg gjelder bare hvis du eier aksjen. Ellers avventer du.")
    else:
        st.caption(f"Valgt beholdning · {len(held.intersection(names))} aksjer. Avvent gjelder aksjer du ikke eier og som mangler kjøpssignal.")
    st.caption("Regelbaserte signaler før budsjett og sektorgrenser. Vurder på nytt om fem handelsdager. Kjøp betyr ikke forventet meravkastning mot indeks.")
    if table.Handling.eq("Mangler data").any():
        st.warning(f"{table.Handling.eq('Mangler data').sum()} instrumenter uten pålitelig signal. Se Mangler data.")
    if proposal is not None:
        trades,excluded=proposal[:2]
        reasons=dict(zip(excluded.Ticker,excluded["Årsak"])) if not excluded.empty else {}
        units=dict(zip(trades.Ticker,trades.Antall)) if not trades.empty else {}
        table["Ny papirportefølje"]=table.Ticker.map(lambda s:f"{units[s]} stk." if s in units else reasons.get(s,"–"))
        if units:
            st.success("Nytt papirforslag · "+" · ".join(f"{s} × {n}" for s,n in units.items()))
        else:
            st.info("Ingen posisjoner med disse rammene. Se kolonnen «Ny papirportefølje» og utelatte kandidater nedenfor.")
    from relative import annotate
    table,history=annotate(table,snap,costs)
    backed=table[table.Handling.eq("Kjøp") & table["Mot indeks"].eq("Over")]
    st.write(f"**{len(backed)} av {len(buys)} kjøpssignaler med historisk støtte mot indeks**")
    st.caption("Utforskende test. Tilfeldige treff er mulige når mange aksjer og horisonter testes. Indeksfilteret endrer ikke papirforslaget.")
    if not backed.empty:
        st.caption(" · ".join(f"{r['Ticker']} ({r['Horisont']}, {r['Estimat (pp)']:+.2f} pp)" for _,r in backed.head(6).iterrows()))
    st.caption("Horisont er første periode med støtte i historiske tester. Estimatet er forskjell mot indeks i prosentpoeng før kostnader. Uavklart betyr svak eller utilstrekkelig støtte.")
    if costs:
        if not backed.empty:
            positive=backed[backed["Etter kostn. (pp)"].gt(0)]
            st.write("**Over indeks etter anslåtte kostnader** · "+(" · ".join(f"{r['Ticker']} ({r['Horisont']}, {r['Etter kostn. (pp)']:+.2f} pp)" for _,r in positive.iterrows()) or "Ingen med positivt nettoestimat"))
        st.caption("Etter kostn. trekker fra anslått kjøp og salg ved uendret handelsbeløp. Utenfor forslaget brukes hele aksjer som om én plass var ledig. Indeksen er kostnadsfri i sammenligningen.")
    if details:
        links=[(s,item) for s in table.Ticker for item in details.get(s,[]) if item.get("Type")=="Indirekte"]
        groups={}
        for s,item in links:
            key=(item["Driver"],item["Tittel"],item["Lenke"])
            groups.setdefault(key,[]).append(f"{s} {item['Poeng']:+.2f}")
        with st.expander(f"Markedsnyheter · {len(groups)} saker knyttet til {len(set(s for s,_ in links))} instrumenter"):
            if groups:
                st.dataframe(pd.DataFrame([{"Driver":d,"Aksjer og poeng":", ".join(names),"Overskrift":t,"Kilde":url}
                              for (d,t,url),names in groups.items()]),hide_index=True,
                              column_config={"Kilde":st.column_config.LinkColumn("Kilde",display_text="Åpne")})
            else:
                st.caption("Ingen entydige indirekte treff i siste skanning. Se nyhetsdekning og eventuelle kildefeil.")
            st.caption("Antatte sammenhenger mellom priser, etterspørsel og selskaper. Sikring, kontrakter og kostnader kan endre effekten.")
    options=["Alle","Kjøp","Kjøp med indeksstøtte","Hold","Selg","Mangler data"]
    if held:
        options.insert(1,"Min beholdning")
        options.append("Avvent")
    mode=st.radio("Vis indikasjoner",options,horizontal=True,key="decision_filter")
    if mode=="Min beholdning":
        view=table[table.Eier]
    elif mode=="Kjøp med indeksstøtte":
        view=backed
    elif mode=="Alle":
        view=table
    else:
        view=table[table.Handling.eq(mode)]
    if not view.empty:
        cols=["Handling"] if held else ["Indikasjon"]
        cols+=["Navn","Ticker","Mot indeks","Horisont","Estimat (pp)","Etter kostn. (pp)","Ny papirportefølje","Grunn","Poeng","Nyheter","Risiko","Dato"]
        if mode=="Alle":
            field="Handling"
            view=view.sort_values(field,key=lambda s:s.map({"Selg":0 if held else 1,"Kjøp":1 if held else 0,"Hold":2,"Avvent":3,"Mangler data":4}),kind="stable")
        display=view if held else view.rename(columns={"Handling":"Indikasjon"})
        display=display[[c for c in cols if c in display]].round(2)
        colors={"Kjøp":"#077556","Hold":"#885810","Selg":"#b12639"}
        def signal_style(v):
            return f"color: {colors[v]}; font-weight: bold" if v in colors else ""
        st.dataframe(display.style.map(signal_style,subset=[cols[0]]),hide_index=True,width="stretch",height=min(360,45+36*len(view)))
    else:
        st.info("Ingen treff med dette filteret.")
    with st.expander("Har aksjen slått indeksen etter lignende signaler?"):
        st.write("Estimatene gjelder lokal valuta og samme tekniske trend, uten historiske nyheter, risikofiltre eller budsjettgrenser. Utbyttebehandling kan variere mellom aksje og indeks.")
        opts=[s for s in (view if not view.empty else table).Ticker if s in rank.Ticker.values and s not in snap["unadjusted"]]
        if opts:
            symbol=st.selectbox("Sammenlign med indeks",opts,format_func=lambda s:f"{ASSETS[s][0]} · {s}")
            row=rank[rank.Ticker.eq(symbol)].iloc[0]
            if history[symbol]:
                st.write(f"**{symbol} mot {benchmark_for(symbol)} · 5, 10 og 21 handelsdager**")
                st.dataframe(pd.DataFrame(history[symbol]).round(2),hide_index=True)
                st.caption("Fra neste sluttkurs. Hver horisont testes separat uten overlapp. Minst 15 tidligere perioder med samme trend, deretter minst 8 tester med kun ferdige utfall. Median meravkastning vektes med n/(n+15).")
                st.caption("Støtte krever over 50 % riktig retning og lavere gjennomsnittlig absoluttfeil enn både null og samme modell uten trendfilter. Bedring måles mot den beste av disse. Sprik betyr motsatte retninger. Flere tester og dagens aksjeutvalg gir risiko for tilfeldige funn. Ingen dokumentert optimal holdetid.")
            hist=index_history(snap["prices"],symbol,row.Dato)
            if hist is None:
                st.info("Ingen sammenlignbar indeks på kursdatoen.")
            else:
                st.caption(f"{symbol} mot {hist['Indeks']} · {hist['Perioder']} historiske femdagersperioder · kursdato {row.Dato}")
                a,b,c=st.columns(3)
                def pp(x):
                    return "–" if x is None else f"{100*x:+.2f} pp"
                a.metric("Mot indeks siste 63 dager",pp(hist["Siste 63 d"]))
                b.metric("Median mot indeks neste 5 dager i historikken",pp(hist["Median 5 d"]))
                c.metric("Andel som slo indeks","–" if hist["Slo indeks"] is None else f"{hist['Slo indeks']:.0%}")
                st.caption("Før kostnader. Start ved neste sluttkurs, uten overlapp. Minst 20 perioder kreves for median og treffandel. Historisk treffandel er ingen sannsynlighetsprognose.")
            if details and details.get(symbol):
                from assessment_ui import explain
                explain(details[symbol])
    with st.expander("Regler og begrensninger"):
        st.write("Kjøp krever minst tre av fire positive trendmål, positiv teknisk rangscore og minst 10 samlede poeng. "
                 "Det kreves også risiko i NOK innenfor grensen og målt omsetning på minst én million kroner. "
                 "Selg krever minst tre negative trendmål, negativ rangscore og høyst −10 samlede poeng. "
                 "Hold er øvrige tilfeller med tilstrekkelige kursdata. Poenggrensene er forsøksverdier.")
        st.caption("Nyheter kan påvirke poengsummen. Indikasjonene er ikke testet med historiske nyheter. Ingen ordre sendes.")
