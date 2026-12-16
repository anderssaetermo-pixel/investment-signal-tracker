import unittest
import json
import numpy as np
import pandas as pd
from forward import freeze,score_file,factor_study


class ForwardTests(unittest.TestCase):
    def setUp(self):
        self.names=['DNB.OL','MOWI.OL','KOG.OL','TOM.OL','EQNR.OL']
        self.p=pd.DataFrame(np.exp(np.random.default_rng(45).normal(0,.01,(500,5)).cumsum(axis=0)),
                            index=pd.bdate_range("2019-01-01",periods=500),columns=self.names)
        snap=dict(symbols=self.names,demo=False)
        m=dict(Ticker=self.names[0],Forecast=.75,BaseRate=.5,AsOf="2019-01-01",
               Dager=5,Godkjent=False,Tag="Kort")
        self.raw=freeze(snap,[m],pd.DataFrame(columns=['Ticker','Tidshorisont']),{},'2019-01-02T12:00:00+00:00')

    def test_index_gap(self):
        prices=self.p.assign(**{"OSEBX.OL":100.})
        self.assertEqual(score_file(self.raw,prices).Status.iloc[0],"Fullført")
        prices.iloc[2,0]=np.nan
        self.assertEqual(score_file(self.raw,prices).Status.iloc[0],"Hull i historikken")

    def test_score_and_wait(self):
        self.assertEqual(score_file(self.raw,self.p.iloc[:4]).Status.iloc[0],"Venter")
        row=score_file(self.raw,self.p).iloc[0]
        self.assertEqual(row.Utfall,int(self.p.iloc[5,0]>self.p.iloc[0,0]))
        self.assertAlmostEqual(row.Gevinst,.25-(.75-row.Utfall)**2)
        self.assertFalse(row.Bestått)

    def test_late_and_missing(self):
        doc=json.loads(self.raw)
        doc['created']='2019-02-02T00:00:00Z'
        self.assertEqual(score_file(json.dumps(doc),self.p).iloc[0].Status,'For sent registrert')
        self.assertEqual(score_file(self.raw,self.p.iloc[1:]).iloc[0].Status,'Mangler startkurs')

    def test_invalid(self):
        with self.assertRaises(ValueError): score_file(self.raw.replace('0.75','1.5'),self.p)
        with self.assertRaises(ValueError): freeze(dict(demo=True),[],None,{},'')

    def test_factor_periods(self):
        x=factor_study(self.p,self.names)
        self.assertEqual(x.Faktor.nunique(),3)
        self.assertTrue(x.IC.abs().le(1.00001).all())
        self.assertEqual(x.Dato.min(),self.p.index[252])
