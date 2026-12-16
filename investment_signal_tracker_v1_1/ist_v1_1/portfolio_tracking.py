"""Streamlit UI for authenticated, cross-device portfolio tracking."""
from __future__ import annotations
import json
from datetime import date
import pandas as pd
import streamlit as st
import yfinance as yf

from weather_engine import exposures
from tracker import ASSETS
from portfolio_builder import HORIZONS
from portfolio_journal import (new_portfolio, add_event, balance, capture, quote_symbols,
                               mark_to_nok, earliest_event_date, from_proposal)
from portfolio_store import PortfolioStore, ConflictError, owner_key, log_database_error

HORIZON_OPTIONS=["Ikke satt",*HORIZONS]

def configuration():
    """Return configured secrets only; never display or cache their contents."""
    try:
        auth=st.secrets["auth"]
        portfolio=st.secrets["portfolio"]
        required=("redirect_uri","cookie_secret","client_id","client_secret","server_metadata_url")
        if not all(str(auth.get(k,"")).strip() for k in required):
            return None
        emails=portfolio.get("allowed_emails",[])
        dsn=portfolio.get("database_url","")
        if not isinstance(emails,(list,tuple)) or not emails or not str(dsn).strip():
            return None
        if not auth.get("server_metadata_url","").startswith("https://accounts.google.com/"):
            return None
        return str(dsn),list(emails)
    except (KeyError,FileNotFoundError,TypeError):
        return None

@st.cache_data(ttl=120,show_spinner=False)
def _database_health():
    """One read-only diagnostic per server process, without caching private data."""
    cfg=configuration()
    if cfg is None:
        return "CONFIG"
    try:
        PortfolioStore(cfg[0],"0"*64).check_read()
        return "OK"
    except Exception as exc:
        return log_database_error(exc)


def access_store(show_login=True):
    cfg=configuration()
    if cfg is None:
        if show_login:
            st.info("Privat lagring er klargjort, men Google-innlogging og Neon-database må aktiveres i Streamlit Secrets. Ingen porteføljedata er lagret før dette er konfigurert.")
        return None
    if not st.user.is_logged_in:
        if show_login:
            st.write("Logg inn med den godkjente Google-kontoen din for å åpne og lagre porteføljer.")
            if _database_health()=="OK":
                st.caption("Databaseforbindelse: OK (skrivebeskyttet test).")
            else:
                st.caption("Databaseforbindelse: ikke bekreftet.")
            if st.button("Logg inn med Google",key="journal_login",type="primary"):
                st.login()
        return None
    try:
        key=owner_key(st.user.to_dict(),cfg[1])
        store=PortfolioStore(cfg[0],key)
        display_name=st.user.get("email","Innlogget")
        if show_login:
            c1,c2=st.columns([4,1])
            c1.caption(f"Innlogget: {display_name} · privat lagring")
            if c2.button("Logg ut",key="journal_logout"):
                st.logout()
        return store
    except PermissionError:
        if show_login:
            st.error("Denne Google-kontoen har ikke tilgang. Bruk kontoen som er autorisert i appens Secrets.")
            if st.button("Bytt konto",key="journal_bad_account"):
                st.logout()
        return None
    except Exception:
        if show_login: st.error("Databasekonfigurasjonen er ugyldig. Kontroller Streamlit Secrets.")
        return None

def _latest_quotes(tickers):
    """Fetch on request without using an application cache."""
    symbols=quote_symbols(tickers)
    if not symbols: return {}
    raw=yf.download(symbols,period="1mo",interval="1d",auto_adjust=False,group_by="ticker",
                    threads=4,progress=False,timeout=15)
    if raw is None or raw.empty:
        raise ValueError("Kursleverandøren svarte uten data")
    cols={}
    if isinstance(raw.columns,pd.MultiIndex):
        for s in symbols:
            if (s,"Close") in raw.columns: cols[s]=raw[(s,"Close")]
            elif ("Close",s) in raw.columns: cols[s]=raw[("Close",s)]
    elif len(symbols)==1 and "Close" in raw.columns: cols[symbols[0]]=raw["Close"]
    return mark_to_nok(pd.DataFrame(cols),tickers)

def _nok(n):
    return f"{float(n):,.0f} kr".replace(","," ")

def _save(store,p,revision,msg):
    try:
        store.save(p,revision)
    except ConflictError as e:
        st.warning(str(e))
        return
    except Exception:
        st.error("Kunne ikke lagre oppdateringen. Kontroller databasetilkoblingen og last siden på nytt.")
        return
    st.session_state["journal_flash"]=msg
    st.rerun()

def render_proposal_save(trades,capital,is_demo):
    if is_demo:
        st.caption("Syntetiske testdata kan ikke lagres som en ekte papirportefølje.")
        return
    st.subheader("Følg dette forslaget over tid")
    store=access_store(show_login=False)
    if store is None:
        st.info("Logg inn under «Min portefølje» for å kunne lagre kjøpsforslaget. Kjøp blir kun registrert som hypotetiske handler.")
        return
    with st.form("save_proposal"):
        name=st.text_input("Navn på papirportefølje",value=f"Forslag {date.today().isoformat()}",max_chars=80)
        st.caption("Oppretter en ny papirportefølje med de foreslåtte antallene, referansekursene og estimerte kostnadene. Ingen faktiske kjøp.")
        submit=st.form_submit_button("Lagre forslag som papirportefølje",type="primary")
    if submit:
        try:
            p=from_proposal(name,trades,capital)
        except ValueError as e:
            st.error(str(e)); return
        try:
            store.initialize()
            store.create(p)
        except Exception:
            st.error("Kunne ikke lagre i databasen. Konfigurer eller kontroller Neon-tilkoblingen.")
            return
        st.session_state["journal_flash"]="Papirporteføljen er lagret."
        st.success("Papirporteføljen er lagret. Åpne «Min portefølje» for å følge den.")

def _history_frame(p):
    return pd.DataFrame([{"Oppdatert UTC":x["timestamp"],"Totalverdi NOK":float(x["value"]),
                          "Netto innskudd NOK":float(x["net_deposits"]),"Resultat NOK":float(x["profit"]),
                          "Kontanter NOK":float(x["cash"]),"Investert NOK":float(x["invested"]),
                          "Realisert NOK":float(x["realized"]),"Urealisert NOK":float(x["unrealized"])}
                         for x in p["snapshots"]])

def render_portfolio_page():
    st.subheader("Min portefølje")
    st.caption("Privat porteføljeloggbok. Registrer faktiske eller hypotetiske handler og oppdater siste avsluttede dagskurser ved behov.")
    store=access_store()
    if store is None: return
    if msg:=st.session_state.pop("journal_flash",None):
        st.success(msg)
    try:
        store.initialize()
        entries=store.list()
    except Exception as exc:
        code=log_database_error(exc)
        st.error(f"Neon-databasen kan ikke leses (feilkode: {code}). Ingen data er endret.")
        return

    with st.expander("Opprett ny portefølje",expanded=not entries):
        with st.form("create_journal_portfolio"):
            name=st.text_input("Porteføljenavn",max_chars=80)
            mode=st.radio("Porteføljetype",["Faktiske handler","Papirportefølje"],horizontal=True)
            a,b=st.columns(2)
            start=a.date_input("Startdato",value=date.today(),max_value=date.today(),min_value=date(2000,1,1))
            initial=b.number_input("Startkapital (NOK)",min_value=0.,max_value=100000000.,value=25000.,step=1000.)
            create=st.form_submit_button("Opprett portefølje",type="primary")
        if create:
            try: p=new_portfolio(name,mode,initial,start)
            except ValueError as e:
                st.error(str(e)); return
            try: store.create(p)
            except Exception:
                st.error("Oppretting mislyktes. Last inn på nytt før du prøver igjen."); return
            # Do not carry private portfolio contents in session state.
            st.session_state["journal_selected"]=p["id"]
            st.session_state["journal_flash"]="Portefølje opprettet."
            st.rerun()
    if not entries:
        st.info("Opprett en portefølje eller lagre et forslag fra porteføljebyggeren.")
        return
    by_id={x["id"]:x for x in entries}
    chosen=st.selectbox("Velg lagret portefølje",list(by_id),key="journal_selected",
                         format_func=lambda x:f'{by_id[x]["portfolio"]["name"]} · {by_id[x]["portfolio"]["mode"]}')
    entry=by_id[chosen]; p=entry["portfolio"]; revision=entry["revision"]
    b=balance(p); last=p["snapshots"][-1] if p["snapshots"] else None
    st.caption(f'Startdato: {p["start_date"]} · {len(p["events"])} registreringer · {len(p["snapshots"])} verdioppdateringer')
    if st.button("Oppdater porteføljekurser og lagre verdi",type="primary",width="stretch",key="journal_refresh"):
        try:
            with st.spinner("Henter siste avsluttede dagskurser og valutakurser …"):
                marks=_latest_quotes(list(b["holdings"]))
                updated=capture(p,marks)
        except ValueError as e:
            st.warning(str(e)); return
        except Exception:
            st.error("Kursoppdateringen mislyktes. Sist lagrede verdi er beholdt."); return
        _save(store,updated,revision,"Kurser og porteføljeverdi oppdatert.")
    if last and last["event_count"]!=len(p["events"]):
        st.warning("Det er registrert handler eller kontantbevegelser etter siste verdioppdatering. Oppdater kursene for å se dagens estimerte verdi.")
    a,c,d,e=st.columns(4)
    a.metric("Sist beregnet verdi",_nok(last["value"]) if last else "–")
    result_pct=(float(last["profit"])/float(last["net_deposits"])*100
                if last and float(last["net_deposits"])>0 else None)
    c.metric("Resultat i NOK",_nok(last["profit"]) if last else "–",
             delta=f"{result_pct:+.1f} % av netto innskudd" if result_pct is not None else None)
    d.metric("Kontanter nå",_nok(b["cash"]))
    e.metric("Netto innskudd nå",_nok(b["net_deposits"]))
    if last:
        st.caption(f'Siste oppdatering (UTC): {last["timestamp"]} · estimerte NOK-verdier fra siste tilgjengelige avsluttede kursdag, ikke sanntidskurser.')
        a,c,d=st.columns(3)
        a.metric("Realisert resultat",_nok(b["realized"]))
        c.metric("Urealisert ved siste oppdatering",_nok(last["unrealized"]))
        d.metric("Registrert utbytte",_nok(b["dividends"]))
        frame=_history_frame(p)
        st.markdown("**Verdiutvikling over tid**")
        if len(frame)>1:
            chart=frame.copy()
            chart["Oppdatert UTC"]=pd.to_datetime(chart["Oppdatert UTC"],utc=True)
            chart=chart.sort_values("Oppdatert UTC").drop_duplicates("Oppdatert UTC",keep="last").set_index("Oppdatert UTC")
            st.line_chart(chart[["Totalverdi NOK","Netto innskudd NOK"]],color=["#087f83","#9badbf"])
            st.line_chart(chart[["Resultat NOK"]],color="#087f83")
        else:
            st.info("Første måling er lagret. Oppdater senere for å bygge en tidsserie.")
        st.caption("Resultat = porteføljeverdi minus netto innskudd (innskudd − uttak). Prosenten er resultat delt på positivt netto innskudd, ikke tidsvektet avkastning ved flere kontantbevegelser. Utbytte og registrerte kostnader er inkludert; skatt er ikke modellert. Verdihistorikken inneholder bare lagrede målinger, ikke etterkonstruerte dagsdata.")
        with st.expander("Alle lagrede verdioppdateringer"):
            st.dataframe(frame.iloc[::-1],hide_index=True,width="stretch")
    else:
        st.info("Ingen verdioppdatering er lagret ennå. Registrer handler og trykk på oppdateringsknappen.")

    st.markdown("**Beholdning nå**")
    if b["holdings"]:
        marks={x["ticker"]:x for x in last["holdings"]} if last and last["event_count"]==len(p["events"]) else {}
        rows=[]
        for ticker,h in b["holdings"].items():
            m=marks.get(ticker)
            total=float(last["value"]) if last and float(last["value"])>0 else None
            rows.append({"Ticker":ticker,"Navn":ASSETS[ticker][0],"Antall":float(h["qty"]),
                         "Kostpris inkl. kjøpsgebyr (NOK)":float(h["basis"]),
                         "Vekt (%)":float(m["value"])/total*100 if m and total else None,
                         "Verdi NOK":float(m["value"]) if m else None,
                         "Urealisert NOK":float(m["gain"]) if m else None,
                         "Tidshorisont (siste kjøp)":h["horizon"] or "Ikke satt",
                         "Kursdato":m["quote_date"] if m else "–",
                         "Væreksponering":exposures(ticker)[0].level if exposures(ticker) else "Ikke kartlagt"})
        st.dataframe(pd.DataFrame(rows),hide_index=True,width="stretch",
                     column_config={"Vekt (%)":st.column_config.NumberColumn(format="%.1f"),
                                    "Verdi NOK":st.column_config.NumberColumn(format="%.2f"),
                                    "Urealisert NOK":st.column_config.NumberColumn(format="%.2f")})
    else:
        st.write("Ingen åpne posisjoner.")

    with st.expander("Registrer handel eller kontantbevegelse",expanded=True):
        action=st.selectbox("Handling",["Kjøp","Salg","Innskudd","Uttak","Utbytte","Splitt"],key="journal_action")
        with st.form("journal_event_"+action):
            day=st.date_input("Handels-/bokføringsdato",value=date.today(),min_value=earliest_event_date(p),max_value=date.today())
            ticker=None; units=price=fee=amount=0; ratio=1; h=""
            if action in ("Kjøp","Salg","Splitt","Utbytte"):
                options=list(b["holdings"]) if action in ("Salg","Splitt") else [s for s,a in ASSETS.items() if a[1]!="Råvarer"]
                if options:
                    ticker=st.selectbox("Instrument",options,format_func=lambda s:f"{s} – {ASSETS[s][0]}")
                else:
                    st.info("Handlingen krever en åpen posisjon.")
            if action in ("Kjøp","Salg"):
                a,c,d=st.columns(3)
                units=a.number_input("Antall",min_value=0.,value=1.,step=1.,format="%.6f")
                price=c.number_input("Faktisk/registrert kurs per enhet i NOK",min_value=0.,value=0.,step=1.,format="%.2f")
                fee=d.number_input("Kjøps-/salgsgebyr inkl. øvrige kostnader (NOK)",min_value=0.,value=0.,step=1.,format="%.2f")
                if action=="Kjøp": h=st.selectbox("Tidshorisont",HORIZON_OPTIONS)
            elif action=="Splitt":
                ratio=st.number_input("Nytt antall per gammel aksje",min_value=0.0001,value=2.,step=.1,format="%.4f")
            else:
                amount=st.number_input("Beløp (NOK)",min_value=0.,value=0.,step=100.)
            save=st.form_submit_button("Lagre registrering",type="primary",disabled=action in ("Salg","Splitt") and ticker is None)
        if save:
            try: updated=add_event(p,action,day,ticker,units,price,fee,amount,ratio,h)
            except ValueError as e: st.error(str(e)); return
            _save(store,updated,revision,"Registreringen er lagret.")

    with st.expander("Handels- og kontantlogg"):
        if p["events"]:
            data=pd.DataFrame(p["events"]).drop(columns=["id","logged_at"],errors="ignore")
            st.dataframe(data.iloc[::-1],hide_index=True,width="stretch")
        else: st.caption("Ingen registreringer.")
        st.caption("Kostpris er vektet gjennomsnitt inkludert kjøpskostnader for analyse, ikke skattemessig FIFO. Registrer utbytte og aksjesplitter manuelt. Kjøps- og salgskurs må legges inn i NOK; ingen ordre sendes.")
    st.download_button("Eksporter privat porteføljeloggbok (JSON)",json.dumps(p,ensure_ascii=False,indent=2),"portefoljelogg.json","application/json",key="journal_export")
    if last:
        st.download_button("Eksporter verdiutvikling (CSV)",_history_frame(p).to_csv(index=False).encode("utf-8-sig"),"portefoljehistorikk.csv","text/csv",key="journal_export_csv")
    with st.expander("Slett portefølje"):
        sure=st.checkbox("Jeg bekrefter at hele porteføljen og historikken skal slettes",key="journal_delete_confirm_"+chosen)
        if st.button("Slett permanent",disabled=not sure,key="journal_delete_"+chosen):
            try: store.delete(chosen,revision)
            except ConflictError as e: st.warning(str(e)); return
            except Exception: st.error("Sletting mislyktes. Ingen bekreftet endring."); return
            st.session_state["journal_flash"]="Portefølje slettet."
            st.rerun()
