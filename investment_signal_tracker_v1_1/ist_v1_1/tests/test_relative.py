import unittest
from datetime import datetime,timezone
import pandas as pd
import numpy as np
from relative import estimate,horizons,round_trip
from news_assessment import collect,impact,channel_event,CHANNELS
from tracker import ASSETS


class RelativeTests(unittest.TestCase):
    def test_purge_and_baselines(self):
        y=np.ones(24)*.01
        r=estimate(y,np.ones(24),1,5)
        self.assertEqual(r["Tester"],8)
        self.assertEqual(r["Støtte"],"Uavklart")
        self.assertAlmostEqual(r["Bedring (pp)"],0.)
        self.assertIsNone(estimate(y[:14],np.ones(14),1,5)["Estimat (pp)"])
        side=np.tile([1,-1,-1,1],22)
        for d in [1,-1]:
            r=estimate(side*.02,side,d,5)
            self.assertEqual(r["Støtte"],"Over" if d>0 else "Under")
            self.assertAlmostEqual(r["Estimat (pp)"],2*44/59*d)

    def test_cutoff_and_next_close(self):
        idx=pd.bdate_range("2020-01-01",periods=510)
        x=np.arange(len(idx))
        p=pd.DataFrame({"EQNR.OL":100.+x,"OSEBX.OL":100.},index=idx)
        sample=horizons(p,"EQNR.OL",idx[499])
        self.assertEqual([r["Dager"] for r in sample],[5,10,21])
        for r in sample:
            h=r["Dager"]
            vals=[h/(100+i) for i in range(499-h,199,-h)]
            n=len(vals)
            self.assertEqual(r["Perioder"],n)
            if n>=15:
                self.assertAlmostEqual(r["Estimat (pp)"],100*np.median(vals)*n/(n+15))
        p.iloc[500:]=.1
        self.assertEqual(horizons(p,"EQNR.OL",idx[499]),sample)
        p.iloc[498,1]=np.nan
        self.assertEqual(horizons(p,"EQNR.OL",idx[498]),[])
        self.assertLess(horizons(p,"EQNR.OL",idx[499])[0]["Perioder"],sample[0]["Perioder"])

    def test_costs(self):
        trades=pd.DataFrame({"Ticker":["A"],"Beløp NOK":[4000.]})
        self.assertAlmostEqual(round_trip(trades,dict(commission=29,commission_bps=0,spread_bps=15))["A"],1.75)

    def test_fanout_and_conflicts(self):
        now=datetime.now(timezone.utc)
        def fetch(provider,q,*args):
            self.assertLessEqual(len(q),215)
            return [dict(title="Bilfraktratene steg",seendate=now.isoformat(),domain="test",url="https://example.org/story")]
        data=collect(ASSETS,fetch)
        for s in ("HAUTO.OL","WAWI.OL"):
            self.assertEqual(len(data[s]["indirect"]),1)
            self.assertGreater(impact(s,data[s],now)[0],0)
        self.assertEqual(impact("FRO.OL",data["FRO.OL"],now)[0],0)
        self.assertEqual(channel_event("Aluminum prices surged"),("Aluminium",1))
        self.assertEqual(channel_event("Norske forsvarsutgiftene falt"),("Forsvar",-1))
        self.assertIsNone(channel_event("Broadcom’s custom AI chip sales surge 270%"))
        self.assertIsNone(channel_event("Japan Plans Defense Spending Increase Amid US Pressure"))
        self.assertIsNone(channel_event("Japan defense spending rises"))
        self.assertEqual(channel_event("Global chip sales rise"),("Halvledere",1))
        self.assertIsNone(channel_event("Aluminum prices may rise"))
        self.assertIsNone(channel_event("Oil prices rise and chip sales rise"))
        self.assertIsNone(channel_event("Byggekostnadene stiger ikke"))
        self.assertTrue(all(set(mapping)<=set(ASSETS) for _,mapping in CHANNELS.values()))

    def test_cost_for_alternative_uses_whole_shares(self):
        from relative import candidate_costs
        idx=pd.DatetimeIndex(["2026-12-16"])
        prices=pd.DataFrame({"EQNR.OL":[100.]},index=idx)
        snap=dict(prices=prices,quotes=prices)
        rank=pd.DataFrame([dict(Ticker="EQNR.OL",Signal="Kjøpskandidat",Samlet=11,Dato=idx[0])])
        cfg=dict(commission=29,commission_bps=0,spread_bps=0)
        self.assertEqual(candidate_costs(pd.DataFrame(),cfg,snap,rank,128),{})
        self.assertAlmostEqual(candidate_costs(pd.DataFrame(),cfg,snap,rank,4500)["EQNR.OL"],200*29/4400)
