"""Audit tool: verify logged rows in a collatzlab database against a naive,
obviously-correct reference implementation.

Usage (from the project root):
    python3 tests/spot_check_random.py --db collatz_lab.db \
        --start 300000000 --end 400000000 --samples 8

Checks total steps, peak, peak index, odd/even mix and glide for each sampled
start. Exits non-zero on any mismatch.
"""
import argparse
import os
import random
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from collatzlab.engine import CollatzEngine  # noqa: E402


def naive(n):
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
    return {"steps": steps, "peak": peak, "peak_index": peak_index,
            "odd": odd, "even": steps - odd, "glide": glide}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", required=True)
    ap.add_argument("--start", type=int, required=True)
    ap.add_argument("--end", type=int, required=True)
    ap.add_argument("--samples", type=int, default=8)
    ap.add_argument("--seed", type=int, default=None)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    conn = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row

    ok = True
    checked = 0
    for _ in range(args.samples):
        n = rng.randrange(args.start, args.end + 1)
        row = conn.execute(
            "SELECT * FROM sequences WHERE start = ?", (n,)).fetchone()
        if row is None:
            print(f"n={n:,}: not logged (skipped)")
            continue
        exp = naive(n)
        # even steps are derivable (steps - odd_steps) and no longer stored;
        # legacy-imported rows also lack peak_index/glide - audit what exists.
        logged = {"steps": row["steps"], "peak": row["peak"],
                  "peak_index": row["peak_index"], "odd": row["odd_steps"],
                  "glide": row["glide"]}
        audited = {k: v for k, v in logged.items() if v is not None}
        skipped = [k for k, v in logged.items() if v is None]
        diffs = {k: (v, exp[k]) for k, v in audited.items() if v != exp[k]}
        match = not diffs
        ok = ok and match
        checked += 1
        note = f" (not logged: {','.join(skipped)})" if skipped else ""
        print("n=%12d: %s%s  %s"
              % (n, "MATCH" if match else "MISMATCH", note,
                 "" if match else f"logged={logged} ref={exp}"))
        if not match:
            break

    print(f"\nchecked {checked} rows -> {'ALL MATCH' if ok else 'FAILURES FOUND'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
