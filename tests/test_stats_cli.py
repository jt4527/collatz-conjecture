"""Statistics and CLI smoke tests."""
import contextlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from collatzlab import cli  # noqa: E402
from collatzlab import stats as S  # noqa: E402
from collatzlab.engine import CollatzEngine  # noqa: E402
from collatzlab.runner import run_range  # noqa: E402
from collatzlab.storage import open_db  # noqa: E402


class StatsFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="collatzlab-test-")
        self.db = os.path.join(self.tmp, "t.db")
        conn = open_db(self.db)
        run_range(conn, 1, 300, progress=False)
        self.conn = conn


class TestStats(StatsFixture):
    def test_overview(self):
        r = S.overview(self.conn)
        self.assertEqual(r["data"]["n"], 300)
        self.assertEqual(r["data"]["resolved"], 300)
        self.assertEqual(r["data"]["guard_hits"], 0)
        self.assertEqual(r["data"]["max_steps"], 127)  # n = 231/235 in 1..300
        self.assertIn("300", r["markdown"])

    def test_records(self):
        r = S.record_setters(self.conn, top=5)
        champs = r["data"]["stopping_time"]
        starts = [c[0] for c in champs]
        self.assertEqual(starts[0], 1)
        self.assertIn(27, starts)
        steps = [c[1] for c in champs]
        self.assertEqual(steps, sorted(set(steps)))  # strictly increasing
        self.assertTrue(r["data"]["peak"])

    def test_distribution(self):
        r = S.distribution(self.conn)
        self.assertEqual(sum(r["data"]["hist_counts"]), 300)
        self.assertTrue(all(c > 0 for c in r["data"]["hist_counts"]))

    def test_parity(self):
        r = S.parity_summary(self.conn)
        d = r["data"]
        self.assertGreater(d["odd_total"], 0)
        self.assertGreater(d["even_total"], d["odd_total"])  # evens dominate
        self.assertLess(d["odd_fraction"], 0.5)

    def test_residue(self):
        r = S.residue_classes(self.conn, moduli=(4, 16))
        moduli = {m["modulus"] for m in r["data"]["moduli"]}
        self.assertEqual(moduli, {4, 16})
        for m in r["data"]["moduli"]:
            self.assertEqual(len(m["classes"]), m["modulus"])

    def test_benford(self):
        r = S.benford_law(self.conn)
        obs = r["data"]["observed"]
        self.assertAlmostEqual(sum(obs), 1.0, places=6)
        self.assertEqual(len(obs), 9)
        self.assertGreaterEqual(r["data"]["mad"], 0)

    def test_regression(self):
        r = S.log_regression(self.conn)
        self.assertGreater(r["data"]["slope"], 0)
        self.assertGreaterEqual(r["data"]["r2"], 0)

    def test_terras(self):
        engine = CollatzEngine()
        starts = S.sample_starts(self.conn, 100, seed=1)
        r = S.terras_profile(engine, starts, k_max=50)
        fr = r["data"]["fractions"]
        self.assertEqual(len(fr), 50)
        for a, b in zip(fr, fr[1:]):
            self.assertGreaterEqual(a, b)  # tail must be non-increasing
        # glide > 1 only for odd starts (evens halve below start at step 1)
        self.assertGreaterEqual(fr[0], 0.3)
        self.assertLessEqual(fr[0], 0.7)

    def test_syracuse(self):
        engine = CollatzEngine()
        starts = S.sample_starts(self.conn, 100, seed=1)
        r = S.syracuse_drift(engine, starts, max_odd_steps=30)
        self.assertLess(r["data"]["geo_mean"], 1.0)  # downward drift
        self.assertGreater(r["data"]["odd_total"], 0)
        self.assertTrue(all(k >= 1 for k in r["data"]["k_counts"]))


class TestCLI(StatsFixture):
    def _run(self, argv):
        with contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(argv)
        return code, out.getvalue()

    def test_run_and_status(self):
        db = os.path.join(self.tmp, "cli.db")
        code, out = self._run(["run", "--db", db, "--start", "1",
                               "--end", "200", "--quiet"])
        self.assertEqual(code, 0)
        code, out = self._run(["status", "--db", db])
        self.assertEqual(code, 0)
        self.assertIn("200", out)

    def test_trajectory(self):
        code, out = self._run(["trajectory", "27", "--db", self.db])
        self.assertEqual(code, 0)
        self.assertIn("9,232", out)
        self.assertIn("111", out)

    def test_stats_and_report(self):
        db = self.db
        code, out = self._run(["stats", "--db", db,
                               "--sections", "overview,terras"])
        self.assertEqual(code, 0)
        self.assertIn("Overview", out)
        report_path = os.path.join(self.tmp, "report.md")
        code, out = self._run(["report", "--db", db, "--no-charts",
                               "--output", report_path])
        self.assertEqual(code, 0)
        with open(report_path) as fh:
            text = fh.read()
        self.assertIn("# Collatz (3n+1) analysis report", text)
        self.assertIn("Terras statistics", text)

    def test_new_sections_dispatch(self):
        import collatzlab.stats as statsmod
        from collatzlab.experiments import class_walk_population as cwp
        # exercise the hybrid dispatch with a cheap mod/k_max (the default
        # mod=256 DP costs minutes regardless of DB size)
        orig = statsmod.HYBRID_SECTIONS["class_walk_population"]
        statsmod.HYBRID_SECTIONS["class_walk_population"] = \
            lambda conn: cwp(conn, mod=16, k_max=30)
        try:
            code, out = self._run(["stats", "--db", self.db,
                                   "--sections",
                                   "class_walk_population,"
                                   "residue_spectrum"])
            self.assertEqual(code, 0)
            self.assertIn("Population walk validation", out)
            self.assertIn("Residue automaton spectrum", out)
            # 'all' can be combined with extra opt-in names
            code, out = self._run(["stats", "--db", self.db,
                                   "--sections",
                                   "all,class_walk_population"])
            self.assertEqual(code, 0)
            self.assertIn("Overview", out)
            self.assertIn("Population walk validation", out)
        finally:
            statsmod.HYBRID_SECTIONS["class_walk_population"] = orig
        # and 'all' never triggers the full-table scan
        code, out = self._run(["stats", "--db", self.db,
                               "--sections", "all"])
        self.assertEqual(code, 0)
        self.assertNotIn("Population walk validation", out)

    def test_import_export_roundtrip(self):
        src = os.path.join(self.tmp, "a.csv")
        dst_db = os.path.join(self.tmp, "b.db")
        self._run(["export-csv", "--db", self.db, src])
        code, out = self._run(["import-csv", src, "--db", dst_db,
                               "--batch-size", "50"])
        self.assertEqual(code, 0)
        conn = open_db(dst_db)
        n = conn.execute("SELECT COUNT(*) FROM sequences").fetchone()[0]
        self.assertEqual(n, 300)
        row = conn.execute(
            "SELECT steps, peak FROM sequences WHERE start = 27").fetchone()
        self.assertEqual((row["steps"], row["peak"]), (111, 9232))

    def test_bench(self):
        code, out = self._run(["bench", "--start", "1", "--end", "5000"])
        self.assertEqual(code, 0)
        self.assertIn("numbers/s", out)


if __name__ == "__main__":
    unittest.main()
