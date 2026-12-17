import unittest
import pandas as pd
import numpy as np
from research import replay,RANKED,BUFFER
from position_weights import MODES
from weight_trial import compare


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.names=["EQNR.OL","DNB.OL","MOWI.OL"]
        p=pd.DataFrame(100*np.exp(np.random.default_rng(53).normal(.002,[.003,.008,.016],(420,3)).cumsum(axis=0)),
                       columns=self.names,index=pd.bdate_range("2024-01-01",periods=420))
        p["OSEBX.OL"]=100.
        self.p=p
        self.cfg=dict(max_positions=3,cash_pct=10,max_risk=3,sectors_limit=2,commission=29.,
                      commission_bps=0.,spread_bps=15.,max_position_pct=50)
        self.snap=dict(prices=p,quotes=p,volumes=p*1e5,symbols=self.names,unadjusted=[],demo=True)

    def test_ledger_parity(self):
        curve,summary,orders,meta=compare(self.snap,25000,self.cfg,6,21,[])
        self.assertTrue((orders.Beslutning<orders["Utført dato"]).all())
        self.assertTrue(meta["compare_weights"])
        for mode in MODES:
            other=replay(self.p,self.p,self.names,25000,dict(self.cfg,weighting=mode),
                        periods=6,step=21,volumes=self.p*1e5,ranked=True)[0]
            if mode=="risk":
                np.testing.assert_allclose(other[BUFFER],curve[BUFFER])
            np.testing.assert_allclose(other[RANKED],curve[MODES[mode]])
        self.assertTrue((summary.loc[summary.Strategi.isin(MODES.values()),"Kostnader"]>0).all())

    def test_reject(self):
        with self.assertRaises(ValueError):
            compare(self.snap,25000,self.cfg,6,21,self.names[:2])
