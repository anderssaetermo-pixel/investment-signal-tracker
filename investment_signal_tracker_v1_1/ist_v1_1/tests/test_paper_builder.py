import unittest
import pandas as pd
import numpy as np
from paper_builder import paper,explain
from portfolio_builder import HORIZONS
from portfolio_journal import from_proposal,balance

class PaperTests(unittest.TestCase):
    def setUp(self):
        self.names=['EQNR.OL','AKRBP.OL','MOWI.OL','DNB.OL','KOG.OL','STB.OL']
        p=pd.DataFrame(np.exp(np.arange(300)[:,None]*np.arange(6,0,-1)*.0005)*100,
                       index=pd.bdate_range('2020-01-01',periods=300),columns=self.names)
        self.today=p.index[-1]+pd.Timedelta(days=1)
        self.snap=dict(symbols=self.names,prices=p,quotes=p.copy(),unadjusted=[],demo=False,
                       risk={s:dict(grade=1,basis="NOK",level="Moderat") for s in self.names})
        self.cfg=dict(max_positions=2,max_risk=2,cash_pct=10,max_position_pct=30,commission=29.,
                      commission_bps=0.,spread_bps=15.,sectors_limit=2)

    def run_paper(self,cap=25000,**opts):
        return paper(self.snap,cap,{**self.cfg,**opts},self.today)

    def test_cash(self):
        t,e,c,n,b=self.run_paper()
        self.assertEqual((n,len(t),b),(2,2,7500))
        self.assertTrue(((t['Beløp NOK']+t['Kostnad NOK'])<=b).all())
        self.assertGreaterEqual(c,10000)
        self.assertAlmostEqual(float(balance(from_proposal('Test',t,25000))['cash']),c)
        self.assertNotIn('Oppside P',t.columns)

    def test_limits(self):
        self.assertEqual(len(self.run_paper(sectors_limit=1)[0]),1)
        self.assertTrue(self.run_paper(max_risk=0)[0].empty)
        self.assertEqual(self.run_paper(100)[2],100)
        self.assertEqual(self.run_paper(cash_pct=100)[2],25000)

    def test_quote(self):
        self.snap['quotes'].iloc[-1,0]=np.nan
        t,e,*_=self.run_paper()
        self.assertEqual(t.Ticker.tolist(),['AKRBP.OL'])
        self.assertEqual(e.Ticker.tolist(),['EQNR.OL'])

    def test_diagnosis(self):
        rank=pd.DataFrame(dict(Ticker=['EQNR.OL','AAPL'],Marked=['Oslo Børs','USA'],Signal=['Kjøpskandidat']*2))
        audit=[dict(Ticker=s,Dager=h,Godkjent=h==21,Årsak='test') for s in rank.Ticker for h in [5,21]]
        self.assertEqual(explain(rank,['Oslo Børs'],HORIZONS[:1],audit)[:3],(1,1,0))
        self.assertEqual(explain(rank,['Oslo Børs'],HORIZONS,audit)[:3],(1,2,1))
