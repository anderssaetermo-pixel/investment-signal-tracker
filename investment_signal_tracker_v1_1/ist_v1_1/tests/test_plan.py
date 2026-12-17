import unittest
import pandas as pd
from plan import propose, scenarios
from tracker import ASSETS


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.names=["DNB.OL","EQNR.OL","MOWI.OL"]
        day=pd.Timestamp('2026-12-16')
        self.today=day+pd.Timedelta(days=1)
        p=pd.DataFrame(100.,index=[day],columns=self.names)
        self.snap=dict(prices=p,quotes=p,unadjusted=[],demo=False,
            risk={s:dict(basis="NOK",grade=1,level="Moderat",turnover=2000000) for s in self.names})
        self.rank=pd.DataFrame([dict(Ticker=s,Navn=ASSETS[s][0],Marked="Oslo Børs",Dato=str(day.date()),
                Signal="Kjøpskandidat",Samlet=50-i,Teknisk=50-i,Nyhetspoeng=0,Nyhetsbilde="Test") for i,s in enumerate(self.names)])
        self.cfg=dict(max_positions=2,cash_pct=10,max_position_pct=50,commission=29.,commission_bps=0.,
                      spread_bps=0.,sectors_limit=1,max_risk=2)
        self.est={s:dict(windows={21:dict(ret=.04,excess=v)}) for s,v in zip(self.names,[.01,.03,.02])}

    def build(self,**kw):
        return propose(self.snap,self.rank,10000,["Oslo Børs"],self.cfg,self.today,self.est,21,**kw)

    def test_exact_cost(self):
        plan=self.build()
        self.assertEqual(plan['cash'],1142)
        self.assertEqual(plan['fees'],58)
        self.assertAlmostEqual(plan['rows'][0]['edge'],1-5800/4400)
        self.assertEqual(dict(scenarios(dict(plan,cfg=self.cfg))),{-10:-996,0:-116,10:764})

    def test_filter_refills(self):
        self.assertEqual(self.build(strict=True)['trades'].Ticker.tolist(),self.names[1:])
        self.assertEqual(self.build(omit=self.names[:1])['trades'].Ticker.tolist(),self.names[1:])
        self.est.clear()
        self.assertEqual(self.build(strict=True)['cash'],10000)
        self.assertIsNone(self.build()['rows'][0]['edge'])

    def test_safety_margin(self):
        self.assertEqual(self.build(strict=True,margin_pp=1)["trades"].Ticker.tolist(),["EQNR.OL"])
        self.assertFalse(self.build(strict=True,margin_pp=3)["rows"])
        self.assertEqual(len(self.build(strict=False,margin_pp=3)["rows"]),2)
        with self.assertRaises(ValueError):
            self.build(strict=True,margin_pp=-1)

    def test_caps_and_stale(self):
        self.cfg['cash_pct']=100
        self.assertEqual(self.build()['rows'],[])
        self.cfg['cash_pct']=0
        self.today+=pd.Timedelta(days=6)
        self.assertEqual(self.build(strict=True)['rows'],[])

    def test_higher_fees_remove_all(self):
        self.cfg['commission']=200
        self.assertEqual(self.build(strict=True)['cash'],10000)
        self.assertEqual(len(self.build()['rows']),2)

    def test_sector_and_extra_cost(self):
        from plan import diagnostics
        rows=[dict(Sektor="A",forecast=None,net=None,edge=None),
              dict(Sektor="A",forecast={"supported":False},net=1,edge=.22),
              dict(Sektor="B",forecast={"supported":True},net=.26,edge=2)]
        for row in rows:
            row["Beløp NOK"]=3000
        info=diagnostics(rows)
        self.assertEqual((info["positive"],info["robust"],info["supported"],info["missing"]),(2,1,1,1))
        self.assertEqual(info["sector"],"A")
        self.assertAlmostEqual(info["share"],2/3)

class IssuerTests(unittest.TestCase):
    def test_share_classes(self):
        case=PlanTests()
        case.setUp()
        symbols=["ODF.OL","ODFB.OL","WWI.OL"]
        case.rank["Ticker"]=symbols
        case.snap["prices"].columns=symbols
        case.snap["risk"]=dict(zip(symbols,case.snap["risk"].values()))
        case.cfg["sectors_limit"]=3
        self.assertEqual(case.build()["trades"].Ticker.tolist(),[symbols[0],symbols[2]])
        self.assertEqual(case.build(omit=[symbols[1]])["trades"].Ticker.tolist(),symbols[2:])
        case.snap["unadjusted"]=[symbols[0]]
        self.assertEqual(case.build()["trades"].Ticker.tolist(),symbols[1:])
