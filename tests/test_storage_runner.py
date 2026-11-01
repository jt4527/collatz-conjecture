"""Storage and runner tests."""
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from collatzlab.runner import run_range  # noqa: E402
from collatzlab.storage import (BatchWriter, compact_sequences, get_meta,  # noqa: E402
                                needs_migration, open_db, open_db_read,
                                schema_checksum, set_meta)


class TestStorage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="collatzlab-test-")
        self.db = os.path.join(self.tmp, "t.db")

    def test_schema_and_meta(self):
        conn = open_db(self.db)
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue({"meta", "sequences", "visits"} <= tables)
        self.assertIsNone(get_meta(conn, "next_number"))
        set_meta(conn, "next_number", 42)
        set_meta(conn, "next_number", 43)
        self.assertEqual(get_meta(conn, "next_number"), "43")

    def test_read_only_open(self):
        conn = open_db(self.db)
        conn.close()
        ro = open_db_read(self.db)
        self.assertEqual(
            ro.execute("SELECT COUNT(*) FROM sequences").fetchone()[0], 0)
        with self.assertRaises(sqlite3.OperationalError):
            open_db_read(os.path.join(self.tmp, "missing.db"))

    def test_compact_migration_is_lossless(self):
        # build a pre-compact (even_steps/status) database by hand
        path = os.path.join(self.tmp, "old.db")
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE sequences (
                start INTEGER PRIMARY KEY, steps INTEGER,
                peak INTEGER NOT NULL, peak_index INTEGER, odd_steps INTEGER,
                even_steps INTEGER, glide INTEGER,
                status TEXT NOT NULL DEFAULT 'resolved');
            CREATE INDEX idx_sequences_steps ON sequences (steps);
        """)
        rows = [(1, 0, 1, 0, 0, 0, 0, "resolved"),
                (2, 1, 2, 0, 0, 1, 1, "resolved"),
                (3, 7, 16, 3, 2, 5, 6, "resolved"),
                (27, 111, 9232, 77, 41, 70, 96, "resolved"),
                (5, None, 99, None, None, None, None, "guard_exceeded")]
        conn.executemany("INSERT INTO sequences VALUES (?,?,?,?,?,?,?,?)", rows)
        conn.execute("INSERT INTO meta VALUES ('next_number', '28')")
        conn.commit()

        self.assertTrue(needs_migration(conn))
        before = schema_checksum(conn)
        compact_sequences(conn)
        self.assertFalse(needs_migration(conn))
        self.assertEqual(before, schema_checksum(conn))

        row = conn.execute("SELECT * FROM sequences WHERE start = 27").fetchone()
        self.assertEqual(row["steps"], 111)
        self.assertEqual(row["peak"], 9232)
        self.assertEqual(row["peak_index"], 77)
        self.assertEqual(row["odd_steps"], 41)
        self.assertEqual(row["glide"], 96)
        self.assertIsNone(row["guard_hit"])
        g = conn.execute(
            "SELECT guard_hit FROM sequences WHERE start = 5").fetchone()
        self.assertEqual(g["guard_hit"], 1)
        even = conn.execute(
            "SELECT steps - odd_steps AS e FROM sequences WHERE start = 3"
        ).fetchone()["e"]
        self.assertEqual(even, 5)  # derived value preserved
        self.assertEqual(get_meta(conn, "next_number"), "28")

    def test_batch_writer(self):
        conn = open_db(self.db)
        w = BatchWriter(conn, batch_size=3)
        for i in range(1, 8):
            w.add_sequence((i, i, i, 0, 0, i, None))
            if w.full():
                w.flush(next_number=i + 1)
        w.flush(next_number=8)
        n = conn.execute("SELECT COUNT(*) FROM sequences").fetchone()[0]
        self.assertEqual(n, 7)
        self.assertEqual(get_meta(conn, "next_number"), "8")


class TestRunner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="collatzlab-test-")
        self.db = os.path.join(self.tmp, "t.db")

    def test_run_range(self):
        conn = open_db(self.db)
        s = run_range(conn, 1, 500, progress=False, batch_size=100)
        self.assertEqual(s["processed"], 500)
        self.assertFalse(s["interrupted"])
        row = conn.execute("SELECT * FROM sequences WHERE start = 27").fetchone()
        self.assertEqual(row["steps"], 111)
        self.assertEqual(row["peak"], 9232)
        self.assertIsNone(row["guard_hit"])
        self.assertEqual(get_meta(conn, "next_number"), "501")

    def test_trajectory_logging(self):
        conn = open_db(self.db)
        run_range(conn, 1, 5, log_trajectories=True, progress=False)
        rows = conn.execute(
            "SELECT step, value FROM visits WHERE start = 3 ORDER BY step"
        ).fetchall()
        self.assertEqual([r["value"] for r in rows], [3, 10, 5, 16, 8, 4, 2, 1])
        # exactly one visits row per (start, step)
        total = conn.execute("SELECT COUNT(*) FROM visits").fetchone()[0]
        distinct = conn.execute(
            "SELECT COUNT(*) FROM (SELECT DISTINCT start, step FROM visits)"
        ).fetchone()[0]
        self.assertEqual(total, distinct)

    def test_reimport_is_idempotent(self):
        conn = open_db(self.db)
        run_range(conn, 1, 50, progress=False)
        run_range(conn, 1, 50, progress=False)  # re-run overwrites rows
        n = conn.execute("SELECT COUNT(*) FROM sequences").fetchone()[0]
        self.assertEqual(n, 50)

    def test_guard_exceeded_logged(self):
        conn = open_db(self.db)
        run_range(conn, 25, 30, max_steps=5, progress=False)
        rows = conn.execute(
            "SELECT start, steps, guard_hit FROM sequences WHERE start = 27"
        ).fetchall()
        self.assertEqual(rows[0]["guard_hit"], 1)
        self.assertIsNone(rows[0]["steps"])


if __name__ == "__main__":
    unittest.main()
