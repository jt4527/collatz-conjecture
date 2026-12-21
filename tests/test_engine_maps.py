"""Engine tests for non-standard maps (an+b) and the cycle field."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from collatzlab.engine import CollatzEngine, walk  # noqa: E402
from collatzlab.maps import MINUS, STANDARD, cycle_from  # noqa: E402


def naive_map(n, amap):
    """Plain reference: iterate until the minimum of the cycle reached."""
    target = cycle_from(amap, n, 10_000)[0]
    v = n
    steps = odd = peak_index = 0
    peak = n
    glide = 0 if n == 1 else None
    while v != target:
        if v & 1:
            v = amap.a * v + amap.b
            odd += 1
        else:
            v //= 2
        steps += 1
        if v > peak:
            peak, peak_index = v, steps
        if glide is None and v < n:
            glide = steps
    return steps, peak, peak_index, odd, glide, target


class TestEngineMaps(unittest.TestCase):
    def test_standard_unchanged(self):
        e1, e2 = CollatzEngine(), CollatzEngine(amap=STANDARD)
        for n in range(1, 20001):
            r1, r2 = e1.compute(n), e2.compute(n)
            self.assertEqual(r1, r2)
            self.assertEqual(r1.cycle, 1)

    def test_minus_matches_naive(self):
        e = CollatzEngine(amap=MINUS)
        for n in range(1, 20001):
            r = e.compute(n)
            self.assertTrue(r.resolved, n)
            self.assertEqual(
                (r.steps, r.peak, r.peak_index, r.odd_steps, r.glide, r.cycle),
                naive_map(n, MINUS), n)

    def test_minus_known_values(self):
        e = CollatzEngine(amap=MINUS)
        r = e.compute(7)
        self.assertEqual((r.cycle, r.steps, r.glide), (5, 3, 3))
        r = e.compute(5)
        self.assertEqual((r.steps, r.glide, r.resolved, r.cycle),
                         (0, None, True, 5))
        r = e.compute(17)
        self.assertEqual((r.glide, r.cycle, r.resolved), (None, 17, True))
        r = e.compute(1)
        self.assertEqual((r.glide, r.cycle), (0, 1))

    def test_minus_cycle_shares_small(self):
        e = CollatzEngine(amap=MINUS)
        seen = {e.compute(n).cycle for n in range(1, 1001)}
        self.assertEqual(seen, {1, 5, 17})

    def test_discovers_unknown_cycle(self):
        e = CollatzEngine(amap=MINUS, cycle_search=1, max_steps=1000)
        r = e.compute(7)
        self.assertTrue(r.resolved)
        self.assertEqual(r.cycle, 5)
        self.assertEqual(e.new_cycles, [(5, 14, 7, 20, 10)])

    def test_walk_minus(self):
        self.assertEqual(list(walk(7, amap=MINUS)), [7, 20, 10, 5])


if __name__ == "__main__":
    unittest.main()
