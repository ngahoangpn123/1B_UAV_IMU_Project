"""Run from repo root: python -m unittest discover -s tests -p test_rpm_hybrid.py."""
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from src.algorithm.rpm_b3.core import filter_input, lowpass_causal
from src.algorithm.rpm_b3.hybrid import (
    filter_hybrid, save_submission, output_path, validate_config,
)


class HybridTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.fs = 2000
        self.t = np.arange(2000) / self.fs
        rng = np.random.default_rng(2026)
        self.g = rng.normal(0, 0.01, (len(self.t), 3))
        self.g += (np.sin(2 * np.pi * 3 * self.t) +
                   .2 * np.sin(2 * np.pi * 150 * self.t))[:, None]
        self.a = self.g + np.array([0., 0., 9.81])
        self.motor = np.full((len(self.t), 4), 2 * np.pi * 150)
        self.motor[500:550, 0] = 0
        self.input = self.make_input("full", len(self.t))

    def make_input(self, name, n):
        p = self.root / (name + "_input.npz")
        np.savez(p, t=self.t[:n], gyro_meas=self.g[:n],
                 acc_meas=self.a[:n], motor_speed=self.motor[:n],
                 meta=json.dumps(dict(fs=self.fs, seed=2026, case="synthetic")))
        return p

    def test_exact_cascade_and_output(self):
        for degraded in (False, True):
            mode = "B3_degraded" if degraded else "B3"
            expected = lowpass_causal(filter_input(self.input, 30, 3, mode),
                                      110, self.fs)
            y = filter_hybrid(self.input, degraded=degraded)
            np.testing.assert_array_equal(y, expected)
            self.assertEqual(y.shape, (2000, 6))
            self.assertTrue(np.isfinite(y).all())
            out = self.root / ("degraded.npz" if degraded else "normal.npz")
            save_submission(out, self.input, "Hybrid_degraded" if degraded else "Hybrid")
            with np.load(out, allow_pickle=False) as z:
                np.testing.assert_array_equal(z["gyro_filt"], y[:, :3])
                np.testing.assert_array_equal(z["acc_filt"], y[:, 3:])
                meta = json.loads(str(z["meta"]))
                self.assertTrue(meta["uses_rpm"])
                self.assertEqual(meta["interface_version"], "0.2.4")

    def test_prefix_causality(self):
        prefix = self.make_input("prefix", 1000)
        for degraded in (False, True):
            np.testing.assert_array_equal(filter_hybrid(self.input, degraded)[:1000],
                                          filter_hybrid(prefix, degraded))

    def test_case_layout_and_config(self):
        self.assertEqual(output_path(self.root, self.input),
                         self.root / "synthetic" / "full.npz")
        p = Path(__file__).resolve().parents[1] / "configs/algorithm/hybrid_rpm.json"
        validate_config(p)
        wrong = self.root / "wrong.json"
        wrong.write_text(json.dumps(dict(q=20, h=3)))
        with self.assertRaises(ValueError):
            validate_config(wrong)


if __name__ == "__main__":
    unittest.main()
