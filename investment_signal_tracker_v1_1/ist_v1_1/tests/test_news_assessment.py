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

    def test_refinement(self):
        def source(provider,q,*args):
            if ' OR ' in q:
                return self.fake("Equinor raises guidance")()*100
            return self.fake("Mowi issues profit warning")() if "Mowi" in q else []
        r=scan(["EQNR.OL","MOWI.OL"],fetch=source)
        self.assertEqual([len(v["articles"]) for v in r.values()],[1,1])
        self.assertEqual(r["MOWI.OL"]["status"][-1][1],"OK")

    def test_status_and_conflicts(self):
        self.assertEqual(e.classify("Orkla ASA: Status share buyback programme")[1],0)
        self.assertEqual(e.classify("Equinor tilbakekjøp av egne aksjer fjerde transje")[1],0)
        self.assertEqual(e.classify("Orkla announces new share buyback")[1],1)
        r=collect(["EQNR.OL"],self.fake("Equinor raises guidance","Equinor cuts guidance"))
        self.assertEqual(impact("EQNR.OL",r["EQNR.OL"],self.now)[0],0)

    def test_forward_window(self):
        from news_check import compare_news,freeze_news
        import json
        dates=pd.bdate_range("2026-10-01",periods=10)
        prices=pd.DataFrame({"OSEBX.OL":100.,"EQNR.OL":range(99,109)},index=dates)
        rank=pd.DataFrame([dict(Ticker="EQNR.OL",Teknisk=10.,Samlet=14.,Nyhetspoeng=4.)])
        raw=freeze_news(rank,15,datetime(2026,10,1,11,tzinfo=timezone.utc))
        now=datetime(2026,10,19,tzinfo=timezone.utc)
        df,first,last=compare_news(raw,prices,now=now)
        self.assertEqual(first,dates[1].date())
        self.assertEqual(last,dates[6].date())
        self.assertAlmostEqual(df.Avkastning.iloc[0],.05)
        with self.assertRaises(ValueError):
            compare_news(raw,prices.iloc[:6],now=now)
        changed=json.loads(raw)
        changed["rows"][0]["total"]=60
        with self.assertRaises(ValueError):
            compare_news(json.dumps(changed),prices,now=now)
        prices.loc[dates[3],"EQNR.OL"]=None
        self.assertTrue(compare_news(raw,prices,now=now)[0].Avkastning.isna().all())
