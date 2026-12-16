import unittest
import pandas as pd
import numpy as np
from trade_signals import calculate,board,simulation,universe

class TestTradeSignals(unittest.TestCase):
    def setUp(self):
        names=['DNB.OL','MOWI.OL','KOG.OL','EQNR.OL','TOM.OL','STB.OL']
        t=np.arange(800)[:,None]
        self.p=pd.DataFrame(100*np.exp(t*np.array([.003,.002,.001,.0005,-.001,-.002])),
                            index=pd.bdate_range('2020-01-01',periods=800),columns=names)
        self.today=self.p.index[-1]+pd.Timedelta(days=1)

    def compute(self,p):
        return calculate(p,list(p))

    def test_position(self):
        a=self.compute(self.p)
        new=board(a,[],self.today).set_index('Ticker')
        held=board(a,self.p.columns,self.today).set_index('Ticker')
        self.assertEqual(new.loc['DNB.OL','Signal'],'Kjøp')
        self.assertEqual(new.loc['STB.OL','Signal'],'Avvent')
        self.assertEqual(held.loc['DNB.OL','Signal'],'Behold')
        self.assertEqual(held.loc['STB.OL','Signal'],'Selg')
        self.assertNotIn('Selg',set(new.Signal))
        self.assertNotIn('Kjøp',set(held.Signal))

    def test_same_day_and_stale(self):
        for n in (0,5):
            with self.assertRaises(ValueError):
                board(self.compute(self.p),[],self.p.index[-1]+pd.Timedelta(days=n))

    def test_bad_data(self):
        for value in [np.nan,np.inf,-1,0]:
            x=self.p.copy()
            x.iloc[-50,0]=value
            out=board(self.compute(x),['DNB.OL'],self.today)
            self.assertEqual(out.set_index('Ticker').loc['DNB.OL','Signal'],'Mangler data')
        with self.assertRaises(ValueError):
            board(calculate(self.p,list(self.p),list(self.p)[:2]),[],self.today)

    def test_no_future(self):
        p=self.p.copy()
        p.iloc[-50:,0]/=10
        for k in ['enter','leave','rank']:
            pd.testing.assert_frame_equal(self.compute(p)[k].iloc[:-50],self.compute(self.p.iloc[:-50])[k])

    def test_next_close_and_fees(self):
        c,log,names=simulation(self.compute(self.p),252,30)
        self.assertEqual(len(names),6)
        self.assertEqual(len(log),2)
        self.assertTrue((log.Beslutning==c.index[0]).all())
        self.assertTrue((log.Utførelse==c.index[1]).all())
        self.assertAlmostEqual(c.Signal.iloc[1],1-.003*2/6)
        self.assertAlmostEqual(c['Kjøp og hold'].iloc[1],.997)
        self.assertAlmostEqual(c['Signal dobbel kostnad'].iloc[1],.998)
        self.assertAlmostEqual(c['Signal brutto'].iloc[1],1.)
        self.assertAlmostEqual(c['Samme aksjeandel brutto'].iloc[1],1.)

    def test_no_repeated_sells(self):
        p=self.p.copy()
        p.iloc[-5:,0]/=10
        _,log,_=simulation(self.compute(p),252,0)
        exits=log[(log.Ticker=='DNB.OL')&(log.Signal=='Selg')]
        self.assertEqual(len(exits),1)
        self.assertEqual(exits.iloc[0].Utførelse,p.index[-4])

    def test_missing_calendar_session(self):
        x=self.p.copy()
        x.iloc[-2,:]=np.nan
        x['OSEBX.OL']=100.
        with self.assertRaises(ValueError):
            board(calculate(x,list(self.p),calendar='OSEBX.OL'),[],self.today)

    def test_market_split(self):
        self.assertEqual(universe(['AAPL','DNB.OL','AAPL','VT'],'USA'),['AAPL'])
