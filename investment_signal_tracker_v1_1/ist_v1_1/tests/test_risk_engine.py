import unittest
import numpy as np
import pandas as pd
from tracker import screen, ASSETS
from risk_engine import historical_risk,supplemental,enrich,fx_factor,benchmark_for,risk_fundamentals
def paths(n=900,seed=5,scale=.01,drift=.0005):
    return pd.Series(100*np.exp(np.cumsum(np.random.default_rng(seed).normal(drift,scale,n))),index=pd.bdate_range("2022-01-03",periods=n))
class TestRisk(unittest.TestCase):
    def test_gradations(self):
        lo,hi=historical_risk(paths(scale=.002)),historical_risk(paths(scale=.05))
        self.assertGreater(hi["grade"],lo["grade"])
        self.assertLessEqual(hi["max_dd"],0)
        self.assertLessEqual(hi["es95"],hi["var95"])
    def test_relative(self):
        p=paths(); b=p.copy()
        a=supplemental(p,p*0+100,b)
        self.assertAlmostEqual(a["rel"],0)
        self.assertAlmostEqual(a["beta"],1)
        self.assertAlmostEqual(a["vol_ratio"],1)
        self.assertTrue(0<=a["rsi"]<=100)
    def test_stale_benchmark(self):
        p=paths(); a=supplemental(p,benchmark=p.iloc[:-1]); self.assertIsNone(a["rel"])
    def test_missing_volume(self):
        p=paths(); vol=p*0
        a=supplemental(p,vol); self.assertIsNone(a["vol_ratio"])
    def test_oslo(self):
        self.assertEqual(benchmark_for("MOWI.OL"),"OSEBX.OL")
        self.assertGreaterEqual(sum(x[1]=="Oslo Børs" for x in ASSETS.values()),40)
    def test_fx(self):
        p=paths(); data=pd.DataFrame({"USDNOK=X":p*0+10,"GBP"+"NOK=X":p*0+14})
        self.assertTrue(np.allclose(fx_factor(data,"AAPL",p.index),10))
        self.assertTrue(np.allclose(fx_factor(data,"SHEL.L",p.index),.14))
        self.assertIsNone(fx_factor(pd.DataFrame(),"AAPL",p.index))
    def test_risk_fundamental(self):
        a=risk_fundamentals({"sector":"Financial Services","debtToEquity":180,"freeCashflow":-100,"financialCurrency":"NOK"})
        self.assertIn("Sektorspesifikk",a.Observasjon.tolist()); self.assertIn("Negativ",a.Observasjon.tolist())
    def test_enrich(self):
        p=paths(); df=pd.DataFrame({"EQNR.OL":p,"OSEBX.OL":p*.95,"AAPL":p})
        rank,_=screen(df,["EQNR.OL","AAPL"],now=p.index[-1])
        out,details=enrich(df,pd.DataFrame({"EQNR.OL":p*0+10000}),rank,df)
        self.assertEqual(len(out),2); self.assertEqual(details["EQNR.OL"]["basis"],"NOK")
        self.assertIsNone(details["AAPL"]["turnover"])
        self.assertEqual(details["AAPL"]["basis"],"Lokal pris")
        self.assertAlmostEqual(details["EQNR.OL"]["rel"],0)
        self.assertGreater(details["EQNR.OL"]["turnover"],0)
if __name__=="__main__": unittest.main()
