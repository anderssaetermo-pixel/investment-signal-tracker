import unittest
import numpy as np
import pandas as pd
from position_weights import parity,capped,covariance,size
from plan import propose
from tracker import ASSETS


class WeightTests(unittest.TestCase):
    def setUp(self):
        names=["EQNR.OL","DNB.OL","MOWI.OL"]
        t=pd.bdate_range("2024-01-01",periods=260)
        z=np.random.default_rng(46).normal(size=(260,3))*[.008,.016,.035]
        p=pd.DataFrame(100*np.exp(z.cumsum(axis=0)),index=t,columns=names)
        self.snap=dict(prices=p,quotes=p*0+100,unadjusted=[],demo=True,
                       risk={s:dict(basis="NOK",grade=1,level="Moderat",turnover=2e6) for s in names})
        self.cfg=dict(weighting="risk",commission=29.,commission_bps=0.,spread_bps=0.,max_positions=3,
                      max_position_pct=50,sectors_limit=2,cash_pct=10,max_risk=2)
        self.rank=pd.DataFrame([dict(Ticker=s,Navn=ASSETS[s][0],Marked="Oslo Børs",Dato=str(t[-1].date()),
            Signal="Kjøpskandidat",Samlet=v,Teknisk=v,Nyhetspoeng=0,Nyhetsbilde="Test") for s,v in zip(names,[20.,50.,95.])])
        self.today=t[-1]+pd.Timedelta(days=1)
        self.est={s:dict(windows={21:dict(ret=.03,excess=.021)}) for s in names}

    def build(self,strict=False):
        return propose(self.snap,self.rank,10000,["Oslo Børs"],self.cfg,self.today,self.est,21,strict)

    def test_risk_parity(self):
        c=np.array([[1,.6,0],[.6,1,0],[0,0,1]])
        w=parity(c)
        self.assertGreater(w[2],w[0])
        self.assertAlmostEqual(w.sum(),1)
        np.testing.assert_allclose(w*(c@w),np.repeat(w@c@w/3,3),atol=1e-6)

    def test_proposal(self):
        a=self.build()
        self.assertGreaterEqual(a["cash"],1000)
        t=a["trades"].set_index("Ticker")
        self.assertGreater(t.at["EQNR.OL","Vekt"],t.at["MOWI.OL","Vekt"])
        self.assertAlmostEqual(t.Risikobidrag.sum(),1)
        self.assertAlmostEqual(t["Målbudsjett NOK"].sum(),9000)
        self.assertEqual(t.at["MOWI.OL","Målbudsjett NOK"],1500)
        # Test the tilt away from the binding lower bound.
        p=self.snap["prices"]
        p["MOWI.OL"]=100*np.sqrt(p["MOWI.OL"]/100)
        t=self.build()["trades"].set_index("Ticker")
        self.cfg["weighting"]="tilt"
        self.assertGreater(self.build()["trades"].set_index("Ticker").at["MOWI.OL","Målbudsjett NOK"],t.at["MOWI.OL","Målbudsjett NOK"])
        self.cfg["weighting"]="equal"
        self.assertEqual(self.build()["trades"].Antall.tolist(),[29,29,29])

    def test_strict_and_cap(self):
        self.cfg["max_position_pct"]=34
        t=self.build(True)
        self.assertTrue(all(r["edge"]>0 for r in t["rows"]))
        self.assertTrue(t["trades"]["Kostnadsvern"].any())
        self.assertLessEqual(t["trades"]["Målbudsjett NOK"].max(),3400)

    def test_missing_and_cutoff(self):
        p=self.snap["prices"]
        date=p.index[-5]
        cov=covariance(p,list(p),date)
        p.iloc[-4:]*=10
        np.testing.assert_allclose(cov,covariance(p,list(p),date))
        self.snap["prices"]=p.tail(80)
        self.assertEqual(self.build()["trades"]["Vekting"].unique().tolist(),["Lik fordeling"])

    def test_bounds(self):
        rng=np.random.default_rng(2)
        for n in range(1,16):
            for _ in range(15):
                slot=int(rng.integers(1,100000000))
                ceil=int(rng.integers(slot,slot*2+1))
                floors=rng.integers(1,slot+1,n)
                a=capped(rng.uniform(.001,1,n),slot,ceil,floors,{0})
                self.assertTrue((a>=floors).all() and (a<=ceil).all())
                self.assertEqual(a[0],slot)
                self.assertEqual(a.sum(),slot*n)
