"""Tests for collatzlab.maps: map parsing and cycle discovery."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from collatzlab.maps import (  # noqa: E402
    MINUS, STANDARD, AffineMap, cycle_from, default_db, find_cycles, parse_map,
)

CYCLE_17 = (17, 50, 25, 74, 37, 110, 55, 164, 82, 41, 122, 61, 182, 91,
            272, 136, 68, 34)


class TestMaps(unittest.TestCase):
    def test_parse_roundtrip(self):
        self.assertEqual(parse_map("3n+1"), STANDARD)
        self.assertEqual(parse_map(" 3n - 1 "), MINUS)
        self.assertEqual(parse_map("5n+1").name, "5n+1")
        self.assertEqual(parse_map("n+1"), AffineMap(1, 1))
        self.assertEqual(STANDARD.name, "3n+1")
        self.assertEqual(MINUS.name, "3n-1")

    def test_parse_rejects(self):
        for bad in ("3n+2", "4n+1", "3n", "abc", "0n+1", "-3n+1"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    parse_map(bad)

    def test_parse_rejects_maps_leaving_positive_integers(self):
        for bad in ("n-1", "n-3", "3n-5", "3n-3"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    parse_map(bad)
        self.assertEqual(parse_map("5n-3"), AffineMap(5, -3))

    def test_step(self):
        self.assertEqual(MINUS.step(7), 20)
        self.assertEqual(MINUS.step(20), 10)
        self.assertEqual(STANDARD.step(7), 22)

    def test_cycles_standard(self):
        self.assertEqual(find_cycles(STANDARD), [(1, 4, 2)])

    def test_cycles_minus(self):
        self.assertEqual(find_cycles(MINUS),
                         [(1, 2), (5, 14, 7, 20, 10), CYCLE_17])

    def test_cycle_from(self):
        self.assertEqual(cycle_from(MINUS, 7, 1000), (5, 14, 7, 20, 10))
        self.assertEqual(cycle_from(STANDARD, 27, 1000), (1, 4, 2))
        self.assertIsNone(cycle_from(STANDARD, 27, 10))

    def test_default_db(self):
        self.assertEqual(default_db(STANDARD), "collatz_lab.db")
        self.assertEqual(default_db(MINUS),
                         "/mnt/data/collatzDatabase/collatz_3n-1.db")


if __name__ == "__main__":
    unittest.main()
