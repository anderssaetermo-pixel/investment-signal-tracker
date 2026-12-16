import unittest
import numpy as np
import pandas as pd
from tracker import features, screen, fundamental, to_nok, portfolio, probability, lag_study, commodity_equity_lag, ASSETS
def sample(n=1500, seed=42, drift=.0004):
    rng=np.random.default_rng(seed)
    idx=pd.bdate_range("2019-01-01",periods=n)
    return pd.Series(100*np.exp(np.cumsum(rng.normal(drift,.014,n))),index=idx)
class TrackerTests(unittest.TestCase):
    def test_trend_and_no_future(self):
        p=sample(drift=.01)
        f=features(p)
        self.assertEqual(f.vote.iloc[-1],4)
        # Features at a given date must not change when future observations are appended.
        pd.testing.assert_series_equal(f.loc[p.index[800]],features(p.iloc[:801]).iloc[-1])
    def test_down(self):
        self.assertEqual(features(sample(drift=-.01)).vote.iloc[-1],-4)
    def test_invalid_and_stale(self):
        p=sample()
        with self.assertRaises(ValueError): features(p.iloc[:100])
        rank,errors=screen(pd.DataFrame({"AAPL":p}),["AAPL","INVALID"],now="2026-12-16")
        self.assertTrue(rank.empty); self.assertIn("AAPL",errors); self.assertIn("INVALID",errors)
    def test_rank(self):
        p=sample(); r,e=screen(pd.DataFrame({"AAPL":p,"MSFT":p*2}),["AAPL","MSFT"],now=p.index[-1])
        self.assertEqual(len(r),2); self.assertFalse(e)
        self.assertAlmostEqual(r.Score.iloc[0],r.Score.iloc[1])
    def test_fundamental_missing(self):
        sc,t,n=fundamental({"revenueGrowth":.1,"trailingPE":"bad"})
        self.assertIsNone(sc); self.assertEqual(n,1)
        sc,t,n=fundamental({"revenueGrowth":.2,"operatingMargins":.2,"returnOnEquity":.2,"trailingPE":20,"debtToEquity":50})
        self.assertEqual(n,5); self.assertTrue(-1<=sc<=1)
    def test_fx_and_futures(self):
        p=sample(); df=pd.DataFrame({"AAPL":p,"USDNOK=X":10.0,"ZW=F":p,"EQNR.OL":p})
        nok,missing=to_nok(df,["AAPL","EQNR.OL","ZW=F"])
        self.assertIn("ZW=F",missing)
        self.assertTrue(np.allclose(nok.AAPL,p*10)); self.assertTrue(np.allclose(nok["EQNR.OL"],p))
    def test_indian_korean_fx_cross(self):
        p=sample(); df=pd.DataFrame({"RELIANCE.NS":p,"005930.KS":p,"USDNOK=X":10.,"INR=X":100.,"KRW=X":1000.})
        nok,missing=to_nok(df,["RELIANCE.NS","005930.KS"])
        self.assertFalse(missing)
        self.assertTrue(np.allclose(nok["RELIANCE.NS"],p*.1))
        self.assertTrue(np.allclose(nok["005930.KS"],p*.01))
    def test_portfolio_costs_and_reference(self):
        p=pd.DataFrame({"AAPL":sample(drift=.002),"MSFT":sample(seed=1,drift=.002)})
        a,tx,_,_=portfolio(p,10000,1,29,15)
        b,_,_,_=portfolio(p,10000,1,0,0)
        self.assertEqual(a.iloc[0,0],10000); self.assertTrue((a>0).all().all())
        self.assertTrue(len(tx)>0)
        self.assertLess(a.iloc[-1,0],b.iloc[-1,0])
        self.assertEqual(a.iloc[0,1],10000)
    def test_probability(self):
        result=probability(sample(),21)
        self.assertTrue(0<=result["prob"]<=1)
        self.assertGreaterEqual(result["n"],100)
        self.assertEqual(result["calibration"].Antall.sum(),result["n"])
        self.assertEqual(result["better"],result["brier"]<result["baseline"])
    def test_lags(self):
        rng=np.random.default_rng(42); idx=pd.date_range("2017-01-01",periods=3000)
        weather=pd.DataFrame({"precipitation_sum":rng.gamma(2,2,len(idx))},index=idx)
        p=pd.Series(100*np.exp(np.cumsum(rng.normal(.0001,.01,len(idx)))),index=idx)
        lag=lag_study(weather,p)
        self.assertEqual(len(lag),6)
        self.assertTrue((lag["N senere"]>=50).all())
    def test_commodity_lag(self):
        a,b=sample(),sample(seed=11)
        table=commodity_equity_lag(a,b)
        self.assertEqual(len(table),5)
        self.assertTrue((table['N senere']>=50).all())
    def test_universe(self):
        self.assertGreater(len(ASSETS),80)
if __name__=="__main__": unittest.main()
