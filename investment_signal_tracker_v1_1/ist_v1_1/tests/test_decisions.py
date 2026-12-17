import unittest
import numpy as np
import pandas as pd
from decisions import decisions,index_history


class DecisionTests(unittest.TestCase):
    def setUp(self):
        self.day=pd.Timestamp("2026-12-16")
        self.symbols=["EQNR.OL","MOWI.OL","DNB.OL"]
        self.rank=pd.DataFrame([dict(Ticker=s,Navn=s,Marked="Oslo Børs",Dato="2026-12-16",
            Signal=signal,Samlet=score,Nyhetspoeng=0,Risiko="Høy") for s,signal,score in zip(
            self.symbols,["Kjøpskandidat","Avvent","Salgskandidat / unngå"],[10,2,-10])])
        self.snap=dict(symbols=self.symbols,quotes=pd.DataFrame(100.,index=[self.day],columns=self.symbols),
              unadjusted=[],risk={s:dict(basis="NOK",grade=2,turnover=1e6) for s in self.symbols})

    def board(self,days=1):
        return decisions(self.snap,self.rank,["Oslo Børs"],self.day+pd.Timedelta(days=days),self.symbols[1:])

    def test_actions(self):
        b=self.board()
        self.assertEqual(b.Handling.tolist(),["Kjøp","Hold","Selg"])
        self.assertEqual(b["Hvis du ikke eier"].tolist(),["Kjøp","Avvent","Avvent"])
        self.assertEqual(b["Hvis du eier"].tolist(),["Hold","Hold","Selg"])

    def test_guardrails(self):
        self.assertTrue(self.board(5).Handling.eq("Mangler data").all())
        self.snap["quotes"].iloc[0,2]=np.nan
        self.snap["risk"]["EQNR.OL"]["grade"]=3
        self.snap["unadjusted"]=["MOWI.OL"]
        self.assertEqual(self.board().Handling.tolist(),["Avvent","Mangler data","Mangler data"])
        self.rank=self.rank.iloc[:1]
        self.assertEqual(self.board().Handling.tolist(),["Avvent","Mangler data","Mangler data"])

    def test_news_confirmation(self):
        self.rank["Samlet"]=[9.,40.,-9.]
        self.assertEqual(self.board().set_index("Ticker").loc[self.symbols,"Handling"].tolist(),["Avvent","Hold","Hold"])

    def test_index_timing(self):
        idx=pd.bdate_range("2020-01-01",periods=510)
        x=np.arange(len(idx))
        p=pd.DataFrame({"EQNR.OL":100+x,"OSEBX.OL":100.},index=idx)
        h=index_history(p,"EQNR.OL",idx[499])
        self.assertEqual(h["Perioder"],59)
        self.assertEqual(h["Slo indeks"],1.)
        expected=[(100+i+5)/(100+i)-1 for i in range(494,199,-5)]
        self.assertAlmostEqual(h["Median 5 d"],np.median(expected))
        p.iloc[500:]=20000
        self.assertEqual(index_history(p,"EQNR.OL",idx[499]),h)
        p.iloc[497,1]=np.nan
        self.assertLess(index_history(p,"EQNR.OL",idx[499])["Perioder"],h["Perioder"])
        self.assertIsNone(index_history(p,"EQNR.OL",idx[497]))
        self.assertIsNone(index_history(p,"EQNR.OL",idx[250])["Median 5 d"])
