"""Tests for chart generation (the new experiment figures)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from collatzlab import charts  # noqa: E402


def _fake_results():
    k_max = 30
    row = {"class": 255, "count": 100, "weight": 0.1, "mean": 52.0,
           "emp": [0.5] * k_max, "m3": [0.4] * k_max, "m4": [0.5] * k_max,
           "flat": [0.33] * k_max, "prefix": "UDUDUDU",
           "alive_end": 10, "mae_flat": 0.1, "mae_m4": 0.001,
           "mae_flat_pp": 0.1, "mae_m4_pp": 0.001}
    row2 = {**row, "class": 191, "mean": 40.0}
    walk = {"emp": [0.5] * k_max, "m2": [0.4] * k_max,
            "m3": [0.45] * k_max, "m4": [0.5] * k_max,
            "k_use": k_max, "rows": [row, row2]}
    spec = {"chain": {"autocorr": [1.0, -0.5, 0.25], "mixing": 21,
                      "pi_odd": 1.0 / 3.0},
            "ladder": {"emp": [1.0, -0.55, 0.24],
                       "law": [1.0, -0.5, 0.25]},
            "rows": [row, row2], "k_max": k_max}
    return [{"name": "class_walk_validation", "data": dict(walk)},
            {"name": "class_walk_population", "data": dict(walk)},
            {"name": "residue_spectrum", "data": spec}]


class TestCharts(unittest.TestCase):
    def setUp(self):
        try:
            charts._plt()
        except charts.ChartsUnavailable:
            self.skipTest("matplotlib not available")

    def test_new_figures(self):
        with tempfile.TemporaryDirectory() as td:
            written = charts.generate_all(None, _fake_results(), td)
            names = {os.path.basename(p) for p in written}
            self.assertIn("class_walk_validation.png", names)
            self.assertIn("class_walk_population.png", names)
            self.assertIn("residue_autocorr.png", names)
            self.assertIn("residue_up_profile.png", names)
            for p in written:
                self.assertGreater(os.path.getsize(p), 0)

    def test_missing_data_skips(self):
        with tempfile.TemporaryDirectory() as td:
            written = charts.generate_all(
                None, [{"name": "residue_spectrum", "data": {}}], td)
        self.assertEqual(written, [])


if __name__ == "__main__":
    unittest.main()
