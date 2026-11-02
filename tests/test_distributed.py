"""Tests for distributed scanning: plan, merge, gaps."""
import contextlib
import io
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from collatzlab import cli  # noqa: E402
from collatzlab.distributed import (find_gaps, merge_shards,  # noqa: E402
                                    plan_ranges)
from collatzlab.runner import run_range  # noqa: E402
from collatzlab.storage import open_db, schema_checksum  # noqa: E402


class TestPlanRanges(unittest.TestCase):
    def test_partition_is_exact(self):
        ranges = plan_ranges(10, 29, 3)  # 20 numbers -> 7 + 7 + 6
        self.assertEqual(ranges, [(10, 16), (17, 23), (24, 29)])
        self.assertEqual(sum(b - a + 1 for a, b in ranges), 20)
        for (a1, b1), (a2, b2) in zip(ranges, ranges[1:]):
            self.assertEqual(b1 + 1, a2)  # contiguous, no overlap

    def test_more_machines_than_numbers(self):
        ranges = plan_ranges(5, 7, 10)
        self.assertEqual(ranges, [(5, 5), (6, 6), (7, 7)])

    def test_validation(self):
        with self.assertRaises(ValueError):
            plan_ranges(0, 10, 2)
        with self.assertRaises(ValueError):
            plan_ranges(10, 5, 2)


class TestMergeAndGaps(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="collatzlab-test-")

    def _shard(self, name, lo, hi, visits=False):
        path = os.path.join(self.tmp, name)
        conn = open_db(path)
        run_range(conn, lo, hi, log_trajectories=visits, progress=False)
        conn.close()
        return path

    def test_merge_overlapping_shards_matches_serial_reference(self):
        a = self._shard("a.db", 1, 300)
        b = self._shard("b.db", 201, 500)      # overlaps a on 201..300
        master = os.path.join(self.tmp, "master.db")
        report = merge_shards(master, [a, b])
        self.assertEqual(report["shards"][0]["inserted"], 300)
        self.assertEqual(report["shards"][1]["inserted"], 200)
        self.assertEqual(report["shards"][1]["skipped"], 100)

        ref = self._shard("ref.db", 1, 500)    # serial reference
        self.assertEqual(schema_checksum(open_db(master)),
                         schema_checksum(open_db(ref)))

        # re-merging is idempotent
        again = merge_shards(master, [a, b])
        self.assertEqual(sum(s["inserted"] for s in again["shards"]), 0)

    def test_merge_with_visits(self):
        a = self._shard("v.db", 1, 5, visits=True)
        master = os.path.join(self.tmp, "m2.db")
        report = merge_shards(master, [a], include_visits=True)
        self.assertEqual(report["shards"][0]["visits_inserted"], 20)  # 5 trajectories
        conn = open_db(master)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM visits").fetchone()[0], 20)

    def test_gaps_detection_and_filling(self):
        p1 = self._shard("g1.db", 1, 100)
        p2 = self._shard("g2.db", 201, 300)
        master = os.path.join(self.tmp, "gm.db")
        merge_shards(master, [p1, p2])
        self.assertEqual(find_gaps(open_db(master)), [(101, 200)])
        p3 = self._shard("g3.db", 101, 200)
        merge_shards(master, [p3])
        self.assertEqual(find_gaps(open_db(master)), [])

    def test_old_schema_shard_rejected(self):
        path = os.path.join(self.tmp, "old.db")
        conn = sqlite3.connect(path)
        conn.executescript(
            "CREATE TABLE sequences (start INTEGER PRIMARY KEY,"
            " steps INTEGER, peak INTEGER NOT NULL, peak_index INTEGER,"
            " odd_steps INTEGER, even_steps INTEGER, glide INTEGER,"
            " status TEXT NOT NULL DEFAULT 'resolved');"
            "INSERT INTO sequences (start, steps, peak) VALUES (1, 0, 1);")
        conn.close()
        with self.assertRaises(ValueError):
            merge_shards(os.path.join(self.tmp, "m3.db"), [path])


class TestCLIDistributed(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="collatzlab-test-")

    def _run(self, argv):
        with contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(argv)
        return code, out.getvalue()

    def _shard(self, name, lo, hi):
        path = os.path.join(self.tmp, name)
        code, _ = self._run(["run", "--db", path, "--start", str(lo),
                             "--end", str(hi), "--quiet"])
        self.assertEqual(code, 0)
        return path

    def test_plan_output(self):
        code, out = self._run(["plan", "--start", "100", "--end", "299",
                               "--machines", "2"])
        self.assertEqual(code, 0)
        self.assertIn("shard 1/2: 100 - 199", out)
        self.assertIn("shard 2/2: 200 - 299", out)
        self.assertIn("collatzlab merge --into", out)
        code, out = self._run(["plan", "--start", "100", "--end", "299",
                               "--machines", "2", "--machine", "2"])
        self.assertEqual(code, 0)
        self.assertIn("shard 2/2", out)
        self.assertNotIn("shard 1/2", out)

    def test_merge_and_gaps_cli(self):
        a = self._shard("a.db", 1, 100)
        b = self._shard("b.db", 151, 250)
        master = os.path.join(self.tmp, "master.db")
        code, out = self._run(["merge", "--into", master, a, b])
        self.assertEqual(code, 0)
        self.assertIn("new", out)
        code, out = self._run(["gaps", "--db", master])
        self.assertEqual(code, 1)          # gaps found -> exit 1
        self.assertIn("101 - 150", out)
        c = self._shard("c.db", 101, 150)
        self._run(["merge", "--into", master, c])
        code, out = self._run(["gaps", "--db", master])
        self.assertEqual(code, 0)
        self.assertIn("coverage complete", out)


if __name__ == "__main__":
    unittest.main()
