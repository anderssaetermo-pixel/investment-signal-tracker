import unittest
from datetime import date, timedelta, datetime, timezone
import pandas as pd
from portfolio_journal import new_portfolio, add_event, balance, capture, mark_to_nok, from_proposal, quote_symbols

TODAY=date.today()
YESTERDAY=TODAY-timedelta(days=1)

class JournalTest(unittest.TestCase):
    def new(self):
        return new_portfolio("Test","Faktiske handler",10000,TODAY)
    def test_buy_snapshot_sell_and_costs(self):
        p=add_event(self.new(),"Kjøp",TODAY,"DNB.OL",20,100,25,horizon="Kort")
        b=balance(p)
        self.assertEqual(float(b["cash"]),7975)
        marks={"DNB.OL":{"price":120,"date":str(YESTERDAY)}}
        out=capture(p,marks)
        v=out["snapshots"][-1]
        self.assertEqual(float(v["value"]),10375)
        self.assertEqual(float(v["profit"]),375)
        self.assertEqual(float(v["unrealized"]),375)
        self.assertEqual(len(p["snapshots"]),0)
        out=add_event(out,"Salg",TODAY,"DNB.OL",10,120,20)
        b=balance(out)
        self.assertEqual(float(b["realized"]),167.50)
        self.assertEqual(float(b["holdings"]["DNB.OL"]["qty"]),10)
        self.assertEqual(len(out["snapshots"]),1)
    def test_cash_flows_not_profit(self):
        p=self.new()
        p=capture(p,{})
        p=add_event(p,"Innskudd",TODAY,amount=5000)
        p=add_event(p,"Uttak",TODAY,amount=1000)
        p=capture(p,{})
        self.assertEqual(float(p["snapshots"][-1]["profit"]),0)
        self.assertEqual(float(p["snapshots"][-1]["value"]),14000)
    def test_dividend_and_split(self):
        p=add_event(self.new(),"Kjøp",TODAY,"DNB.OL",20,100,25)
        p=add_event(p,"Utbytte",TODAY,ticker="DNB.OL",amount=100)
        p=add_event(p,"Splitt",TODAY,ticker="DNB.OL",ratio=2)
        v=capture(p,{"DNB.OL":{"price":50,"date":str(YESTERDAY)}})["snapshots"][-1]
        self.assertEqual(float(v["profit"]),75)
        self.assertEqual(float(v["holdings"][0]["qty"]),40)
        self.assertEqual(float(v["holdings"][0]["basis"]),2025)
    def test_invalid_cash_and_oversell(self):
        p=self.new()
        with self.assertRaises(ValueError): add_event(p,"Kjøp",TODAY,"DNB.OL",200,100,0)
        with self.assertRaises(ValueError): add_event(p,"Salg",TODAY,"DNB.OL",1,100,0)
        with self.assertRaises(ValueError): add_event(p,"Uttak",TODAY,amount=10001)
        with self.assertRaises(ValueError): add_event(p,"Kjøp",TODAY,"CL=F",1,100,0)
        with self.assertRaises(ValueError): add_event(p,"Kjøp",TODAY,"DNB.OL",1,100,-1)
    def test_missing_or_stale_does_not_mutate(self):
        p=add_event(self.new(),"Kjøp",TODAY,"DNB.OL",10,100,0)
        with self.assertRaises(ValueError): capture(p,{})
        with self.assertRaises(ValueError):
            capture(p,{"DNB.OL":{"price":100,"date":str(TODAY-timedelta(days=8))}})
        self.assertFalse(p["snapshots"])
    def test_quote_currency(self):
        q=pd.DataFrame({"AAPL":[100.],"USDNOK=X":[10.],"DNB.OL":[200.]},
                       index=pd.DatetimeIndex([YESTERDAY]))
        marks=mark_to_nok(q,["AAPL","DNB.OL"])
        self.assertEqual(float(marks["AAPL"]["price"]),1000)
        self.assertEqual(float(marks["DNB.OL"]["price"]),200)
        self.assertIn("USDNOK=X",quote_symbols(["AAPL"]))
        with self.assertRaises(ValueError): mark_to_nok(q.drop(columns=["USDNOK=X"]),["AAPL"])
    def test_paper_proposal(self):
        df=pd.DataFrame([{"Ticker":"DNB.OL","Antall":20,"Referansekurs NOK":100.,
                          "Kostnad NOK":25.,"Tidshorisont":"Kort"}])
        p=from_proposal("Forslag",df,5000)
        self.assertEqual(p["mode"],"Papirportefølje")
        self.assertEqual(float(balance(p)["cash"]),2975)
    def test_chronological_events(self):
        p=self.new()
        with self.assertRaises(ValueError): add_event(p,"Innskudd",YESTERDAY,amount=100)
        with self.assertRaises(ValueError): add_event(p,"Innskudd",TODAY+timedelta(days=1),amount=100)
    def test_no_debt_when_sell_fees_exceed_proceeds(self):
        p=add_event(self.new(),"Kjøp",TODAY,"DNB.OL",100,100,0)
        with self.assertRaises(ValueError): add_event(p,"Salg",TODAY,"DNB.OL",1,20,25)

if __name__=="__main__": unittest.main()
