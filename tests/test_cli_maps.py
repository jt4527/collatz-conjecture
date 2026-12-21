"""CLI tests for the --map option."""
import contextlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from collatzlab import cli  # noqa: E402


def _run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


class TestCliMaps(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="collatzlab-climap-")
        self.db = os.path.join(self.tmp, "m.db")

    def test_run_and_status_minus(self):
        code, _, _ = _run(["run", "--map", "3n-1", "--start", "1", "--end",
                           "3000", "--db", self.db, "--quiet"])
        self.assertEqual(code, 0)
        code, out, _ = _run(["status", "--map", "3n-1", "--db", self.db])
        self.assertEqual(code, 0)
        self.assertIn("map: 3n-1", out)
        self.assertIn("cycle 5:", out)
        self.assertIn("cycle 17:", out)

    def test_default_db_for_minus(self):
        args = cli.build_parser().parse_args(["run", "--map", "3n-1",
                                              "--end", "10"])
        self.assertEqual(cli._resolve_db(args),
                         "/mnt/data/collatzDatabase/collatz_3n-1.db")

    def test_default_db_standard(self):
        args = cli.build_parser().parse_args(["run", "--end", "10"])
        self.assertEqual(cli._resolve_db(args), "collatz_lab.db")

    def test_mismatch_exit_code(self):
        _run(["run", "--map", "3n-1", "--end", "3000", "--db", self.db,
              "--quiet"])
        code, _, err = _run(["resume", "--end", "4000", "--db", self.db])
        self.assertEqual(code, 2)
        self.assertIn("3n-1", err)

    def test_bad_map_exit_code(self):
        code, _, err = _run(["run", "--map", "3n+2", "--end", "10", "--db",
                             self.db])
        self.assertEqual(code, 2)
        self.assertIn("3n+2", err)
        self.assertFalse(os.path.exists(self.db))

    def test_standard_only_sections_marked_for_minus(self):
        _run(["run", "--map", "3n-1", "--end", "500", "--db", self.db,
              "--quiet"])
        code, out, _ = _run(["stats", "--map", "3n-1", "--db", self.db,
                             "--sections", "cycle_nearmiss,syracuse,"
                             "cycle_basins", "--sample", "200"])
        self.assertEqual(code, 0)
        self.assertEqual(out.count("applies to 3n+1 only"), 2)
        self.assertNotIn("Closest approaches", out)
        self.assertIn("Cycle basins", out)

    def test_trajectory_minus(self):
        code, out, _ = _run(["trajectory", "7", "--map", "3n-1", "--db",
                             self.db])
        self.assertEqual(code, 0)
        self.assertIn("cycle reached: 5", out)


if __name__ == "__main__":
    unittest.main()
