"""Weather exposure proxies, not a validated price or portfolio model."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date,timedelta
import numpy as np
import pandas as pd
from event_engine import get_json
from tracker import REGIONS, RELATED, ASSETS

@dataclass(frozen=True)
class Exposure:
    area: str
    latitude: float
    longitude: float
    kind: str
    mechanism: str
    level: str

CROP = "Nedbør, varme og kulde kan påvirke avling/tilbud. Sesong og vekstfase er avgjørende."
GAS = "Temperaturavvik kan påvirke oppvarmings- og kjølebehov; lager, eksport og produksjon kan dominere."
MARINE = "Vind og bølger kan begrense operasjoner, transport og produksjon; faktisk driftsområde og beredskap avgjør."
FISH = "Overflatetemperatur og bølger er miljøindikatorer. Biologi, lokal dybde, oksygen og lokalitet er ikke modellert."
HYDRO = "Nedbør og temperatur påvirker hydrologi, men kraftpris avhenger også av magasiner, nett og etterspørsel."
CROPS = ("ZW=F","ZC=F","ZS=F","KC=F","CC=F","SB=F")
PROFILES = {}
for symbol in CROPS:
    PROFILES[symbol]=tuple(Exposure(a,lat,lon,"landbruk",CROP,"Direkte råvareproxy") for a,lat,lon in REGIONS[symbol])
PROFILES["NG=F"]=tuple(Exposure(a,lat,lon,"gass",GAS,"Direkte etterspørselsproxy") for a,lat,lon in REGIONS["NG=F"])
PROFILES["UNG"]=tuple(Exposure(x.area,x.latitude,x.longitude,x.kind,GAS,"Indirekte fondseksponering") for x in PROFILES["NG=F"])
PROFILES["DBA"]=tuple(Exposure(x.area,x.latitude,x.longitude,x.kind,CROP,"Indirekte fondseksponering") for s in CROPS for x in PROFILES[s][:1])
PROFILES["CL=F"]=(Exposure("Mexicogolfen, offshore",27.5,-90,"hav",MARINE,"Direkte tilbudsproxy"),)
PROFILES["BZ=F"]=(Exposure("Nordsjøen, offshore",58.1,2.4,"hav",MARINE,"Direkte tilbudsproxy"),)
PROFILES["USO"]=tuple(Exposure(x.area,x.latitude,x.longitude,x.kind,MARINE,"Indirekte fondseksponering") for x in PROFILES["CL=F"])
for symbol in ("EQNR.OL","AKRBP.OL","VAR.OL","BNOR.OL","ODL.OL","DOFG.OL","SOFF.OL","SUBC.OL","AKSO.OL"):
    PROFILES[symbol]=(Exposure("Nordsjøen, offshore",58.1,2.4,"hav",MARINE,"Regional driftsproxy"),)
PROFILES["XOM"]=(Exposure("Mexicogolfen, offshore",27.5,-90,"hav",MARINE,"Regional driftsproxy"),)
PROFILES["CVX"]=PROFILES["XOM"]
for symbol in ("FRO.OL","BWLPG.OL","HAFNI.OL","HAUTO.OL","WAWI.OL","ODF.OL"):
    PROFILES[symbol]=(Exposure("Nordsjø / Atlanterhav, eksempelrute",56.0,2.0,"hav",MARINE,"Illustrativ ruteproxy"),)
for symbol in ("MOWI.OL","SALM.OL","LSG.OL","AUSS.OL","GSF.OL"):
    PROFILES[symbol]=(Exposure("Vestlandskysten, åpent hav",60.1,4.4,"sjømat",FISH,"Regional miljøproxy"),
                      Exposure("Trøndelagskysten, åpent hav",64.4,9.8,"sjømat",FISH,"Regional miljøproxy"))
PROFILES["BAKKA.OL"]=(Exposure("Færøyene, åpent hav",62.1,-7.4,"sjømat",FISH,"Regional miljøproxy"),)
for symbol in ("NHY.OL","ELK.OL","YAR.OL"):
    PROFILES[symbol]=(Exposure("Vestlandet, vassdragsproxy",60.65,6.73,"kraft",HYDRO,"Indirekte kraftprisproxy"),)
for crop in CROPS:
    for symbol in RELATED.get(crop,[]):
        if symbol not in ASSETS or symbol in ("YAR.OL",): continue
        x=PROFILES[crop][0]
        prior=PROFILES.get(symbol,())
        PROFILES[symbol]=prior+(Exposure(x.area,x.latitude,x.longitude,x.kind,
                       "Indirekte råvarekostnad/volum. Sikring, produktmiks og prisovervelting kan endre effekten.","Indirekte råvareproxy"),)

LAND_FIELDS=("temperature_2m_max","temperature_2m_min","precipitation_sum","wind_gusts_10m_max","snowfall_sum")
MARINE_FIELDS=("wave_height","sea_surface_temperature")
FIELD_LABELS={"temperature_2m_max":"Maks lufttemperatur (°C)","temperature_2m_min":"Min lufttemperatur (°C)",
              "precipitation_sum":"Nedbør (mm)","wind_gusts_10m_max":"Vindkast (km/t)","snowfall_sum":"Snøfall (cm)",
              "wave_height":"Daglig maks signifikant bølgehøyde (m)","sea_surface_temperature":"Overflatetemperatur sjø (°C)"}
METRICS = {
    "landbruk":[("Nedbør","precipitation_sum","sum","mm"),("Gj.sn. maks temperatur","temperature_2m_max","mean","°C"),
                 ("Kaldeste natt","temperature_2m_min","min","°C")],
    "gass":[("Oppvarmingsgrad­dager","hdd","sum","°C-d"),("Kjølegrad­dager","cdd","sum","°C-d"),
            ("Gj.sn. maks temperatur","temperature_2m_max","mean","°C")],
    "kraft":[("Nedbør","precipitation_sum","sum","mm"),("Snøfall","snowfall_sum","sum","cm"),("Gj.sn. maks temperatur","temperature_2m_max","mean","°C")],
    "hav":[("Største signifikante bølgehøyde","wave_height","max","m"),("Gj.sn. signifikant bølgehøyde","wave_height","mean","m")],
    "sjømat":[("Gj.sn. overflatetemperatur sjø","sea_surface_temperature","mean","°C"),("Største signifikante bølgehøyde","wave_height","max","m")],
}
def exposures(symbol): return PROFILES.get(symbol,())

def frame_from(data,key,fields):
    if not isinstance(data,dict) or key not in data: raise ValueError("Værkilden returnerte ikke forventede data.")
    raw=data[key]
    if not isinstance(raw,dict) or not isinstance(raw.get("time"),list) or not raw["time"]: raise ValueError("Værdata mangler tidsstempel.")
    idx=pd.to_datetime(raw["time"],errors="coerce",utc=True)
    if idx.isna().any(): raise ValueError("Ugyldig tidsstempel i værdata.")
    cols={}
    for field in fields:
        if field in raw and isinstance(raw[field],list) and len(raw[field])==len(idx):
            cols[field]=pd.to_numeric(pd.Series(raw[field]),errors="coerce").to_numpy()
    if not cols: raise ValueError("Ingen forventede værvariabler i svaret.")
    out=pd.DataFrame(cols,index=idx.tz_convert(None)).sort_index()
    return out[~out.index.duplicated(keep="last")].replace([np.inf,-np.inf],np.nan)

def add_degree_days(frame):
    x=frame.copy()
    if {"temperature_2m_max","temperature_2m_min"}.issubset(x):
        avg=(x.temperature_2m_max+x.temperature_2m_min)/2
        x["hdd"]=(18-avg).clip(lower=0)
        x["cdd"]=(avg-18).clip(lower=0)
    return x

def forecast(exposure,today=None):
    today=today or date.today()
    if exposure.kind in ("hav","sjømat"):
        d=get_json("https://marine-api.open-meteo.com/v1/marine",{"latitude":exposure.latitude,"longitude":exposure.longitude,
                   "hourly":",".join(MARINE_FIELDS),"forecast_days":7,"timezone":"UTC","cell_selection":"sea"})
        raw=frame_from(d,"hourly",MARINE_FIELDS)
        # Use complete forecast hours for six whole upcoming UTC dates, exclude current partial day.
        idx=raw.index
        raw=raw[(idx.date>today)&(idx.date<=today+timedelta(days=6))]
        if raw.empty: raise ValueError("Ingen fremtidige marine prognoser.")
        # Preserve measured frequency and avoid incomplete daily aggregates.
        daily=raw.resample("D").agg({"wave_height":"max","sea_surface_temperature":"mean"} if set(MARINE_FIELDS).issubset(raw) else {k:"max" if k=="wave_height" else "mean" for k in raw})
        counts=raw.resample("D").count()
        daily=daily.where(counts>=24).reindex(pd.date_range(today+timedelta(days=1),periods=6,freq="D"))
        if not daily.notna().any().any(): raise ValueError("Ingen komplette marine prognosedøgn.")
        return daily
    d=get_json("https://api.open-meteo.com/v1/forecast",{"latitude":exposure.latitude,"longitude":exposure.longitude,
                  "daily":",".join(LAND_FIELDS),"forecast_days":8,"timezone":"UTC","wind_speed_unit":"kmh","temperature_unit":"celsius","precipitation_unit":"mm"})
    f=frame_from(d,"daily",LAND_FIELDS)
    f=f[(f.index.date>today)&(f.index.date<=today+timedelta(days=7))]
    if len(f)!=7: raise ValueError("Prognosen har ikke sju fullstendige kalenderdatoer.")
    return add_degree_days(f)

def history(exposure,today=None):
    if exposure.kind in ("hav","sjømat"): return pd.DataFrame()
    today=today or date.today()
    d=get_json("https://archive-api.open-meteo.com/v1/archive",{"latitude":exposure.latitude,"longitude":exposure.longitude,
                  "daily":",".join(LAND_FIELDS),"start_date":str(today-timedelta(days=365*6+10)),
                  "end_date":str(today-timedelta(days=8)),"timezone":"UTC","wind_speed_unit":"kmh","temperature_unit":"celsius","precipitation_unit":"mm"},timeout=25)
    return add_degree_days(frame_from(d,"daily",LAND_FIELDS))

def _agg(series,method):
    if not len(series) or series.isna().any(): return None
    val=float(getattr(series,method)())
    return val if np.isfinite(val) else None

def same_window(hist,future,field,method):
    """Five previous year-shifted (including cross-New-Year) complete windows, no future leakage."""
    if hist.empty or field not in hist or future.empty: return []
    first=pd.Timestamp(future.index[0]); length=len(future); values=[]
    for yr in range(1,6):
        try: start=first.replace(year=first.year-yr)
        except ValueError: continue
        idx=pd.date_range(start,periods=length,freq="D")
        x=_agg(hist[field].reindex(idx),method)
        if x is not None: values.append(x)
    return values

def metrics(exposure,future,hist):
    rows=[]
    for label,field,method,unit in METRICS[exposure.kind]:
        # Daily marine wave series contains daily maximum; its week mean is mean daily maximum.
        if exposure.kind=="hav" and method=="mean": label="Gj.sn. daglig maks bølgehøyde"
        value=_agg(future[field],method) if field in future else None
        samples=same_window(hist,future,field,method)
        baseline=float(np.mean(samples)) if len(samples)>=3 else None
        deviation=value-baseline if value is not None and baseline is not None else None
        assessment="Ingen sesongreferanse"
        if value is None: assessment="Ufullstendige data"
        elif baseline is not None:
            if value>max(samples): assessment="Over alle referanseperioder"
            elif value<min(samples): assessment="Under alle referanseperioder"
            else: assessment="Innen historisk spenn"
        rows.append({"Variabel":label,"Prognose":value,"Referanse":baseline,"Avvik":deviation,"Enhet":unit,"Referanseår":len(samples),"Væravvik":assessment})
    return rows

def exposure_table():
    return [{"Ticker":s,"Navn":ASSETS[s][0],"Marked":ASSETS[s][1],"Type":x[0].kind,"Eksponering":x[0].level,
             "Representative områder":", ".join(dict.fromkeys(e.area for e in x))} for s,x in PROFILES.items() if x and s in ASSETS]
