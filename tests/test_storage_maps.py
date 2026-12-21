"""Storage/runner tests for non-standard maps: cycle_starts, map guard."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from collatzlab.engine import CollatzEngine  # noqa: E402
from collatzlab.maps import MINUS, STANDARD  # noqa: E402
from collatzlab.runner import run_range, run_range_parallel  # noqa: E402
from collatzlab.storage import (MapMismatchError, db_map, get_meta,  # noqa: E402
                                open_db, open_db_read)


def _tables(conn):
    return {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}


def _stored_cycles(conn, n_max):
    rows = dict(conn.execute("SELECT start, cycle FROM cycle_starts"))
    return [rows.get(n, 1) for n in range(1, n_max + 1)]


class TestStorageMaps(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="collatzlab-maps-")
        self.db = os.path.join(self.tmp, "t.db")

    def test_minus_db_has_cycle_table_and_meta(self):
        conn = open_db(self.db, amap=MINUS)
        self.assertIn("cycle_starts", _tables(conn))
        self.assertEqual(db_map(conn), "3n-1")

    def test_standard_open_adds_no_table(self):
        conn = open_db(self.db)
        self.assertNotIn("cycle_starts", _tables(conn))
        self.assertIsNone(get_meta(conn, "map"))
        self.assertEqual(db_map(conn), "3n+1")

    def test_mismatch_refused(self):
        conn = open_db(self.db)
        run_range(conn, 1, 10, progress=False)
        conn.close()
        with self.assertRaises(MapMismatchError) as cm:
            open_db(self.db, amap=MINUS)
        self.assertIn("3n+1", str(cm.exception))
        self.assertIn("3n-1", str(cm.exception))
        with self.assertRaises(MapMismatchError):
            open_db_read(self.db, amap=MINUS)
        conn = open_db_read(self.db)
        self.assertNotIn("cycle_starts", _tables(conn))
        self.assertEqual(conn.execute(
            "SELECT COUNT(*) FROM sequences").fetchone()[0], 10)
        conn.close()
        other = os.path.join(self.tmp, "m.db")
        open_db(other, amap=MINUS).close()
        with self.assertRaises(MapMismatchError):
            open_db(other)

    def test_run_range_minus(self):
        conn = open_db(self.db, amap=MINUS)
        summary = run_range(conn, 1, 2000, amap=MINUS, progress=False)
        e = CollatzEngine(amap=MINUS)
        self.assertEqual(_stored_cycles(conn, 2000),
                         [e.compute(n).cycle for n in range(1, 2001)])
        self.assertEqual(sum(summary["cycles"].values()), 2000)
        self.assertEqual(set(summary["cycles"]), {1, 5, 17})
        self.assertEqual(summary["new_cycles"], [])

    def test_parallel_matches_serial_minus(self):
        a = open_db(os.path.join(self.tmp, "a.db"), amap=MINUS)
        b = open_db(os.path.join(self.tmp, "b.db"), amap=MINUS)
        run_range(a, 1, 5000, amap=MINUS, progress=False)
        s = run_range_parallel(b, 1, 5000, workers=2, chunk_size=500,
                               amap=MINUS, progress=False)
        for q in ("SELECT * FROM sequences ORDER BY start",
                  "SELECT * FROM cycle_starts ORDER BY start"):
            self.assertEqual([tuple(r) for r in a.execute(q)],
                             [tuple(r) for r in b.execute(q)])
        self.assertEqual(sum(s["cycles"].values()), 5000)

    def test_standard_run_unchanged(self):
        conn = open_db(self.db)
        run_range(conn, 1, 2000, progress=False)
        e = CollatzEngine()
        expected = []
        for n in range(1, 2001):
            r = e.compute(n)
            expected.append((n, r.steps, r.peak, r.peak_index, r.odd_steps,
                             r.glide, None))
        got = [tuple(r) for r in conn.execute(
            "SELECT start, steps, peak, peak_index, odd_steps, glide, guard_hit"
            " FROM sequences ORDER BY start")]
        self.assertEqual(got, expected)
        self.assertNotIn("cycle_starts", _tables(conn))

    def test_new_cycle_recorded_in_meta(self):
        import json
        conn = open_db(self.db, amap=MINUS)
        e = CollatzEngine(amap=MINUS, cycle_search=1, max_steps=1000)
        summary = run_range(conn, 1, 40, amap=MINUS, engine=e, progress=False)
        self.assertIn((5, 14, 7, 20, 10), summary["new_cycles"])
        found = json.loads(get_meta(conn, "cycles_discovered"))
        self.assertIn([5, 14, 7, 20, 10], found)


if __name__ == "__main__":
    unittest.main()
