import unittest
import numpy as np
import pandas as pd
from trials import asof_roe,read_reports,calibration_trial
from tracker import probability

class Trials(unittest.TestCase):
    def setUp(self):
        self.raw=b"Ticker,PeriodEnd,Published,ROE,Source\nA,2020-12-31,2021-01-15,.13,https://example.org/a\nA,2020-12-31,2021-02-15,.19,https://example.org/b\n"

    def test_release_and_revision(self):
        days=pd.to_datetime(['2021-01-15','2021-01-18','2021-02-15','2021-02-16','2022-12-31'])
        x=asof_roe(read_reports(self.raw,['A']),days,['A','B'])
        np.testing.assert_allclose(x.A,[np.nan,.13,.13,.19,np.nan],equal_nan=True)
        self.assertTrue(x.B.isna().all())

    def test_bad_sources(self):
        for raw in [self.raw.replace(b'https:',b'file:'),self.raw.replace(b'2021',b'2019'),self.raw.replace(b'.19',b'inf'),self.raw.replace(b'2021-02',b'2021-01')]:
            with self.assertRaises(ValueError):read_reports(raw,['A'])

    def test_calibration_purge(self):
        x=pd.Series(np.exp(np.random.default_rng(21).normal(0,.01,1300).cumsum()),index=pd.bdate_range('2018-01-01',periods=1300))
        obs=probability(x,21)['observations']
        self.assertEqual(obs.Sluttdato.iloc[-1],x.index[-1])
        result,a=calibration_trial(obs,21)
        self.assertEqual(len(result),4)
        obs.loc[obs.Sluttdato>=a.Dato.iloc[0],'Utfall']=1
        _,b=calibration_trial(obs,21)
        np.testing.assert_allclose(a.Kalibrert.iloc[:63],b.Kalibrert.iloc[:63])
