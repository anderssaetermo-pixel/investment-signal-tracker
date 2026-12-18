import unittest
import pandas as pd
import numpy as np
from index_selection import choose,run,INDEX,ASSETS,evidence


class LongTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        names=[s for s,a in ASSETS.items() if a[1]=="Oslo Børs"][:16]
        d=np.random.default_rng(704).normal(.0003,.011,(2000,17))
        p=pd.DataFrame(100*np.exp(d.cumsum(axis=0)),columns=names+[INDEX],index=pd.bdate_range("2017-01-01",periods=len(d)))
        cls.snap=dict(prices=p,quotes=p,volumes=p*1e5,symbols=names,unadjusted=[],demo=True)

    def test_rules(self):
        df=pd.DataFrame(dict(Ticker=["WWI.OL","WWIB.OL","B","C","D","E"],
                         sector=list("aaabbc"),beat=[.7,.69,.61,.6,.59,.5],edge=[1,1,1,-1,1,1]))
        self.assertEqual(choose(df,3,1),["WWI.OL","D"])
        self.assertEqual(choose(df,3,2),["WWI.OL","B","D"])
        log=pd.DataFrame(dict(picks=[1]*12,delta=[.02]*12,gain=[.01]*12))
        self.assertTrue(evidence(log,0))
        self.assertFalse(evidence(log,1))
        self.assertFalse(evidence(log.iloc[:11],0))

    def test_long(self):
        for h in (63,126,252):
            r=run(self.snap,h,{"omit":[self.snap["symbols"][0]]})
            self.assertFalse(r["passed"])
            self.assertNotIn(self.snap["symbols"][0],r["live"].Ticker.tolist())
            self.assertAlmostEqual(r["cost"],.0262)
            d=r["log"]
            self.assertTrue((d["last"]<=d.day).all())
            self.assertTrue((d.entry.iloc[1:].to_numpy()>=d.exit.iloc[:-1].to_numpy()).all())
            np.testing.assert_allclose(d.combined,d.index_return+d.delta)
            self.assertTrue((d.picks<=3).all())

    def test_future(self):
        snap=self.snap
        p=snap["prices"].copy()
        a=run(snap,126,{})
        t=a["log"].day.iloc[2]
        p.loc[p.index>t]*=1.4
        b=run(dict(snap,prices=p,quotes=p),126,{})
        self.assertEqual(a["log"].names.iloc[2],b["log"].names.iloc[2])
        c=run(snap,126,{},asof=t)
        self.assertEqual(", ".join(c["live"].query("picked").Ticker),a["log"].names.iloc[2])

    def test_endpoints(self):
        p=self.snap["prices"].copy()
        start=p.index[-505]
        p.loc[p.index[-303],INDEX]=np.nan
        mid=run(dict(self.snap,prices=p),252,{})
        self.assertIn(start,mid["log"].entry.tolist())
        p.loc[start,INDEX]=np.nan
        bad=run(dict(self.snap,prices=p),252,{})
        self.assertNotIn(start,bad["log"].entry.tolist())
        self.assertTrue(bad["missing"])
        self.assertFalse(bad["passed"])

    def test_endpoint_control(self):
        p=self.snap["prices"].copy()
        p.loc[p.index[-40:-36],INDEX]=np.nan
        result=run(dict(self.snap,prices=p),252,{})
        self.assertEqual(len(result["extra"]),1)
        self.assertAlmostEqual(result["extra"].index_return.iloc[-1],p[INDEX].iloc[-1]/p[INDEX].iloc[-253]-1)
        self.assertFalse(result["passed"])

    def test_membership(self):
        from oslo_history import membership
        p=self.snap["prices"]
        first=self.snap["symbols"][0]
        data="Ticker,From,To,Name,Sector\n"+"".join(
            f"{s},2017-01-01,{('2021-12-01' if s==first else '')},Name,Sector\n" for s in self.snap["symbols"])
        result=run(dict(self.snap,members=membership(data.encode())),126,{})
        self.assertNotIn(first,result["live"].Ticker.tolist())
        with self.assertRaises(ValueError):
            membership((data+data.splitlines()[1]).encode())

    def test_control_market(self):
        from market_controls import currencies,MARKETS
        symbols=list(MARKETS["Sverige"][2])[:15]+["EWD"]
        bars={}
        for s,orig in zip(symbols,self.snap["symbols"]):
            x=self.snap["prices"][orig]
            bars[s]=pd.DataFrame({"Close":x,"Adj Close":x,"Volume":1e6,"Open":x})
        for s,value in [("SEKNOK=X",1.),("USDNOK=X",10.)]:
            bars[s]=bars["EWD"]*0+value
        snap=currencies("Sverige",bars)
        self.assertEqual(snap["prices"].EWD.iloc[-1],bars["EWD"]["Close"].iloc[-1]*10)
        self.assertFalse(run(snap,126,{})["passed"])
        del bars["EWD"]
        with self.assertRaises(ValueError):
            currencies("Sverige",bars)
