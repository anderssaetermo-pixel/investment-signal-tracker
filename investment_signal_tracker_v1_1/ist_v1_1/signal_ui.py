"""Signal dashboard. Portfolio access is opt-in and read only."""
import pandas as pd
import streamlit as st
from trade_signals import GROUPS, RULE, universe, calculate, board, simulation
from tracker import stats


def read_holdings(symbols,demo,group):
    if not demo and st.checkbox("Bruk beholdning fra Min portefølje",key="read_holdings"):
        from portfolio_tracking import access_store
        from portfolio_journal import balance
        store=access_store(show_login=False)
        if store is None:
            st.info("Logg inn via Min portefølje eller fjern avkrysningen for å velge manuelt.")
            return None
        try:
            entries={e["id"]:e["portfolio"] for e in store.list()}
        except Exception:
            st.error("Kunne ikke lese porteføljen. Ingen signaler beregnet.")
            return None
        if not entries:
            st.info("Fant ingen lagret portefølje.")
            return None
        selected=st.selectbox("Beholdning",list(entries),format_func=lambda i:entries[i]["name"]+" · "+entries[i]["mode"])
        try:
            held=set(balance(entries[selected])["holdings"])
        except (ValueError,KeyError,TypeError):
            st.error("Beholdningen kunne ikke beregnes.")
            return None
        if held-set(symbols):
            st.warning(f"{len(held-set(symbols))} posisjoner er utenfor det valgte markedet.")
        return held
    return set(st.multiselect("Aksjer du eier i dette markedet",symbols,key=f"owned_{group}_{demo}",
                              help="Tomt valg betyr ingen beholdning. Valget gjelder bare i denne økten."))


def show_signals(snap,rank,news_details):
    st.subheader("Kjøps- og salgssignaler")
    st.caption("Eksperimentell trendregel · siste avsluttede handelsdag · lokal valuta · ingen automatisk handel")
    groups=[k for k in GROUPS if len(universe(snap['symbols'],k))>=5]
    if not groups:
        st.info("Velg Oslo Børs, USA, Europa (London) eller Asia (Tokyo) og oppdater kursene.")
        return
    group=st.selectbox("Signalmarked",groups)
    symbols=universe(snap['symbols'],group)
    held=read_holdings(symbols,snap['demo'],group)
    if held is None:
        return
    try:
        benchmark={"Oslo Børs":"OSEBX.OL","USA":"SPY"}.get(group)
        data=calculate(snap['prices'],symbols,snap['unadjusted'],benchmark)
        rows=board(data,held,pd.Timestamp.now(tz="UTC").date())
    except ValueError as exc:
        st.warning(str(exc))
        return
    rows=rows.merge(rank[["Ticker","Samlet","Nyhetspoeng","Utsikt","Nyhetsbilde"]],on="Ticker",how="left")
    st.caption("Signal følger trendregelen. Utsikt inkluderer aktive nyheter. Historikktesten nedenfor gjelder bare trendregelen.")
    missing=rows.Signal.eq('Mangler data')
    st.caption(f"{rows.Kursdato.iloc[0]} · {len(rows)-missing.sum()} av {len(rows)} aksjer · {RULE}")
    if missing.any():
        st.warning("Manglende kurser påvirker rangeringen. Uten signal for " + ", ".join(rows.loc[missing,'Ticker']))
    if not held:
        st.info("Ingen beholdning valgt. Velg aksjene du eier for å se Selg eller Behold.")
    cols=st.columns(4)
    labels=['Kjøp','Selg','Behold','Avvent']
    for col,label in zip(cols,labels):
        col.metric(label,int(rows.Signal.eq(label).sum()))
    st.warning("Regelen har ikke dokumentert meravkastning. Kjøp og Selg viser når vilkårene er oppfylt. Sjekk historisk resultat nedenfor.")
    a,b=st.columns(2)
    view=a.selectbox("Vis signaler",['Alle','Kjøp og selg','Min beholdning','Endret siden forrige handelsdag']+labels)
    visible=rows[~missing].copy()
    if st.checkbox("Sorter etter samlet vurdering",value=True):
        visible=visible.sort_values("Samlet",ascending=False)
    if view in labels:
        visible=visible[visible.Signal.eq(view)]
    elif view=='Kjøp og selg':
        visible=visible[visible.Signal.isin(labels[:2])]
    elif view=='Min beholdning':
        visible=visible[visible.Eier]
    elif view=='Endret siden forrige handelsdag':
        visible=visible[visible.Endret]
    exported=rows.assign(Demo=snap['demo'],Marked=group)
    b.download_button("Last ned alle signaler",exported.to_csv(index=False).encode('utf-8-sig'),
                      ('demo_' if snap['demo'] else '')+'signaler_'+rows.Kursdato.iloc[0]+'.csv')
    if visible.empty:
        st.info("Ingen treff i valgt filter.")
    else:
        display=visible[['Signal','Ticker','Navn','Utsikt','Samlet','Nyhetspoeng','Nyhetsbilde','Forrige','Grunn','Rang','Momentum63','Avstand200']].copy()
        for key in ['Momentum63','Avstand200']:
            display[key]=display[key].map(lambda v:f"{v:+.1%}")
        display.rename(columns={'Momentum63':'63 dager','Avstand200':'Fra SMA200'},inplace=True)
        def highlight(value):
            if value=='Kjøp': return 'background-color:#d4f4e1;color:#135539;font-weight:bold'
            if value=='Selg': return 'background-color:#ffe1dc;color:#90231a;font-weight:bold'
            return ''
        st.dataframe(display.style.map(highlight,subset=['Signal']),hide_index=True,width="stretch")
        ticker=st.selectbox("Se kurs og trend",visible.Ticker.tolist())
        from assessment_ui import explain
        explain(news_details.get(ticker))
        close=data['price'][ticker]
        st.line_chart(pd.DataFrame({'Justert kurs':close,'SMA200':close.rolling(200).mean()}).tail(252))
    with st.expander("Hva utløser signalene?"):
        st.markdown("""**Kjøp** når du ikke eier aksjen, justert kurs ligger over 200-dagerssnittet og utviklingen siste 63 handelsdager er positiv og blant markedets sterkeste tredel.

**Selg** når du eier aksjen og kursen ligger under 200-dagerssnittet eller utviklingen er blant den svakeste tredelen.

**Behold** gjelder øvrige eide aksjer. **Avvent** gjelder øvrige aksjer. Forrige signal bruker dagens beholdningsvalg på forrige handelsdag. Et signal kan vare flere dager.

Hver tredel rundes ned. Like resultater får gjennomsnittsrang. Minst fem og minst 60 % av markedsutvalget må ha 200 sammenhengende kurser. Den separate porteføljebyggeren krever i tillegg egne modelltester og følger andre regler.""")
    st.subheader("Historisk kontroll av signalregelen")
    a,b=st.columns(2)
    period=a.selectbox("Handelsdager",[252,504,1008,2016],index=1 if len(data['price'])>=705 else 0)
    fee=b.number_input("Kostnad per kjøp eller salg (basispunkter)",0,1000,30,step=5)
    try:
        curve,log,names=simulation(data,period,fee)
    except ValueError as exc:
        st.info(str(exc))
        return
    end=curve.iloc[-1]-1
    a,b,c=st.columns(3)
    a.metric("Signal etter kostnader",f"{end.iloc[0]:.1%}")
    b.metric("Kjøp og hold",f"{end.iloc[1]:.1%}")
    c.metric("Gjennomsnittlig aksjeandel",f"{curve.attrs['allocation']:.1%}")
    st.caption(f"{curve.index[0].date()} til {curve.index[-1].date()} · {len(names)} aksjer med komplett testperiode · {len(log)} handler. Testen starter uten beholdning.")
    st.line_chart(curve.iloc[:,:2]*100)
    diff=(end.iloc[4]-end.iloc[5])*100
    st.write(f"Med samme daglige aksjeandel var forskjellen mot lik vekting {diff:+.2f} prosentpoeng før kostnader.")
    with st.expander("Risiko, doble kostnader og simulerte handler"):
        metrics=pd.DataFrame({s:stats(curve[s].pct_change(fill_method=None)) for s in curve}).T
        st.dataframe(metrics.style.format({s:"{:.2f}" if "Sharpe" in s else "{:.1%}" for s in metrics},na_rep="–"))
        st.write(", ".join(names))
        st.dataframe(log)
        st.download_button("Last ned simulering",curve.to_csv(),"signaltest.csv")
        st.download_button("Last ned simulert handelslogg",log.to_csv(index=False),"signalhandler.csv")
    st.caption("Lik startkapital per aksje. Hver del kan stå i kontanter til null rente. Handler til neste justerte sluttkurs med proporsjonal kostnad, uten skatt, valutaveksling, minstegebyr eller sluttsalg. 30 basispunkter er 0,30 %. Samme aksjeandel bruker daglig lik vekting av aksjedelen før kostnader. Dagens utvalg og krav til komplett historikk gir seleksjons- og overlevelsesskjevhet.")
