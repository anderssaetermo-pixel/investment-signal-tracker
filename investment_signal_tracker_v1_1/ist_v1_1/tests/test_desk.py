import unittest
import numpy as np
import pandas as pd
from collections import Counter
from tracker import ASSETS
from quote_cache import ALLOWED
from oslo_list import EXTRA,VENUE,MAIN,GROWTH,EXPAND
from outlook import forecasts,factors,summarize,WINDOWS


class DeskTests(unittest.TestCase):
    def test_directory(self):
        names=[s for s,a in ASSETS.items() if a[1]==MAIN]
        self.assertEqual(Counter(VENUE.get(s,MAIN) for s in names),{MAIN:194,GROWTH:85,EXPAND:9})
        self.assertFalse(set(EXTRA)&ALLOWED)
        self.assertEqual(len(set(names)&ALLOWED),48)

    def test_timing(self):
        data=np.random.default_rng(42).normal(.001,.01,(2520,13))
        names=[s for s,a in ASSETS.items() if a[1]==MAIN][:12]
        p=pd.DataFrame(100*np.exp(data.cumsum(axis=0)),columns=names+['OSEBX.OL'],index=pd.bdate_range('2016-01-01',periods=len(data)))
        small=factors(p[names].iloc[:1500])
        full=factors(p[names])
        for a,b in zip(small,full):
            pd.testing.assert_frame_equal(a,b.iloc[:1500])
        out=forecasts(p,names)
        for s in names:
            self.assertEqual(set(out[s]['windows']),set(WINDOWS))
            self.assertLessEqual(out[s]['windows'][252]['n'],9)
            self.assertFalse(out[s]['windows'][252]['supported'])
            self.assertTrue(0<=out[s]['windows'][21]['up']<=1)
        self.assertEqual(forecasts(p,names,['OSEBX.OL']),{})
        self.assertFalse(forecasts(p,names[:6])[names[0]]['windows'])
        p.iloc[-1,-1]=np.nan
        self.assertFalse(forecasts(p,names))

    def test_purge(self):
        # A change in the immediately preceding window cannot affect the first test forecast.
        rows=[[.6,.03,.01,.5,.02,0.]]*8
        self.assertIsNone(summarize(rows[:7]))
        s=summarize(rows)
        self.assertEqual(s["tests"],3)
        self.assertAlmostEqual(s['bias'],np.mean([(.5-.6)*5/(n+5) for n in (4,5,6)]))
        self.assertAlmostEqual(s['ret'],(.03*8+.02*5)/13)
        self.assertFalse(s['supported'])

    def test_partial_pooling(self):
        from outlook import individual
        records=[[.5,0.,0.,.5,0.,0.]]*40
        group=summarize(records)
        own=np.full(40,np.nan)
        own[:5]=.02
        self.assertFalse(individual(records,own,group)["personal"])
        own[:]=.02
        result=individual(records,own,group)
        self.assertAlmostEqual(result["up"],.75)
        self.assertAlmostEqual(result["ret"],.01)
        self.assertEqual(result["tests"],33)
        self.assertFalse(result["supported"])
