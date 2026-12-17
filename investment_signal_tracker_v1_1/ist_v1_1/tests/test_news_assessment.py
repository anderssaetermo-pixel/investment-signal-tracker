from datetime import datetime,timezone,timedelta
from unittest import TestCase
import pandas as pd
import event_engine as e
from market_news import batches, query_for_group, scan, parse_rss, timeline
from news_assessment import assess, collect, channel_event, impact

class NewsAssessmentTests(TestCase):
    def setUp(self):
        self.now=datetime.now(timezone.utc)-timedelta(seconds=1)

    def fake(self,*titles):
        return lambda *args:[dict(title=t,seendate=self.now.isoformat(),domain="source",url=f"https://example.org/{i}") for i,t in enumerate(titles)]

    def test_whole_universe(self):
        groups=list(batches(e.ASSETS))
        self.assertEqual([s for g in groups for s,_ in g],list(e.ASSETS))
        for g in groups:
            q=query_for_group(g)
            self.assertLessEqual(len(q),215)
            self.assertLessEqual(q.count("("),1)
        progress=[]
        r=collect(e.ASSETS,self.fake("BP plc raises guidance","Equinor beats estimates"),progress.append)
        self.assertEqual(set(r),set(e.ASSETS))
        self.assertEqual(len(timeline(r)),2)
        self.assertEqual(progress[-1],1.)
        self.assertEqual(r["BP.L"]["summary"]["classified"],1)

    def test_outage(self):
        def fail(provider,*args):
            if provider=="Google News":
                raise OSError
            return []
        r=scan(["EQNR.OL"],fetch=fail)
        self.assertEqual(r["EQNR.OL"]["status"][-1],("GDELT","OK",0))
        def down(*args):
            raise TimeoutError
        r=collect(e.ASSETS,down)
        self.assertTrue(all(impact(s,v,self.now)[1]=="Kildefeil" for s,v in r.items()))

    def test_rss(self):
        raw=b"<rss><channel><item><title>Equinor - Test</title><source>Test</source><pubDate>Wed, 16 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>"
        self.assertEqual(parse_rss(raw)[0]["title"],"Equinor")
        with self.assertRaises(ValueError):
            parse_rss(b"<!DOCTYPE rss><rss/>")

    def test_channels(self):
        for t in ["Hormuz may close","Hormuz er ikke stengt","Oil prices rise then fall","Salmon prices could rise","Oil prices rise?"]:
            self.assertIsNone(channel_event(t))
        self.assertEqual(channel_event("Hormuzstredet er stengt"),("Olje",1))
        self.assertEqual(channel_event("Lakseprisen faller"),("Laks",-1))
        r=collect(["EQNR.OL","YAR.OL","MOWI.OL"],self.fake("Natural gas prices rise"))
        self.assertGreater(impact("EQNR.OL",r["EQNR.OL"],self.now)[0],0)
        self.assertLess(impact("YAR.OL",r["YAR.OL"],self.now)[0],0)
        self.assertEqual(impact("MOWI.OL",r["MOWI.OL"],self.now)[0],0)

    def test_stale_unknown_future(self):
        for stamp in [None,self.now+timedelta(minutes=2),self.now-timedelta(days=4)]:
            a=e.article("EQNR.OL","Equinor raises guidance","https://example.org","x",stamp,"UTC","GDELT")
            self.assertIsNone(e.summary(e.merge_articles([[a]],3,self.now),self.now)["score"])
            self.assertFalse(impact("EQNR.OL",{"articles":[a],"status":[("X","OK",1)]},self.now)[0])

    def test_ranking_and_decay(self):
        rank=pd.DataFrame({"Ticker":["EQNR.OL","MOWI.OL","BP.L"],"Score":[.09,.11,.19]})
        r=collect(rank.Ticker,self.fake("Equinor raises guidance","Equinor beats estimates","Mowi issues profit warning"))
        a,d=assess(rank,r,15,self.now)
        self.assertEqual(len(d["EQNR.OL"]),1)
        self.assertEqual(a.Utsikt.tolist(),["Opp","Uavklart","Opp"])
        self.assertEqual(a.Nyhetspoeng.tolist(),[7.5,-7.5,0.])
        b,_=assess(rank,r,15,self.now+timedelta(days=1))
        self.assertAlmostEqual(b.Nyhetspoeng.iloc[0],5)
        c,_=assess(rank,r,0,self.now)
        self.assertTrue(c.Samlet.equals(c.Teknisk))
        self.assertNotIn("Samlet",rank)

    def test_conflict_and_uncertainty(self):
        for titles in [("Equinor and Mowi beat estimates",),("Equinor may raise guidance",),("Equinor øker utbyttet","Equinor kutter utbyttet")]:
            r=collect(["EQNR.OL"],self.fake(*titles))
            self.assertEqual(impact("EQNR.OL",r["EQNR.OL"],self.now)[0],0)
