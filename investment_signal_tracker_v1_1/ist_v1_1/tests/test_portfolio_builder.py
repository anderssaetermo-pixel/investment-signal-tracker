import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd
from portfolio_builder import HORIZONS, build_proposal, evaluate_candidates, _weighted_budgets
from decimal import Decimal

DAY=pd.Timestamp("2026-12-15")

def model(p=.65,stress=-.10):
    return {"prob":p,"stress":stress,"brier":.20,"baseline":.24,"n":200}

def setup_data():
    syms=["DNB.OL","EQNR.OL","AKRBP.OL","KOG.OL","MOWI.OL","AAPL","CL=F","TOM.OL"]
    prices=pd.DataFrame({s:[100.] for s in syms},index=[DAY])
    prices["USDNOK=X"]=10.
    ranking=pd.DataFrame([{"Ticker":s,"Navn":s,"Score":9-i,"Dato":str(DAY.date()),
                           "Signal":"Avvent" if s=="TOM.OL" else "Kjøpskandidat"} for i,s in enumerate(syms)])
    risk={s:{"basis":"NOK","grade":i%3,"q21":-.10,"level":["Relativt lav","Moderat","Høy"][i%3],"cautions":[]} for i,s in enumerate(syms)}
    est={s:{HORIZONS[i%3]:model(.60+i*.02)} for i,s in enumerate(syms)}
    return ranking,risk,prices,prices,est

class BuilderTest(unittest.TestCase):
    def run_plan(self,**kwargs):
        r,d,p,q,e=setup_data()
        params=dict(capital=10000,max_positions=4,cash_pct=10,max_risk=3,commission=29,spread_bps=15,sectors_limit=1,
                    now=DAY,estimates=e,risk_weight=.2)
        params.update(kwargs)
        return build_proposal(r,d,p,q,**params)
    def test_budget_and_exclusions(self):
        plan=self.run_plan()
        t=plan["trades"]
        self.assertGreater(len(t),0)
        self.assertLessEqual(len(t),4)
        self.assertNotIn("CL=F",t.Ticker.tolist())
        self.assertNotIn("TOM.OL",t.Ticker.tolist())
        self.assertFalse(t.Sektor.duplicated().any())
        self.assertTrue((t.Antall>0).all())
        self.assertTrue((t["Total NOK"]<=3000).all())
        self.assertTrue((t["Total NOK"]<=t["Målbudsjett NOK"]+1e-8).all())
        self.assertTrue((t["Vekt"]<=t["Målvekt"]+1e-8).all())
        self.assertAlmostEqual(plan["invested"]+plan["costs"]+plan["cash"],10000,places=2)
        self.assertGreaterEqual(plan["cash"],1000)
        self.assertTrue(set(t.Tidshorisont).issubset(HORIZONS))
    def test_budget_change(self):
        a=self.run_plan(capital=10000); b=self.run_plan(capital=20000)
        self.assertGreater(b["invested"],a["invested"])
    def test_no_valid_model_or_no_capital(self):
        self.assertEqual(len(self.run_plan(estimates={})["trades"]),0)
        self.assertEqual(len(self.run_plan(cash_pct=100)["trades"]),0)
        self.assertEqual(len(self.run_plan(capital=100)["trades"]),0)
    def test_horizon_ranking(self):
        r,d,p,q,e=setup_data()
        e={"DNB.OL":{HORIZONS[0]:model(.71,-.02),HORIZONS[2]:model(.72,-.30)},
           "EQNR.OL":{HORIZONS[1]:model(.73,-.20)}}
        out=build_proposal(r,d,p,q,capital=10000,max_positions=1,now=DAY,estimates=e,risk_weight=.3)
        self.assertEqual(out["trades"].iloc[0].Ticker,"DNB.OL")
        self.assertEqual(out["trades"].iloc[0].Tidshorisont,HORIZONS[0])
        out2=build_proposal(r,d,p,q,capital=10000,max_positions=1,now=DAY,estimates=e,risk_weight=0)
        self.assertEqual(out2["trades"].iloc[0].Ticker,"EQNR.OL")
    def test_fx_quote_and_missing(self):
        p=self.run_plan(markets=["USA"],max_positions=1)
        self.assertEqual(p["trades"].iloc[0]["Referansekurs NOK"],1000)
        r,d,px,q,e=setup_data()
        out=build_proposal(r,d,px,q.drop(columns=["AAPL"]),now=DAY,estimates=e,markets=["USA"],max_risk=3)
        self.assertTrue(out["trades"].empty)
    def test_score_weighting(self):
        r,d,p,q,e=setup_data()
        e={"DNB.OL":{HORIZONS[1]:model(.80,-.02)},
           "EQNR.OL":{HORIZONS[1]:model(.65,-.15)},
           "KOG.OL":{HORIZONS[1]:model(.70,-.05)}}
        out=build_proposal(r,d,p,q,capital=10000,max_positions=3,now=DAY,estimates=e,
                           risk_weight=.2,weight_exponent=2,max_position_pct=80)
        t=out["trades"].set_index("Ticker")
        self.assertEqual(len(t),3)
        self.assertGreater(t.loc["DNB.OL","Målvekt"],t.loc["KOG.OL","Målvekt"])
        self.assertGreater(t.loc["KOG.OL","Målvekt"],t.loc["EQNR.OL","Målvekt"])
        self.assertAlmostEqual(t["Målvekt"].sum(),.9,places=5)

    def test_equal_and_strength(self):
        scores=[.8,.6,.5]
        equal=_weighted_budgets(scores,Decimal(9000),Decimal(9000),0)
        self.assertEqual(equal,[Decimal(3000)]*3)
        normal=_weighted_budgets(scores,Decimal(9000),Decimal(9000),1)
        strong=_weighted_budgets(scores,Decimal(9000),Decimal(9000),3)
        self.assertGreater(strong[0],normal[0])
        self.assertGreater(normal[0],normal[1])

    def test_cap_redistribution_and_cash(self):
        budgets=_weighted_budgets([.9,.6,.4],Decimal(9000),Decimal(3500),3)
        self.assertEqual(budgets[0],Decimal(3500))
        self.assertLessEqual(max(budgets),Decimal(3500))
        self.assertLessEqual(sum(budgets),Decimal(9000))
        self.assertGreater(sum(budgets),Decimal(8999))
        budgets=_weighted_budgets([.9,.6,.4],Decimal(9000),Decimal(2000),3)
        self.assertEqual(budgets,[Decimal(2000)]*3)
        plan=self.run_plan(max_position_pct=15)
        self.assertTrue((plan["trades"]["Målvekt"]<=.15).all())
        self.assertGreaterEqual(plan["cash"],4000)

    def test_underfilled_portfolio_retains_cash(self):
        plan=self.run_plan(markets=["USA"],max_positions=5,max_position_pct=100,capital=20000)
        self.assertEqual(len(plan["trades"]),1)
        self.assertLessEqual(plan["trades"]["Målvekt"].iloc[0],.18)
        self.assertGreaterEqual(plan["cash"],16400)

    def test_small_position_replacement(self):
        r,d,p,q,e=setup_data()
        e={"DNB.OL":{HORIZONS[1]:model(.8,-.02)},"EQNR.OL":{HORIZONS[1]:model(.74,-.05)},
           "KOG.OL":{HORIZONS[1]:model(.65,-.05)}}
        # EQNR is affordable under the cap but not under its lower weighted budget.
        q=q.copy(); q["EQNR.OL"]=5000.
        out=build_proposal(r,d,p,q,capital=10000,max_positions=2,max_position_pct=60,
                           now=DAY,estimates=e,risk_weight=.2,weight_exponent=2)
        self.assertEqual(set(out["trades"].Ticker),{"DNB.OL","KOG.OL"})
        self.assertTrue(out["excluded"].Årsak.str.contains("Tildelt vekt").any())

    def test_validation_gate(self):
        dates=pd.bdate_range(end=DAY,periods=950)
        prices=pd.DataFrame({"DNB.OL":np.arange(950)+100.},index=dates)
        rank=pd.DataFrame({"Ticker":["DNB.OL"],"Signal":["Kjøpskandidat"]})
        risk={"DNB.OL":{"basis":"NOK"}}
        with patch("portfolio_builder.probability",return_value={"better":False}):
            estimates,errors=evaluate_candidates(rank,risk,prices)
        self.assertEqual(estimates["DNB.OL"],{})
        self.assertIn("slo ikke",errors["DNB.OL"])
        with patch("portfolio_builder.probability",return_value={"better":True,"blocks":20,"stable":True,"interval":(.01,.06),"nonoverlap":.01,"tail":.00001,"prob":.7,"brier":.2,"baseline":.23,"n":200}):
            estimates,errors=evaluate_candidates(rank,risk,prices)
        self.assertEqual(len(estimates["DNB.OL"]),3)

if __name__=="__main__": unittest.main()
