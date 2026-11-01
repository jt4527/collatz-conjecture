"""Core Collatz (3n+1) computation.

The engine computes, for a starting number n, the statistics of its hailstone
trajectory under the standard map:

    n -> n/2      (n even)
    n -> 3n + 1   (n odd)

Conventions used throughout collatzlab:

* ``steps`` is the *total stopping time*: the number of iterations needed to
  reach 1 (so the trajectory of 1 has 0 steps, of 2 has 1 step, of 3 has 7).
* ``peak`` is the largest value visited (including the starting number),
  ``peak_index`` the step at which it first occurs (0 = the start itself).
* ``odd_steps`` counts 3n+1 applications, ``even_steps`` counts halvings;
  always odd_steps + even_steps == steps.
* ``glide`` is the number of steps until a value strictly below the starting
  number first appears (Terras' glide; 0 for n = 1). It is None only when the
  trajectory was cut short by the safety guard.

A safety guard ``max_steps`` turns a potential counterexample (a trajectory
that never reaches 1) into a logged "guard_exceeded" result instead of an
infinite loop.

Performance: a tail cache composes statistics across shared trajectory tails.
When a walk reaches a previously computed value v < cache_bound whose glide
condition is already settled, the stored suffix statistics (steps to 1, peak,
odd count, peak index) are added to the current walk. Scanning consecutive
starting numbers then costs roughly one cache lookup per number after warm-up.
"""
from __future__ import annotations

from array import array
from typing import Iterator, NamedTuple, Optional


class CollatzResult(NamedTuple):
    """Statistics of one hailstone trajectory."""

    start: int
    steps: int
    peak: int
    peak_index: int
    odd_steps: int
    even_steps: int
    glide: Optional[int]
    resolved: bool


def walk(start: int, max_steps: Optional[int] = None) -> Iterator[int]:
    """Yield every value visited along the trajectory of ``start``.

    Includes the starting number itself and the final 1. If ``max_steps`` is
    given and the trajectory has not reached 1 by then, iteration stops early
    (the last yielded value is then not 1).
    """
    if start < 1:
        raise ValueError("start must be >= 1")
    v = start
    steps = 0
    yield v
    while v != 1:
        if v & 1:
            v = 3 * v + 1
        else:
            v >>= 1
        steps += 1
        yield v
        if max_steps is not None and steps >= max_steps and v != 1:
            return
class CollatzEngine:
    """Computes :class:`CollatzResult` for starting numbers, with tail caching.

    The cache stores four parallel arrays indexed by value v (v <
    ``cache_bound``): steps-to-1, peak, odd-step count, and peak index. The
    ``peak_cache`` array doubles as the "known" marker (peaks are always >= 1,
    so peak_cache[v] == 0 means "not yet computed").
    """

    def __init__(self, cache_bound: int = 1 << 22, max_steps: Optional[int] = None):
        if cache_bound < 2:
            raise ValueError("cache_bound must be >= 2")
        self.cache_bound = cache_bound
        self.max_steps = max_steps
        size = cache_bound + 1
        self.steps_cache = array("I", [0]) * size
        self.peak_cache = array("Q", [0]) * size
        self.odd_cache = array("I", [0]) * size
        self.peakidx_cache = array("I", [0]) * size
        # The trajectory of 1 is trivially known: 0 steps, peak 1.
        self.peak_cache[1] = 1
        self.cache_hits = 0
        self.computed = 0

    def compute(self, start: int) -> CollatzResult:
        """Compute trajectory statistics for ``start``."""
        if start < 1:
            raise ValueError("start must be >= 1")
        if start == 1:
            self.computed += 1
            return CollatzResult(1, 0, 1, 0, 0, 0, 0, True)

        bound = self.cache_bound
        cs = self.steps_cache
        cp = self.peak_cache
        co = self.odd_cache
        ci = self.peakidx_cache
        max_steps = self.max_steps

        v = start
        steps = 0
        odd = 0
        peak = start
        peak_index = 0
        glide: Optional[int] = None
        vals = [start]        # every value visited, in order
        odd_prefix = [0]      # odd-step count after i transitions
        tail = None           # composed suffix: (steps, peak, odd, peak_index)

        while True:
            if v & 1:
                v = 3 * v + 1
                odd += 1
            else:
                v >>= 1
            steps += 1
            vals.append(v)
            odd_prefix.append(odd)
            if v > peak:
                peak = v
                peak_index = steps
            if glide is None and v < start:
                glide = steps
            if max_steps is not None and steps >= max_steps and v != 1:
                self.computed += 1
                return CollatzResult(
                    start, steps, peak, peak_index, odd, steps - odd, glide, False
                )

            # Compose with the cached tail when safe. Safety note: the cached
            # suffix of v only determines the glide relative to v, so we may
            # only use it once this trajectory's glide is already settled
            # (which automatically holds whenever v < start).
            if v == 1:
                tail = (0, 1, 0, 0)
            elif v < bound and cp[v] != 0 and (glide is not None or v < start):
                tail = (cs[v], cp[v], co[v], ci[v])
                self.cache_hits += 1
            if tail is not None:
                break

        tail_steps, tail_peak, tail_odd, tail_peak_index = tail
        total_steps = steps + tail_steps
        total_odd = odd + tail_odd
        if tail_peak > peak:
            peak = tail_peak
            peak_index = steps + tail_peak_index

        self._fill_cache(vals, odd_prefix, tail, total_odd)
        self.computed += 1
        return CollatzResult(
            start, total_steps, peak, peak_index, total_odd,
            total_steps - total_odd, glide, True,
        )

    def _fill_cache(self, vals, odd_prefix, tail, total_odd) -> None:
        """Fill cache entries for visited values below the cache bound.

        Walks ``vals`` backwards keeping a running suffix maximum, so each
        entry gets the true statistics of the trajectory starting at that
        value (walked part + composed tail).
        """
        bound = self.cache_bound
        cs = self.steps_cache
        cp = self.peak_cache
        co = self.odd_cache
        ci = self.peakidx_cache
        tail_steps, tail_peak, tail_odd, tail_peak_index = tail
        w = len(vals) - 1  # index of the final walked value
        smax = -1
        smax_idx = 0
        for i in range(w, -1, -1):
            x = vals[i]
            if x > smax:
                smax = x
                smax_idx = i
            if x >= bound or cp[x] != 0:
                continue
            cs[x] = (w - i) + tail_steps
            co[x] = total_odd - odd_prefix[i]
            if tail_peak > smax:
                cp[x] = tail_peak
                ci[x] = (w - i) + tail_peak_index
            else:
                cp[x] = smax
                ci[x] = smax_idx - i
