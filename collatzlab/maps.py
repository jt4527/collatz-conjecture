"""Affine Collatz-type maps n -> a*n + b (n odd), n -> n/2 (n even).

The standard Collatz map is 3n+1. Other maps of the same family - most
usefully 3n-1, which has non-trivial cycles - let the same pipeline be
run as a control. ``a`` must be odd and >= 1 and ``b`` odd, so that a*v+b
is even for odd v (the parity forcing every model relies on).
"""
from __future__ import annotations

import re
from typing import List, NamedTuple, Optional, Tuple

_MAP_RE = re.compile(r"^(\d*)n([+-])(\d+)$")

DEFAULT_DB_DIR = "/mnt/data/collatzDatabase"


class AffineMap(NamedTuple):
    """The map v -> v/2 (v even), v -> a*v + b (v odd)."""

    a: int
    b: int

    @property
    def name(self) -> str:
        coef = "" if self.a == 1 else str(self.a)
        sign = "+" if self.b >= 0 else "-"
        return f"{coef}n{sign}{abs(self.b)}"

    def step(self, v: int) -> int:
        return self.a * v + self.b if v & 1 else v >> 1


STANDARD = AffineMap(3, 1)
MINUS = AffineMap(3, -1)


def parse_map(text: str) -> AffineMap:
    """Parse '3n+1', '3n-1', '5n+1', 'n+1' (whitespace ignored)."""
    s = re.sub(r"\s+", "", str(text))
    m = _MAP_RE.match(s)
    if not m:
        raise ValueError(f"invalid map {text!r}: expected a form like "
                         "'3n+1' or '3n-1'")
    a = int(m.group(1)) if m.group(1) else 1
    b = int(m.group(3)) * (1 if m.group(2) == "+" else -1)
    if a < 1 or a % 2 == 0:
        raise ValueError(f"invalid map {text!r}: the multiplier must be odd "
                         "and at least 1")
    if b % 2 == 0:
        raise ValueError(f"invalid map {text!r}: the constant must be odd "
                         "(so a*n+b is even for odd n)")
    if a + b < 1:
        raise ValueError(f"invalid map {text!r}: it must send positive "
                         "integers to positive integers (a + b >= 1)")
    return AffineMap(a, b)


def _normalise(cycle: List[int]) -> Tuple[int, ...]:
    i = cycle.index(min(cycle))
    return tuple(cycle[i:] + cycle[:i])


def cycle_from(m: AffineMap, v: int, max_steps: int) -> Optional[Tuple[int, ...]]:
    """The cycle the orbit of v ends in (min first), or None if the orbit
    is not seen to be periodic within max_steps (Brent's algorithm)."""
    power = lam = 1
    tortoise = v
    hare = m.step(v)
    steps = 1
    while tortoise != hare:
        if steps >= max_steps:
            return None
        if power == lam:
            tortoise = hare
            power *= 2
            lam = 0
        hare = m.step(hare)
        lam += 1
        steps += 1
    cycle = [tortoise]
    x = m.step(tortoise)
    while x != tortoise:
        cycle.append(x)
        x = m.step(x)
    return _normalise(cycle)


def find_cycles(m: AffineMap, search_to: int = 1000,
                max_steps: int = 100_000) -> List[Tuple[int, ...]]:
    """Every cycle reached from the starts 1..search_to, sorted by minimum."""
    found = {}
    members = set()
    for n in range(1, search_to + 1):
        if n in members:
            continue
        c = cycle_from(m, n, max_steps)
        if c is not None and c[0] not in found:
            found[c[0]] = c
            members.update(c)
    return [found[k] for k in sorted(found)]


def default_db(m: AffineMap) -> str:
    """Default database path for a map (each map has its own database)."""
    if m == STANDARD:
        return "collatz_lab.db"
    return f"{DEFAULT_DB_DIR}/collatz_{m.name}.db"
