import unittest
from unittest.mock import patch,MagicMock
from pathlib import Path
import numpy as np
import pandas as pd
import quote_cache as qc
from research import ranked_targets, replay, RANKED

class CacheTests(unittest.TestCase):
    def setUp(self):
        self.frame=pd.DataFrame(np.random.default_rng(72).uniform(1,100,(1600,4)),
                                index=pd.bdate_range("2019-01-02",periods=1600),columns=qc.FIELDS)
        self.today=self.frame.index[-1]+pd.Timedelta(days=1)
        self.day=self.frame.index[-1].date()

    def test_size(self):
        blob=qc.encode(self.frame)
        self.assertLessEqual(len(blob),qc.MAX_BYTES)
        self.assertLess(qc.MAX_BYTES*len(qc.ALLOWED),8*qc.MIB)
        sql=Path(qc.__file__).with_suffix(".sql").read_text()
        self.assertTrue(all("'"+s+"'" in sql for s in qc.ALLOWED))
        self.assertEqual(sql.count("'"),len(qc.ALLOWED)*2)
        pd.testing.assert_frame_equal(qc.decode(blob,1300,self.day),self.frame.tail(1300),check_freq=False)
        with self.assertRaises(ValueError):
            qc.decode(blob,210,self.day)

    def run_db(self,frames,existing=(),size=0,total=0,lock=True):
        db=MagicMock()
        db.__enter__.return_value=db
        db.cursor.return_value.__enter__.return_value.rowcount=1
        def sql(q,params=None):
            r=MagicMock()
            if "advisory" in q: r.fetchone.return_value=(lock,)
            elif "pg_database_size" in q:r.fetchone.return_value=(size,total)
            elif "bars FROM" in q:r.__iter__.return_value=[("DNB.OL",self.day,1300,qc.encode(self.frame))]
            elif "sessions FROM" in q:r.fetchall.return_value=existing
            else:r.fetchone.return_value=(size,)
            return r
        db.execute.side_effect=sql
        with patch("quote_cache.connect",return_value=db):
            f,r=qc.sync("dbname=test",frames,["DNB.OL","EXTRA"],"5y",self.today)
        return f,r,db.cursor.return_value.__enter__.return_value.executemany.called

    def test_limits(self):
        data={"DNB.OL":self.frame}
        for kwargs in [dict(lock=False),dict(size=qc.TABLE_LIMIT),dict(total=qc.DB_LIMIT),dict(size=qc.TABLE_LIMIT-1)]:
            self.assertFalse(self.run_db(data,**kwargs)[2])
        self.assertTrue(self.run_db(data)[2])
        self.assertFalse(self.run_db(data,existing=[("DNB.OL",self.day,1300)])[2])
        self.assertFalse(self.run_db({"EXTRA":self.frame})[2])
        self.assertFalse(self.run_db({"DNB.OL":self.frame.iloc[:-10]})[2])

    def test_restore(self):
        f,r,w=self.run_db({},existing=[("DNB.OL",self.day,1300)],total=qc.DB_LIMIT)
        self.assertFalse(w)
        self.assertEqual(r['restored'],['DNB.OL'])
        self.assertEqual(f['DNB.OL'].index[-1],self.frame.index[-1])

class ReplayTests(unittest.TestCase):
    def test_ranked(self):
        names=["EQNR.OL","MOWI.OL","DNB.OL"]
        rng=np.random.default_rng(418)
        p=pd.DataFrame(100*np.exp(rng.normal(.001,.008,(500,3)).cumsum(axis=0)),
                       index=pd.bdate_range("2020-01-01",periods=500),columns=names)
        p['OSEBX.OL']=100.
        cfg=dict(max_positions=2,cash_pct=10,commission=29.,commission_bps=0.,spread_bps=15.,
                 max_position_pct=50,max_risk=3,sectors_limit=1)
        day=p.index[-31]
        target=ranked_targets(p,p,names,day,25000,cfg,p*1e5)
        change=p.copy()
        change.iloc[-30:]*=2
        after=ranked_targets(change,change,names,day,25000,cfg,change*1e5)
        pd.testing.assert_frame_equal(target["trades"],after["trades"])
        curve,summary,log,meta=replay(p,p,names,25000,cfg,6,5,volumes=p*1e5,ranked=True)
        self.assertTrue((log.Beslutning<log['Utført dato']).all())
        self.assertTrue(log.Strategi.eq(RANKED).any())
        self.assertTrue(curve["OSEBX (brutto)"].eq(25000).all())
        self.assertGreater(summary.set_index("Strategi").loc[RANKED,"Kostnader"],0)
        p.iloc[-10,p.columns.get_loc("OSEBX.OL")]=np.nan
        x,_,_,meta=replay(p,p,names,25000,cfg,6,5,volumes=p*1e5,ranked=True)
        self.assertNotIn("OSEBX (brutto)",x)
        self.assertEqual(meta["index_return"],0.)
        p.iloc[-1,p.columns.get_loc("OSEBX.OL")]=np.nan
        _,_,_,meta=replay(p,p,names,25000,cfg,6,5,volumes=p*1e5,ranked=True)
        self.assertIsNone(meta["index_return"])

    def test_correlation(self):
        from paper_builder import correlation_reason
        x=np.exp(np.cumsum(np.random.default_rng(452).normal(0,.01,150)))
        p=pd.DataFrame({"DNB.OL":x,"MOWI.OL":x*2},index=pd.bdate_range("2025-01-01",periods=150))
        self.assertIn("overstiger",correlation_reason(p,"DNB.OL",["MOWI.OL"],.8,p.index[-1]))
        self.assertIn("Utilstrekkelig",correlation_reason(p,"DNB.OL",["MOWI.OL"],.8,p.index[70]))

class Variants(unittest.TestCase):
    def test_hold_band(self):
        from research import suppress_small_trades
        cfg=dict(commission=0,commission_bps=0,spread_bps=0,cash_pct=10,max_position_pct=30)
        p={'a':100.,'b':100.,'c':100.}
        self.assertEqual(suppress_small_trades({'a':20,'b':20},{'a':21,'b':14,'c':10},p,10000,cfg),{'a':21,'b':20})
        self.assertEqual(suppress_small_trades({'a':30},{'a':31},p,10000,cfg),{'a':30})
        self.assertEqual(suppress_small_trades({'a':0},{'a':1},p,10000,cfg),{'a':0})

    def test_comparable(self):
        from research import comparable_oslo
        idx=pd.bdate_range('2021-01-01',periods=600)
        p=pd.DataFrame(100.,columns=['a','b','c','d'],index=idx)
        q=p.copy()
        p.iloc[0,0]=np.nan
        p.iloc[-5,1]=np.nan
        p.iloc[-1,2]=140
        sub,ok,bad=comparable_oslo(p,q,list(p),126,['d'])
        self.assertEqual(ok,['a'])
        self.assertEqual(len(sub),387)
        self.assertEqual(len(bad),3)

    def test_same_window(self):
        from research import BUFFER,SLOW,FILLED,MOM63,CASH,RANKED
        names=['EQNR.OL','MOWI.OL']
        x=np.exp(np.random.default_rng(426).normal(.002,.005,(410,2)).cumsum(axis=0))*100
        p=pd.DataFrame(x,columns=names,index=pd.bdate_range('2022-01-01',periods=len(x)))
        cfg=dict(max_positions=5,cash_pct=10,commission=29.,commission_bps=0.,spread_bps=15.,max_position_pct=30,max_risk=3,sectors_limit=2)
        curve,summary,log,m=replay(p,p,names,25000,cfg,6,21,volumes=p*1e5,ranked=True)
        self.assertTrue({BUFFER,SLOW,FILLED,MOM63}.issubset(curve.columns))
        self.assertEqual(sum(SLOW in d["Varianter"] for d in m["decisions"]),2)
        self.assertTrue((log.Beslutning<log["Utført dato"]).all())
        data=summary.set_index("Strategi")
        self.assertEqual(data.loc[CASH,"Snitt kontanter"],1.)
        self.assertLess(data.loc[FILLED,"Snitt kontanter"],data.loc[RANKED,"Snitt kontanter"])
        np.testing.assert_allclose((data["Første halvdel"]+1)*(data["Siste halvdel"]+1),data.Totalavkastning+1)
