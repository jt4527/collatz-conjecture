"""Tests for the map_comparison and cycle_basins report sections."""
import math
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from collatzlab.engine import CollatzEngine  # noqa: E402
from collatzlab.experiments import cycle_basins, map_comparison  # noqa: E402
from collatzlab.maps import MINUS  # noqa: E402
from collatzlab.runner import run_range  # noqa: E402
from collatzlab.storage import open_db  # noqa: E402
import collatzlab.stats as statsmod  # noqa: E402

KEYS = ("sample", "mae_m2", "mae_m3", "mae_m4", "mae_m3_class",
        "mae_m4_class")


class TestMapComparison(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="collatzlab-cmp-")

    def test_map_comparison_shape(self):
        r = map_comparison(CollatzEngine(), list(range(2, 3001)), mod=16,
                           k_max=40)
        maps = r["data"]["maps"]
        self.assertEqual(set(maps), {"3n+1", "3n-1"})
        for name in maps:
            for k in KEYS:
                v = maps[name][k]
                self.assertTrue(math.isfinite(v) and v >= 0, (name, k, v))
            self.assertIn(name, r["markdown"])
        self.assertIn("map_comparison", statsmod.OPT_IN_SAMPLED)

    def test_cycle_basins_counts(self):
        conn = open_db(os.path.join(self.tmp, "m.db"), amap=MINUS)
        run_range(conn, 1, 3000, amap=MINUS, progress=False)
        d = cycle_basins(conn)["data"]
        self.assertEqual(d["total"], 3000)
        e = CollatzEngine(amap=MINUS)
        expect = {}
        for n in range(1, 3001):
            c = e.compute(n).cycle
            expect[c] = expect.get(c, 0) + 1
        self.assertEqual(d["by_cycle"], expect)
        self.assertEqual(sum(sum(v.values()) for v in d["by_class"].values()),
                         3000)
        self.assertEqual(len(d["by_class"]), 256)
        self.assertEqual(sum(sum(v.values()) for v in d["by_band"].values()),
                         3000)
        self.assertIn("cycle_basins", statsmod.SECTIONS)

    def test_cycle_basins_standard_db(self):
        conn = open_db(os.path.join(self.tmp, "s.db"))
        run_range(conn, 1, 50, progress=False)
        r = cycle_basins(conn)
        self.assertEqual(r["markdown"], "_Not a non-standard-map database._")
        self.assertEqual(r["data"], {})


if __name__ == "__main__":
    unittest.main()
