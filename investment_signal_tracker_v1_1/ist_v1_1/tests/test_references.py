import unittest
import numpy as np
import pandas as pd
from sklearn.covariance import LedoitWolf
from research import global_index,risk_weights,MINVAR,ERC,replay,CASH,HOLD

class ReferenceTests(unittest.TestCase):
    def setUp(self):
        r=np.random.default_rng(9).normal(size=(900,2))*[.008,.022]
        self.p=pd.DataFrame(100*np.exp(r.cumsum(axis=0)),index=pd.bdate_range('2020-01-01',periods=900),columns=['DNB.OL','MOWI.OL'])

    def test_covariance(self):
        c=LedoitWolf().fit(self.p.tail(253).pct_change().dropna()).covariance_
        a=risk_weights(self.p,MINVAR).values
        b=risk_weights(self.p,ERC).values
        for w in (a,b):
            self.assertTrue((w>=0).all())
            self.assertAlmostEqual(w.sum(),1)
        self.assertLess(a@c@a,b@c@b)
        shares=b*(c@b)/(b@c@b)
        np.testing.assert_allclose(shares,.5,atol=.0001)

    def test_fx_stale(self):
        x=self.p.assign(VT=10.,**{'USDNOK=X':11.})
        x.iloc[-1,-1]=12.
        self.assertEqual(global_index(x,x.index).iloc[-2],110)
        x.iloc[-10:,-2]=np.nan
        self.assertIsNone(global_index(x,x.index))

    def test_cash_and_costs(self):
        cfg=dict(max_positions=2,cash_pct=10,commission=29.,commission_bps=0.,spread_bps=15.,max_position_pct=60,max_risk=3)
        curve,summary,orders,_=replay(self.p,self.p,list(self.p),25000,cfg,1,21,annual_cash=.04)
        self.assertAlmostEqual(curve[CASH].iloc[-1],25000*1.04**((curve.index[-1]-curve.index[0]).days/365))
        row=summary.set_index('Strategi').loc[HOLD]
        self.assertAlmostEqual(row.Sluttverdi-row['Ved doble kostnader'],row.Kostnader*1.04**((curve.index[-1]-curve.index[1]).days/365))
