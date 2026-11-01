"""Tests for the four 'future work' features.

delay records by digit length, rolling dashboard, streaming trajectory
export, and parallel scanning.
"""
import contextlib
import gzip
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from collatzlab import cli  # noqa: E402
from collatzlab import export as exportmod  # noqa: E402
from collatzlab import stats as S  # noqa: E402
from collatzlab.dashboard import RollingCounters, run_dashboard  # noqa: E402
from collatzlab.engine import walk  # noqa: E402
from collatzlab.runner import run_range, run_range_parallel  # noqa: E402
from collatzlab.storage import get_meta, open_db, open_db_read  # noqa: E402


class TestDelayRecords(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="collatzlab-test-")
        self.db = os.path.join(self.tmp, "t.db")
        conn = open_db(self.db)
        run_range(conn, 1, 300, progress=False)
        self.conn = conn

    def test_champions_per_class(self):
        r = S.delay_records(self.conn, per_class=2)
        classes = r["data"]["classes"]
        self.assertEqual(sorted(int(k) for k in classes), [1, 2, 3])
        one = classes[1] if 1 in classes else classes["1"]
        two = classes[2] if 2 in classes else classes["2"]
        three = classes[3] if 3 in classes else classes["3"]
        # hardest 1-digit: 9 (19 steps); 2-digit: 97 (118 steps)
        self.assertEqual(one[0][0], 9)
        self.assertEqual(one[0][1], 19)
        self.assertEqual(two[0][0], 97)
        self.assertEqual(two[0][1], 118)
        # hardest in 100..300: 231/235 tie at 127 steps, winner by start
        self.assertIn(three[0][0], (231, 235))
        self.assertEqual(three[0][1], 127)
        self.assertEqual(len(three), 2)  # per_class=2

    def test_markdown_mentions_champions(self):
        r = S.delay_records(self.conn, per_class=1)
        self.assertIn("97", r["markdown"])
        self.assertIn("hardest", r["markdown"])


class TestDashboard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="collatzlab-test-")
        self.db = os.path.join(self.tmp, "t.db")

    def test_rolling_counters_delta(self):
        conn = open_db(self.db)
        run_range(conn, 1, 200, progress=False)
        c = RollingCounters(conn)
        s1 = c.tick()
        self.assertEqual(s1["count"], 200)
        self.assertEqual(s1["frontier"], 200)
        run_range(conn, 201, 300, progress=False)
        s2 = c.tick()
        self.assertEqual(s2["count"], 300)       # exact cumulative
        self.assertEqual(s2["frontier"], 300)
        self.assertGreater(s2["mean_steps"], 0)
        self.assertIsNotNone(s2["champion"])     # 231 -> 127 in 1..300
        self.assertEqual(s2["champion"][0], 231)
        self.assertGreaterEqual(s2["rate"], 0)
        self.assertEqual(s2["guard_hits"], 0)

    def test_dashboard_once_mode(self):
        conn = open_db(self.db)
        run_range(conn, 1, 100, progress=False)
        ro = open_db_read(self.db)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            run_dashboard(ro, once=True, db_path=self.db)
        out = buf.getvalue()
        self.assertIn("frontier", out)
        self.assertIn("100", out)
        self.assertIn("rows logged", out)
class TestExport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="collatzlab-test-")

    def test_csv_gzip_roundtrip(self):
        path = os.path.join(self.tmp, "traj.csv.gz")
        info = exportmod.export_trajectories(path, 1, 10, batch_rows=7)
        expected = sum(len(list(walk(n))) for n in range(1, 11))
        self.assertEqual(info["rows"], expected)
        with gzip.open(path, "rt", newline="") as fh:
            import csv as _csv
            rows = list(_csv.reader(fh))[1:]
        traj3 = [int(v) for s, st, v in rows if int(s) == 3]
        self.assertEqual(traj3, [3, 10, 5, 16, 8, 4, 2, 1])

    def test_parquet_export_if_available(self):
        try:
            import pyarrow.parquet  # noqa: F401
        except ImportError:
            self.skipTest("pyarrow not installed in this interpreter")
        path = os.path.join(self.tmp, "traj.parquet")
        info = exportmod.export_trajectories(path, 1, 10, batch_rows=7)
        import pyarrow.parquet as pq
        table = pq.read_table(path)
        self.assertEqual(table.num_rows, info["rows"])
        self.assertEqual(table.column_names, ["start", "step", "value"])

    def test_from_visits(self):
        db = os.path.join(self.tmp, "v.db")
        conn = open_db(db)
        run_range(conn, 1, 5, log_trajectories=True, progress=False)
        path = os.path.join(self.tmp, "visits.csv.gz")
        info = exportmod.export_trajectories(
            path, 1, 5, from_visits=True, conn=conn)
        expected = sum(len(list(walk(n))) for n in range(1, 6))
        self.assertEqual(info["rows"], expected)


class TestParallel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="collatzlab-test-")

    def _rows(self, conn):
        return [(r["start"], r["steps"], r["peak"], r["peak_index"],
                 r["odd_steps"], r["glide"], r["guard_hit"])
                for r in conn.execute(
                    "SELECT * FROM sequences ORDER BY start")]

    def test_parallel_matches_serial(self):
        p_db = os.path.join(self.tmp, "p.db")
        s_db = os.path.join(self.tmp, "s.db")
        cp = open_db(p_db)
        cs = open_db(s_db)
        sp = run_range_parallel(cp, 1, 400, workers=2, chunk_size=100,
                                progress=False)
        ss = run_range(cs, 1, 400, progress=False)
        self.assertEqual(sp["processed"], ss["processed"])
        self.assertEqual(self._rows(cp), self._rows(cs))
        self.assertEqual(get_meta(cp, "next_number"), "401")

    def test_parallel_guard_rows(self):
        db = os.path.join(self.tmp, "g.db")
        conn = open_db(db)
        run_range_parallel(conn, 25, 30, workers=2, chunk_size=3,
                           max_steps=5, progress=False)
        row = conn.execute(
            "SELECT guard_hit, steps FROM sequences WHERE start = 27"
        ).fetchone()
        self.assertEqual(row["guard_hit"], 1)
        self.assertIsNone(row["steps"])


class TestCLISmoke(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="collatzlab-test-")
        self.db = os.path.join(self.tmp, "t.db")

    def _run(self, argv):
        with contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(argv)
        return code, out.getvalue()

    def test_dashboard_and_export_commands(self):
        code, _ = self._run(["run", "--db", self.db, "--start", "1",
                             "--end", "100", "--quiet"])
        self.assertEqual(code, 0)
        code, out = self._run(["dashboard", "--db", self.db, "--once",
                               "--target", "1000"])
        self.assertEqual(code, 0)
        self.assertIn("eta", out)
        outp = os.path.join(self.tmp, "t.csv.gz")
        code, out = self._run(["export-trajectories", outp, "--start", "1",
                               "--end", "5"])
        self.assertEqual(code, 0)
        self.assertIn("trajectory rows", out)

    def test_parallel_cli(self):
        db2 = os.path.join(self.tmp, "p.db")
        code, out = self._run(["run", "--db", db2, "--start", "1",
                               "--end", "300", "--workers", "2",
                               "--chunk-size", "75", "--quiet"])
        self.assertEqual(code, 0)
        self.assertIn("300", out)


if __name__ == "__main__":
    unittest.main()
