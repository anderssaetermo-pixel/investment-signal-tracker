import unittest
from datetime import date,datetime,timezone
from unittest.mock import patch
import pandas as pd
import numpy as np
from event_engine import *
from weather_engine import *

class NewsTests(unittest.TestCase):
    def test_rules(self):
        self.assertEqual(classify("Equinor raises guidance")[1],2)
        self.assertEqual(classify("Equinor issues profit warning")[1],-2)
        self.assertEqual(classify("Mowi vinner kontrakt")[1],1)
        self.assertEqual(classify("Mowi vurderer oppkjøp")[1],0)
        self.assertIsNone(classify("Equinor may raise guidance")[1])
        self.assertIsNone(classify("Equinor cuts guidance and share buyback")[1])
    def test_title_match_and_duplicates(self):
        now=datetime(2026,12,16,tzinfo=timezone.utc)
        a=article("EQNR.OL","Equinor raises guidance","https://source.test/a?utm_source=z","Source",now,"Publisert","Yahoo Finance")
        b=article("EQNR.OL","Equinor raises guidance","https://source2.test/a","Other",now,"Først sett","GDELT")
        c=article("EQNR.OL","Other company issues profit warning","https://source.test/other","Source",now,"Først sett","GDELT")
        items=merge_articles([[a],[b,c]],7,now)
        self.assertEqual(len(items),2)
        self.assertEqual(summary(items,now)["score"],100)
        self.assertFalse(c.matched)
    def test_safe_links(self):
        self.assertIsNone(safe_url("javascript:alert(1)"))
        self.assertIsNone(safe_url("https://name:pass@example.com/"))
        self.assertEqual(safe_url("https://a.test/x?foo=2&utm_source=1#p"),"https://a.test/x?foo=2")
    def test_undated_or_stale(self):
        now=datetime(2026,12,16,tzinfo=timezone.utc)
        a=article("MOWI.OL","Mowi profit warning","https://a.test/a","a","2026-11-22T00:00:00Z","Publisert","GDELT")
        b=article("MOWI.OL","Mowi profit warning","https://a.test/b","a",None,"Publisert","GDELT")
        result=merge_articles([[a,b]],7,now)
        self.assertEqual(len(result),1)
        self.assertIsNone(summary(result,now)["score"])
    def test_gdelt_parsing(self):
        a=unpack_gdelt({"articles":[{"title":"Mowi profit warning","url":"https://a.test/a","domain":"a.test","seendate":"20261215T101010Z"}]},"MOWI.OL")
        self.assertEqual(a[0].direction,-2); self.assertEqual(a[0].time_kind,"Først sett (UTC)")
        self.assertEqual(unpack_gdelt({"articles":[]},"MOWI.OL"),[])
        with self.assertRaises(ValueError): unpack_gdelt({"error":"bad"},"MOWI.OL")
    def test_query_mapping(self):
        self.assertIn("Apple Inc",query_for("AAPL"))
        with self.assertRaises(ValueError): query_for("arbitrary injected query")
    def test_yahoo_formats(self):
        rows=unpack_yahoo([{"content":{"title":"Mowi share buyback","canonicalUrl":{"url":"https://a.test/b"},"pubDate":"2026-12-14T10:00:00Z","provider":{"displayName":"a"}}}],"MOWI.OL")
        self.assertEqual(rows[0].direction,1)

class WeatherTests(unittest.TestCase):
    def test_valid_profiles(self):
        for r in exposure_table():
            for e in exposures(r["Ticker"]):
                self.assertIn(e.kind,METRICS); self.assertTrue(-90<=e.latitude<=90); self.assertTrue(-180<=e.longitude<=180)
        self.assertEqual(exposures("MOWI.OL")[0].kind,"sjømat"); self.assertEqual(exposures("NG=F")[0].kind,"gass")
        self.assertEqual(exposures("NHY.OL")[0].kind,"kraft")
        self.assertEqual(exposures("MSFT"),())
    def test_degree_days(self):
        df=pd.DataFrame({"temperature_2m_max":[10.,27.,np.nan],"temperature_2m_min":[0.,19.,1.]})
        x=add_degree_days(df)
        self.assertEqual(x.hdd.iloc[0],13); self.assertEqual(x.cdd.iloc[1],5); self.assertTrue(pd.isna(x.hdd.iloc[2]))
    def test_year_boundary(self):
        future=pd.DataFrame({"precipitation_sum":[4]*7},index=pd.date_range("2026-12-29",periods=7))
        hist=pd.DataFrame({"precipitation_sum":2.},index=pd.date_range("2020-01-01","2026-12-15"))
        self.assertEqual(same_window(hist,future,"precipitation_sum","sum"),[14]*5)
        row=metrics(exposures("ZW=F")[0],future,hist)[0]
        self.assertEqual(row["Avvik"],14); self.assertEqual(row["Væravvik"],"Over alle referanseperioder")
    def test_missing_data_no_imputation(self):
        f=pd.DataFrame({"precipitation_sum":[1,np.nan,2]},index=pd.date_range("2026-12-17",periods=3))
        self.assertIsNone(metrics(exposures("ZW=F")[0],f,pd.DataFrame())[0]["Prognose"])
    def test_land_forecast(self):
        daily={"time":pd.date_range("2026-12-16",periods=8).strftime("%Y-%m-%d").tolist()}
        daily.update({field:[3]*8 for field in LAND_FIELDS})
        with patch("weather_engine.get_json",return_value={"daily":daily}) as call:
            f=forecast(exposures("ZW=F")[0],date(2026,12,16))
            self.assertEqual(len(f),7); self.assertEqual(str(f.index[0].date()),"2026-12-17")
            self.assertTrue(call.call_args.args[0].startswith("https://api.open-meteo.com/"))
    def test_marine_forecast(self):
        ix=pd.date_range("2026-12-16",periods=7*24,freq="h")
        hourly={"time":ix.strftime("%Y-%m-%dT%H:%M").tolist(),"wave_height":[1.] * len(ix),"sea_surface_temperature":[10.]*len(ix)}
        with patch("weather_engine.get_json",return_value={"hourly":hourly}):
            f=forecast(exposures("MOWI.OL")[0],date(2026,12,16))
            self.assertEqual(len(f),6);self.assertEqual(metrics(exposures("MOWI.OL")[0],f,pd.DataFrame())[0]["Prognose"],10.)
            self.assertIsNone(metrics(exposures("MOWI.OL")[0],f,pd.DataFrame())[0]["Avvik"])
    def test_incomplete_marine_window(self):
        ix=pd.date_range("2026-12-16",periods=6*24,freq="h")
        hourly={"time":ix.strftime("%Y-%m-%dT%H:%M").tolist(),"wave_height":[1.] * len(ix),"sea_surface_temperature":[10.]*len(ix)}
        with patch("weather_engine.get_json",return_value={"hourly":hourly}):
            f=forecast(exposures("MOWI.OL")[0],date(2026,12,16))
            self.assertEqual(len(f),6)
            self.assertIsNone(metrics(exposures("MOWI.OL")[0],f,pd.DataFrame())[0]["Prognose"])
    def test_bad_payload(self):
        with self.assertRaises(ValueError): frame_from({}, "daily", LAND_FIELDS)
