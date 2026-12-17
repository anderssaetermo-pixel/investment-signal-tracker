import unittest
from unittest.mock import patch
import pandas as pd
import numpy as np
import daily_prices as d
from paper_builder import ranked_paper
from tracker import ASSETS


class DailyBars(unittest.TestCase):
    def setUp(self):
        self.until=pd.Timestamp('2026-12-17')
        self.dates=pd.date_range('2026-12-15',periods=3,tz='Asia/Tokyo')
        self.raw=pd.DataFrame({'Open':[80,90,94],'Close':[85,93,100],
                               'Adj Close':[42,46,50],'Volume':[200,300,350]},index=self.dates)

    def test_layouts_and_local_date(self):
        for raw in (self.raw,pd.concat({'AAPL':self.raw},axis=1),
                    pd.concat({'AAPL':self.raw},axis=1).swaplevel(axis=1)):
            frames=d.normalize(raw,['AAPL'],self.until)
            p,v,q,o=d.matrices(frames)
            self.assertEqual(p.index[-1],self.until-pd.Timedelta(days=1))
            self.assertEqual([x.iloc[-1,0] for x in (p,v,q,o)],[46,300,93,90])
            copy=d.read_csv(d.to_csv(frames),['AAPL'],self.until)
            pd.testing.assert_frame_equal(copy['AAPL'],frames['AAPL'],check_names=False,check_freq=False)

    def test_bad_values(self):
        raw=self.raw.drop(columns='Adj Close').astype(float)
        raw.iloc[1,0]=np.inf
        p,_,q,o=d.matrices(d.normalize(raw,['DNB.OL'],self.until))
        self.assertEqual(p.attrs['unadjusted'],['DNB.OL'])
        self.assertTrue(o.iloc[-1].isna().all())
        self.assertEqual(p.iloc[-1,0],q.iloc[-1,0])

    def test_recovery(self):
        calls=[]
        def download(symbols,**kwargs):
            calls.append(symbols)
            if len(calls)==1:
                return pd.concat({"AAPL":self.raw.drop(columns="Open")},axis=1)
            return pd.concat({s:self.raw for s in symbols},axis=1)
        out=d.fetch(["AAPL","MSFT"],download=download,until=self.until)
        self.assertEqual(len(calls),2)
        self.assertEqual(set(out),{"AAPL","MSFT"})
        self.assertTrue(out['AAPL'].Open.notna().all())

    def test_invalid_archive(self):
        frame=d.normalize(self.raw,['AAPL'],self.until)
        raw=d.to_csv(frame)
        for data in (raw+raw.split(b'\n',1)[1],raw.replace(b'2026-12-16',b'2026-12-17'),b'wrong,columns'):
            with self.assertRaises(ValueError):
                d.read_csv(data,['AAPL'],self.until)


class RankedPaper(unittest.TestCase):
    def setUp(self):
        self.names=['EQNR.OL','AKRBP.OL','DNB.OL','MOWI.OL']
        day=pd.Timestamp("2026-12-16")
        p=pd.DataFrame(100.,index=[day],columns=self.names)
        self.today=day+pd.Timedelta(days=1)
        self.snap=dict(prices=p,quotes=p,unadjusted=[],demo=False,
                       risk={s:dict(basis='NOK',grade=1,level='Moderat',turnover=2e6) for s in self.names})
        self.rank=pd.DataFrame([dict(Ticker=s,Navn=ASSETS[s][0],Marked="Oslo Børs",Dato=str(day.date()),
                     Signal='Kjøpskandidat',Samlet=v,Teknisk=20,Nyhetspoeng=v-20,Nyhetsbilde="Test")
                     for s,v in zip(self.names,[22,25,19,9])])
        self.cfg=dict(max_positions=2,cash_pct=10,max_position_pct=30,commission=29.,
                      commission_bps=0.,spread_bps=15.,sectors_limit=1,max_risk=2)

    def proposal(self,capital=25000):
        return ranked_paper(self.snap,self.rank,['Oslo Børs'],capital,self.cfg,self.today)

    def test_allocation(self):
        trades,excluded,cash,n,budget=self.proposal()
        self.assertEqual(trades.Ticker.tolist(),['AKRBP.OL','DNB.OL'])
        self.assertEqual((n,budget),(4,7500))
        self.assertAlmostEqual(cash+trades['Beløp NOK'].sum()+trades['Kostnad NOK'].sum(),25000)
        self.assertTrue(self.proposal(100)[0].empty)
        self.assertNotIn("Oppside P",trades)

    def test_exclusion_reasons(self):
        self.snap["unadjusted"]=['EQNR.OL']
        self.snap['risk']['DNB.OL']['turnover']=999999
        self.snap['risk']['AKRBP.OL']['grade']=3
        self.assertEqual(self.proposal()[1]['Årsak'].nunique(),4)
        self.assertTrue(self.proposal()[0].empty)
        self.today+=pd.Timedelta(days=7)
        self.assertTrue(self.proposal()[0].empty)


class RetryDate(unittest.TestCase):
    def test_old_series_replaced_as_a_whole(self):
        params=[]
        def download(names,**kw):
            params.append(kw)
            last="2026-12-15" if len(params)==1 else "2026-12-16"
            return pd.DataFrame(len(params),columns=d.FIELDS,index=pd.bdate_range(end=last,periods=300))
        out=d.fetch(["DNB.OL"],download=download,until=pd.Timestamp("2026-12-17"))
        self.assertEqual(params[1]["end"],"2026-12-17")
        self.assertNotIn("period",params[1])
        self.assertEqual(out["DNB.OL"].Close.min(),2)

    def test_rebalance_preview(self):
        from paper_builder import rebalance_preview
        fixture=RankedPaper()
        fixture.setUp()
        snap=fixture.snap
        snap['symbols']=fixture.names
        out,cash=rebalance_preview(snap,fixture.rank,25000,fixture.cfg,{'EQNR.OL':73},fixture.today)
        self.assertEqual(out.set_index('Ticker').loc['EQNR.OL','Handling'],'Behold')
        self.assertGreater(cash,2500)
        self.assertAlmostEqual(cash+100*out.Mål.sum()+out.Kostnad.sum(),25000)
        self.assertAlmostEqual(out.Vekt_før_pct.sum(),29.2)
        self.assertAlmostEqual(out.Handel_kr.sum(),100*(out.Mål.sum()-73))
        with self.assertRaises(ValueError):
            rebalance_preview(snap,fixture.rank,1000,fixture.cfg,{'EQNR.OL':73},fixture.today)
        snap['quotes'].loc[:,'EQNR.OL']=float('nan')
        with self.assertRaises(ValueError):
            rebalance_preview(snap,fixture.rank,25000,fixture.cfg,{'EQNR.OL':73},fixture.today)
