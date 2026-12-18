import unittest
import numpy as np
import pandas as pd
from predictive import run,INDEX,past,fit
from outlook import forecasts
from tracker import ASSETS


class PredictiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.names=[s for s,a in ASSETS.items() if a[1]=="Oslo Børs"][:15]
        d=np.random.default_rng(1).normal(0,.012,(1190,16))
        cls.p=pd.DataFrame(100*np.exp(d.cumsum(axis=0)),columns=cls.names+[INDEX],index=pd.bdate_range("2020-01-01",periods=len(d)))

    def test_cutoff(self):
        t=self.p.index[-22]
        a=run(self.p,self.names,asof=t)
        p=self.p.copy()
        p.loc[p.index>t,:]*=33.
        b=run(p,self.names,asof=t)
        pd.testing.assert_frame_equal(a['live'],b['live'])
        pd.testing.assert_frame_equal(a['log'],b['log'])
        self.assertTrue((a['log']['last']<=a['log']['day']).all())
        self.assertEqual(max(past(500)),478)
        self.assertTrue(a['live']['Oppgang'].between(0,1).all())
        self.assertTrue(a['live']['Slå OSEBX'].between(0,1).all())

    def test_comparator(self):
        a=run(self.p,self.names)
        old=forecasts(self.p,self.names)
        for s,v in zip(a['live'].Ticker,a['live']['Dagens metode (pp)']):
            self.assertAlmostEqual(v,100*old[s]['windows'][21]['excess'])

    def test_learn(self):
        x=np.linspace(-1,1,300)[:,None]
        y=np.column_stack([x[:,0],-x[:,0]])*.1
        out=fit(x,y,np.ones(len(x)),np.array([[1.],[-1.]]))
        self.assertGreater(out[0,0],out[1,0])
        self.assertLess(out[0,1],out[1,1])
        self.assertLess(out[0,2],out[1,2])

    def test_missing(self):
        for p in [self.p.iloc[:300],self.p.drop(columns=INDEX)]:
            with self.assertRaises(ValueError):
                run(p,self.names)

    def test_net_hurdle(self):
        from predictive import roundtrip
        self.assertEqual(roundtrip({"reserve":100}),(0.,None))
        amount,h=roundtrip({"fee":29.,"rate":.15})
        self.assertEqual(amount,4500)
        self.assertAlmostEqual(h,71.5/4500)
        free=run(self.p,self.names)
        net=run(self.p,self.names,hurdle=h)
        np.testing.assert_allclose(free["live"].Nettogevinst,free["live"].Oppgang)
        np.testing.assert_allclose(free["log"].up,free["log"].net_error)
        self.assertTrue((net["live"].Nettogevinst<=net["live"].Oppgang).all())
        self.assertLess(net["log"].net_actual.mean(),free["log"].net_actual.mean())
        self.assertTrue((net["log"]["last"]<=net["log"].day).all())
        self.assertTrue(np.isfinite(net["net_ci"]).all())
