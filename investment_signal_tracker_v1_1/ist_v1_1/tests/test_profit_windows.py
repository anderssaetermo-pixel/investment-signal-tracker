import unittest
import pandas as pd
from profit_windows import windows


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.p=pd.DataFrame({"A":[10,100,90,110,95,110,200,55],"B":[20,100,100,105,110,120,125,130]},
            index=pd.bdate_range("2020-01-01",periods=8))

    def test_nonoverlap(self):
        t,d=windows(self.p,2,"B")
        self.assertEqual(len(d),3)
        self.assertAlmostEqual((1+d.A).prod(),.55)
        self.assertEqual(t.at["A","I pluss"],1)
        self.assertEqual(t.at["A","I minus"],1)
        self.assertEqual(t.at["A","Slo kjøp og hold"],1)
        self.assertAlmostEqual(t.at["A","Snitt ved tap"],-.5)
        self.assertTrue(pd.isna(t.at["B","Snitt ved tap"]))

    def test_bad(self):
        for p in (self.p.iloc[::-1],self.p.iloc[:2],self.p.where(self.p!=90)):
            with self.assertRaises(ValueError):
                windows(p,2,"B")
