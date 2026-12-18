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

    def test_increment(self):
        from tempfile import TemporaryDirectory
        from rolling_archive import refresh
        f=pd.concat([self.f]*50,ignore_index=True)
        f.index=pd.bdate_range("2005-01-03",periods=len(f))
        calls=[]
        def fake(names,**kwargs):
            calls.append(kwargs)
            return f.loc[kwargs["start"]:]
        with TemporaryDirectory() as path:
            for i in (97,98):
                result=refresh(["DNB.OL"],"30y",f.index[i],path,fake)
                self.assertEqual(len(result["DNB.OL"]),i)
            self.assertEqual((f.index[98]-pd.Timestamp(calls[-1]["start"])).days,45)
            f["Adj Close"]*=.9
            out=refresh(["DNB.OL"],"30y",f.index[99],path,fake)
            self.assertTrue(calls[-1]["start"].startswith("1975"))
            self.assertEqual(out["DNB.OL"].iloc[0]["Adj Close"],.9)

    def test_index(self):
        from oslo_history import reference,supplement
        idx=pd.bdate_range("2020-01-01",periods=23)
        data="OSEBX GR\nDate;ISIN;Last\n"+"".join(f"{d:%d/%m/%Y};NO0007035327;1123,45\n" for d in idx)
        extra=reference(data.encode(),pd.Timestamp("2021-01-01"))
        f=pd.DataFrame(1123.45,index=idx[1:].delete(4),columns=self.f.columns)
        out,count=supplement({"OSEBX.OL":f},extra)
        self.assertEqual(count,2)
        self.assertEqual(len(f),21)
        self.assertTrue(out["OSEBX.OL"]["Open"].isna().sum()==2)
        with self.assertRaises(ValueError):
            supplement({"OSEBX.OL":f},extra*1.1)

    def test_coverage(self):
        from oslo_history import coverage
        p=pd.DataFrame({"OSEBX.OL":[None,1,None,2,3],"DNB.OL":[1,1,1,None,1]},index=pd.bdate_range("2020-01-01",periods=5))
        rows,holes=coverage(dict(symbols=["DNB.OL","EQNR.OL"],prices=p,volumes=p,unadjusted=[]))
        self.assertEqual(holes.Dekning.tolist(),["Utenfor indeksserien","Innenfor indeksserien"])
        self.assertEqual(rows.at[0,"Mangler på indeksdager"],1)
        self.assertEqual(rows.at[1,"Status"],"Ingen serie")
