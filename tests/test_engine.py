"""Engine tests: naive reference comparison and known values."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from collatzlab.engine import CollatzEngine, walk  # noqa: E402


def naive(n):
    """Reference implementation - plain, unoptimised, obviously correct."""
    steps = 0
    odd = 0
    peak = n
    peak_index = 0
    glide = 0 if n == 1 else None
    v = n
    while v != 1:
        if v % 2 == 0:
            v //= 2
        else:
            v = 3 * v + 1
            odd += 1
        steps += 1
        if v > peak:
            peak = v
            peak_index = steps
        if glide is None and v < n:
            glide = steps
    return {"start": n, "steps": steps, "peak": peak,
            "peak_index": peak_index, "odd": odd, "even": steps - odd,
            "glide": glide}


class TestEngine(unittest.TestCase):
    def test_known_values(self):
        e = CollatzEngine()
        self.assertEqual(e.compute(1).steps, 0)
        r2 = e.compute(2)
        self.assertEqual((r2.steps, r2.peak, r2.glide), (1, 2, 1))
        r3 = e.compute(3)
        self.assertEqual((r3.steps, r3.peak, r3.odd_steps, r3.even_steps,
                          r3.glide), (7, 16, 2, 5, 6))
        r6 = e.compute(6)
        self.assertEqual((r6.steps, r6.peak), (8, 16))
        r27 = e.compute(27)
        self.assertEqual((r27.steps, r27.peak), (111, 9232))

    def test_matches_reference_various_bounds(self):
        for bound in (2, 4, 1000):
            e = CollatzEngine(cache_bound=bound)
            for n in range(1, 301):
                got = e.compute(n)
                exp = naive(n)
                self.assertEqual(got.steps, exp["steps"], f"steps for {n}")
                self.assertEqual(got.peak, exp["peak"], f"peak for {n}")
                self.assertEqual(got.peak_index, exp["peak_index"], f"pidx {n}")
                self.assertEqual(got.odd_steps, exp["odd"], f"odd for {n}")
                self.assertEqual(got.even_steps, exp["even"], f"even for {n}")
                self.assertEqual(got.glide, exp["glide"], f"glide for {n}")
                self.assertTrue(got.resolved)

    def test_out_of_order_and_large(self):
        e = CollatzEngine(cache_bound=16)
        for n in (12345, 27, 703, 999999, 2 ** 40 + 1, 10 ** 50 + 12345):
            got = e.compute(n)
            exp = naive(n)
            self.assertEqual(got.steps, exp["steps"], n)
            self.assertEqual(got.peak, exp["peak"], n)
            self.assertEqual(got.glide, exp["glide"], n)

    def test_random_large_starts_match_reference(self):
        # seeded so the test is reproducible
        import random
        rng = random.Random(20261101)
        e = CollatzEngine(cache_bound=64)
        starts = [rng.randrange(10 ** 12, 10 ** 15) for _ in range(15)]
        starts += [rng.randrange(2, 10 ** 6) for _ in range(15)]
        for n in starts:
            got = e.compute(n)
            exp = naive(n)
            self.assertEqual(got.steps, exp["steps"], n)
            self.assertEqual(got.peak, exp["peak"], n)
            self.assertEqual(got.peak_index, exp["peak_index"], n)
            self.assertEqual(got.odd_steps, exp["odd"], n)
            self.assertEqual(got.glide, exp["glide"], n)
            self.assertTrue(got.resolved)

    def test_max_steps_guard(self):
        e = CollatzEngine(max_steps=10)
        r = e.compute(27)
        self.assertFalse(r.resolved)
        self.assertEqual(r.steps, 10)
        self.assertEqual(r.peak, max(list(walk(27, max_steps=10))))
        # small numbers still resolve
        self.assertTrue(e.compute(3).resolved)

    def test_walk(self):
        self.assertEqual(list(walk(3)), [3, 10, 5, 16, 8, 4, 2, 1])
        self.assertEqual(list(walk(1)), [1])
        self.assertEqual(len(list(walk(27))), naive(27)["steps"] + 1)
        self.assertEqual(list(walk(6, max_steps=3)), [6, 3, 10, 5])

    def test_invariants(self):
        e = CollatzEngine()
        for n in range(1, 200):
            r = e.compute(n)
            self.assertEqual(r.steps, r.odd_steps + r.even_steps)
            self.assertGreaterEqual(r.peak, n)
            self.assertEqual(list(walk(n))[-1], 1)

    def test_validation(self):
        e = CollatzEngine()
        with self.assertRaises(ValueError):
            e.compute(0)
        with self.assertRaises(ValueError):
            CollatzEngine(cache_bound=1)


if __name__ == "__main__":
    unittest.main()
