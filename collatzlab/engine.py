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
from typing import Dict, Iterator, List, NamedTuple, Optional, Tuple

from .maps import STANDARD, AffineMap, cycle_from, find_cycles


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
    cycle: int = 1   # smallest member of the cycle reached (0 = unresolved)


def walk(start: int, max_steps: Optional[int] = None,
         amap: AffineMap = STANDARD) -> Iterator[int]:
    """Yield every value visited along the trajectory of ``start``.

    Includes the starting number itself and the final value: 1 for the
    standard map, otherwise the smallest member of the cycle the orbit
    ends in. If ``max_steps`` is given and that value has not been reached
    by then, iteration stops early.
    """
    if start < 1:
        raise ValueError("start must be >= 1")
    if amap == STANDARD:
        target = 1
    else:
        cyc = cycle_from(amap, start, max_steps or 100_000)
        target = cyc[0] if cyc is not None else None
    a, b = amap.a, amap.b
    v = start
    steps = 0
    yield v
    while v != target:
        if v & 1:
            v = a * v + b
        else:
            v >>= 1
        steps += 1
        yield v
        if max_steps is not None and steps >= max_steps and v != target:
            return


class CollatzEngine:
    """Computes :class:`CollatzResult` for starting numbers, with tail caching.

    The cache stores five parallel arrays indexed by value v (v <
    ``cache_bound``): steps-to-cycle, peak, odd-step count, peak index and
    the cycle reached. The ``peak_cache`` array doubles as the "known"
    marker (peaks are always >= 1, so peak_cache[v] == 0 means "not yet
    computed").

    ``amap`` selects the map (default 3n+1). An orbit ends when it reaches
    the smallest member of a known cycle; cycles are found at start-up from
    the starts 1..``cycle_search``, and a cycle met later (an orbit that
    hits the guard while periodic) is discovered, registered in
    ``cycles`` and listed in ``new_cycles``.
    """

    def __init__(self, cache_bound: int = 1 << 22, max_steps: Optional[int] = None,
                 amap: AffineMap = STANDARD, cycle_search: int = 1000):
        if cache_bound < 2:
            raise ValueError("cache_bound must be >= 2")
        if amap != STANDARD and max_steps is None:
            max_steps = 100_000   # an unknown cycle must never loop forever
        self.cache_bound = cache_bound
        self.max_steps = max_steps
        self.amap = amap
        self.cycles: Dict[int, Tuple[int, ...]] = {
            c[0]: c for c in find_cycles(amap, cycle_search, 10_000)}
        self._mins = frozenset(self.cycles)
        self._top = max(self._mins)
        self._ab = (amap.a, amap.b)
        self.new_cycles: List[Tuple[int, ...]] = []
        size = cache_bound + 1
        self.steps_cache = array("I", [0]) * size
        self.peak_cache = array("Q", [0]) * size
        self.odd_cache = array("I", [0]) * size
        self.peakidx_cache = array("I", [0]) * size
        self.cycle_cache = array("Q", [0]) * size
        # Each cycle minimum is trivially known: 0 steps, peak itself.
        for m in self.cycles:
            if m < size:
                self.peak_cache[m] = m
                self.cycle_cache[m] = m
        self.cache_hits = 0
        self.computed = 0

    def _register_cycle(self, cyc: Tuple[int, ...]) -> None:
        self.cycles[cyc[0]] = cyc
        self._mins = frozenset(self.cycles)
        self._top = max(self._mins)
        self.new_cycles.append(cyc)

    def compute(self, start: int) -> CollatzResult:
        """Compute trajectory statistics for ``start``."""
        if start < 1:
            raise ValueError("start must be >= 1")
        mins = self._mins
        if start in mins:
            self.computed += 1
            return CollatzResult(start, 0, start, 0, 0, 0,
                                 0 if start == 1 else None, True, start)

        bound = self.cache_bound
        cs = self.steps_cache
        cp = self.peak_cache
        co = self.odd_cache
        ci = self.peakidx_cache
        cc = self.cycle_cache
        max_steps = self.max_steps
        a, b = self._ab
        top = self._top   # cheap pre-test: most values exceed every minimum

        v = start
        steps = 0
        odd = 0
        peak = start
        peak_index = 0
        glide: Optional[int] = None
        vals = [start]        # every value visited, in order
        odd_prefix = [0]      # odd-step count after i transitions
        tail = None           # composed suffix: (steps, peak, odd, peak_index, cycle)

        while True:
            if v & 1:
                v = a * v + b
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
            if max_steps is not None and steps >= max_steps and v not in mins:
                cyc = cycle_from(self.amap, v, max_steps)
                if cyc is not None and cyc[0] not in self.cycles:
                    self._register_cycle(cyc)
                    return self.compute(start)
                self.computed += 1
                return CollatzResult(
                    start, steps, peak, peak_index, odd, steps - odd, glide,
                    False, 0)

            # Compose with the cached tail when safe. Safety note: the cached
            # suffix of v only determines the glide relative to v, so we may
            # only use it once this trajectory's glide is already settled
            # (which automatically holds whenever v < start).
            if v <= top and v in mins:
                tail = (0, v, 0, 0, v)
            elif v < bound and cp[v] != 0 and (glide is not None or v < start):
                tail = (cs[v], cp[v], co[v], ci[v], cc[v])
                self.cache_hits += 1
            if tail is not None:
                break

        tail_steps, tail_peak, tail_odd, tail_peak_index, cycle = tail
        total_steps = steps + tail_steps
        total_odd = odd + tail_odd
        if tail_peak > peak:
            peak = tail_peak
            peak_index = steps + tail_peak_index

        self._fill_cache(vals, odd_prefix, tail, total_odd)
        self.computed += 1
        return CollatzResult(
            start, total_steps, peak, peak_index, total_odd,
            total_steps - total_odd, glide, True, cycle,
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
        cc = self.cycle_cache
        tail_steps, tail_peak, tail_odd, tail_peak_index, cycle = tail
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
            cc[x] = cycle
            if tail_peak > smax:
                cp[x] = tail_peak
                ci[x] = (w - i) + tail_peak_index
            else:
                cp[x] = smax
                ci[x] = smax_idx - i
