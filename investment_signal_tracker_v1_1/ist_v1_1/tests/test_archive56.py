import unittest
from unittest.mock import patch
import pandas as pd
from daily_prices import read_csv,to_csv,fetch
from price_archive import parquet


class Archive(unittest.TestCase):
    def setUp(self):
        self.f=pd.DataFrame({"Open":[1.,3.],"Close":[2.,4.],"Adj Close":[1.,4.],"Volume":[300.,400.]},index=pd.bdate_range("2005-01-03",periods=2))

    def test_layout(self):
        frames={"EQNR.OL":self.f,"ABC":self.f}
        for data in [to_csv(frames),parquet(frames),to_csv(frames).replace(b",",b";").replace(b".0",b",0")]:
            with patch("price_archive.BATCH",1):
                out=read_csv(data,["EQNR.OL"])
                self.assertEqual(list(out),["EQNR.OL"])
                pd.testing.assert_frame_equal(out["EQNR.OL"],self.f,check_names=False,check_freq=False)

    def test_duplicates(self):
        with patch("price_archive.BATCH",1),self.assertRaises(ValueError):
            read_csv(parquet({"A":pd.concat([self.f,self.f])}),["A"])

    def test_long(self):
        calls=[]
        def fake(names,**kw):
            calls.append(kw)
            return self.f
        fetch(["EQNR.OL"],"30y",fake,pd.Timestamp("2026-12-18"))
        self.assertEqual(calls[0]["start"],"1996-12-18")
