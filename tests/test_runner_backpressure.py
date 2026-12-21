"""The parallel runner must not let finished chunks pile up in memory."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from collatzlab.runner import _bounded_imap  # noqa: E402


class _Done:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


class _FakePool:
    """Runs tasks at submission and records how many results are waiting."""

    def __init__(self):
        self.outstanding = 0
        self.max_outstanding = 0

    def apply_async(self, func, args):
        self.outstanding += 1
        self.max_outstanding = max(self.max_outstanding, self.outstanding)
        pool = self

        class _R(_Done):
            def get(self_inner):
                pool.outstanding -= 1
                return self_inner.value
        return _R(func(*args))


class TestBoundedImap(unittest.TestCase):
    def test_results_in_order(self):
        pool = _FakePool()
        self.assertEqual(list(_bounded_imap(pool, lambda x: x * x, range(10), 3)),
                         [x * x for x in range(10)])

    def test_never_more_than_window_waiting(self):
        pool = _FakePool()
        for _ in _bounded_imap(pool, lambda x: x, range(100), 4):
            pass
        self.assertLessEqual(pool.max_outstanding, 4)

    def test_slow_consumer_does_not_grow_backlog(self):
        pool = _FakePool()
        gen = _bounded_imap(pool, lambda x: x, range(1000), 2)
        next(gen)
        self.assertLessEqual(pool.outstanding, 2)

    def test_empty(self):
        self.assertEqual(list(_bounded_imap(_FakePool(), lambda x: x, [], 3)), [])


if __name__ == "__main__":
    unittest.main()
