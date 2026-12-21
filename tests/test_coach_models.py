"""Synthetic-only tests: never import real coaching snapshots into public CI."""
import importlib.util
from pathlib import Path
import unittest
import numpy as np
import pandas as pd

spec = importlib.util.spec_from_file_location("replay", Path(__file__).resolve().parents[1] / "scripts/coach-models/replay.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class ReplayTests(unittest.TestCase):
    def setUp(self):
        i = np.arange(40)
        self.h = pd.DataFrame(dict(TeamID=i, coach=["C"+str(n) for n in i], school=["S"+str(n) for n in i],
            hire_season=2000+i//3, base=8+i%4, target=10+i%6, prior_kpoe=i%5-2,
            prior_ckp=9+i%7, prior_csoe=45+i%13, n=1+i%6))
        self.current = pd.DataFrame(dict(coach=["X", "Y"], school=["A", "B"], base=[15., 15.],
            prior_kpoe=[3., np.nan], prior_ckp=[12., np.nan], n=[5, 0]))
        self.trans = self.h.rename(columns={"prior_csoe":"simplified_career","target":"target_v2_3"}).assign(
            target_v2_3=lambda d:d.target_v2_3*4, dest_baseline=i%7/10, origin_baseline=i%5/10,
            dest_conf=.5, origin_conf=i%3/10, origin_abs=i%9/10)
        self.residuals = pd.DataFrame(dict(horizon=3, hire_season=2000+i//3, error=i%9-4))
        self.c = self.trans.iloc[:2].copy().assign(pool="synthetic")
        self.c.loc[self.c.index[1], "simplified_career"] = np.nan

    def test_kpoe_same_hire_never_in_training(self):
        r = m.kpoe(self.h, self.current, 2026)
        v = r["kp_rolling_validation"]
        for y, g in v.groupby("hire_season"):
            self.assertTrue((g.train_n == (self.h.hire_season+2<y).sum()).all())
        self.assertEqual(v.groupby("mode").size().nunique(), 1)
        self.assertTrue(np.isnan(r["kp_current"].pKP.iloc[1]))
        f = r["kp_coefficients"].set_index("mode").loc["pKP"]
        self.assertAlmostEqual(r["kp_current"].pKP.iloc[0], 15+f.intercept+5/8*(f.coefficient1*3+f.coefficient2*(12-15)))
        self.assertAlmostEqual(r["kp_current"].delta_from_current_cKP.iloc[0], r["kp_current"].pKP.iloc[0]-12)

    def test_destination_delta_and_cutoff(self):
        a = m.kpoe(self.h, self.current, 2026, 15)
        b = m.kpoe(self.h, self.current, 2026, 20)
        slope = a["kp_coefficients"].set_index("mode").loc["pKP","coefficient2"]
        self.assertAlmostEqual(b["kp_current"].pKP.iloc[0]-a["kp_current"].pKP.iloc[0], 5*(1-5/8*slope))
        # A future completed outcome cannot alter any fit at the declared cutoff.
        future = self.h.iloc[[-1]].assign(TeamID=999, hire_season=2026, target=999)
        c = m.kpoe(pd.concat([self.h,future]), self.current, 2026)
        pd.testing.assert_frame_equal(a["kp_coefficients"], c["kp_coefficients"])

    def test_duplicate_hire_rejected(self):
        with self.assertRaises(ValueError):
            m.kpoe(pd.concat([self.h,self.h.iloc[[0]]]), self.current, 2026)

    def test_csoe_bounds_and_missing(self):
        r = m.csoe(self.trans,self.residuals,self.c,2026)
        p = r["cs_current"].set_index("TeamID")
        self.assertTrue(0 <= p.loc[0,"p10"] <= p.loc[0,"p90"] <= 100)
        self.assertTrue(0 <= p.loc[0,"prob_above50"] <= 1)
        self.assertTrue(np.isnan(p.loc[1,"predicted_csoe"]))
        self.assertEqual(r["cs_calibration_summary"].training_n.iloc[0],40)

if __name__ == "__main__":
    unittest.main()
