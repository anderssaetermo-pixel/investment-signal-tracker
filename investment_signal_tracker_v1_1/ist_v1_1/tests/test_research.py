import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd
from portfolio_builder import build_proposal, evaluate_candidates
from research import decide, replay, execute, cost, portfolio_risk, BUILDER, HOLD, CASH
from risk_engine import enrich
from tracker import screen, to_nok, probability
from validation import passes

CFG=dict(max_positions=2,cash_pct=10,commission=29.,commission_bps=15.,spread_bps=15.,
         max_position_pct=60,max_risk=3)
SYMS=['DNB.OL','MOWI.OL']


class ResearchTests(unittest.TestCase):
    def setUp(self):
        r=np.random.default_rng(443).normal(.001,.009,(1000,2))
        self.p=pd.DataFrame(100*np.exp(r.cumsum(axis=0)),index=pd.bdate_range('2019-01-01',periods=1000),columns=SYMS)

    def test_future_invariance(self):
        day=self.p.index[-75]
        a=[]; b=[]
        first=decide(self.p,self.p,SYMS,day,25000,CFG,a)
        changed=self.p.copy()
        changed.iloc[-74:]*=3
        next_plan=decide(changed,changed,SYMS,day,25000,CFG,b)
        self.assertTrue(a)
        self.assertEqual(a,b)
        pd.testing.assert_frame_equal(first['trades'],next_plan['trades'])

    def test_parity_with_live_even_when_invested(self):
        model=dict(base_rate=.54,better=True,blocks=30,stable=True,interval=(.01,.03),tail=.0001,
                   nonoverlap=.01,n=1300,skill=.08,brier=.2,baseline=.22,prob=.7)
        with patch('portfolio_builder.probability',return_value=model):
            day=self.p.index[-75]
            p=self.p.loc[:day]
            rank,_=screen(p,SYMS,day)
            rank,risk=enrich(p,p*10,rank,p)
            est,errs=evaluate_candidates(rank,risk,p)
            expected=build_proposal(rank,risk,p,p,capital=25000,now=day,estimates=est,model_errors=errs,**CFG)
            actual=decide(self.p,self.p,SYMS,day,25000,CFG,[],volumes=p*10)
            self.assertGreater(len(expected['trades']),0)
            pd.testing.assert_frame_equal(actual['trades'],expected['trades'])

    def test_gate(self):
        m=dict(better=True,blocks=15,stable=True,interval=(.001,.1),nonoverlap=.003,tail=.01)
        self.assertTrue(passes(m,3))
        self.assertFalse(passes(m,6))
        self.assertFalse(passes(dict(m,stable=False),3))
        self.assertFalse(passes(dict(m,blocks=3),3))

    def test_execution(self):
        log=[]
        cash,units=execute((500,{}),{'a':10},{'a':100},CFG,2,log,'x',1)
        self.assertEqual(units['a'],4)
        self.assertAlmostEqual(cash,70.4)
        cash,units=execute((cash,units),{},{'a':100},CFG,3,log,'x',2)
        self.assertAlmostEqual(cash,440.8)
        self.assertEqual(units['a'],0)
        self.assertEqual(cost(30000,CFG),90)

    def test_replay(self):
        curve,_,log,m=replay(self.p,self.p,SYMS,25000,CFG,2,21)
        self.assertTrue((log['Beslutning']<log['Utført dato']).all())
        self.assertEqual(log.loc[log.Strategi==HOLD,'Utført dato'].nunique(),1)
        self.assertTrue(curve[CASH].eq(25000).all())
        self.assertEqual(len(m['decisions']),2)
        self.assertTrue((curve>0).all().all())

    def test_missing_close(self):
        q=self.p.copy()
        q.iloc[-2,0]=np.nan
        with self.assertRaises(ValueError): replay(self.p,q,SYMS,25000,CFG,2)

    def test_pence(self):
        p=pd.DataFrame({'SHEL.L':2500.,'GBPNOK=X':14.},index=self.p.index)
        self.assertAlmostEqual(to_nok(p,['SHEL.L'])[0].iloc[0,0],350.)

    def test_risk_contributions(self):
        vol,corr,c=portfolio_risk(self.p,dict(zip(SYMS,[.3,.4])))
        self.assertAlmostEqual(vol,c.sum())

    def test_outcomes(self):
        s=self.p.iloc[:,0]
        d=probability(s,21)
        obs=d['observations'].set_index('Dato')
        self.assertTrue((obs.Utfall==(s.shift(-21)>s).reindex(obs.index)).all())
        self.assertEqual(d['count_nonoverlap'],len(obs.iloc[::21]))
