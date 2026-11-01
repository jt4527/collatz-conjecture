"""Rolling statistics dashboard for a long-running scan.

Instead of rescanning the whole table on every refresh (prohibitive at
hundreds of millions of rows), the dashboard aggregates only the rows
written since the previous tick - a cheap primary-key range scan - and
maintains exact cumulative counters in memory. Safe to run at any time:
it opens the database read-only and never takes write locks.
"""
from __future__ import annotations

import os
import sys
import time


class RollingCounters:
    """Exact cumulative statistics maintained from delta aggregates."""

    def __init__(self, conn):
        self.conn = conn
        self.count = self.sum_steps = self.sum_odd = 0
        self.sum_peak_index = self.sum_glide = self.guard_hits = 0
        self.max_steps = self.max_peak = 0
        self.champion = None          # (start, steps) overall
        self.peak_holder = None       # (start, peak) overall
        # Seed cumulative counters from everything logged so far (one pass);
        # subsequent ticks only aggregate the delta - cheap at any size.
        row = conn.execute(
            """
            SELECT COALESCE(MAX(start), 0) AS frontier, COUNT(*) AS c,
                   SUM(steps) AS ss, SUM(odd_steps) AS so,
                   SUM(peak_index) AS spi, SUM(glide) AS sg,
                   SUM(guard_hit IS NOT NULL) AS gh,
                   MAX(steps) AS ms, MAX(peak) AS mp
              FROM sequences
            """
        ).fetchone()
        self.seen_to = row["frontier"]
        self.count = row["c"] or 0
        self.sum_steps = row["ss"] or 0
        self.sum_odd = row["so"] or 0
        self.sum_peak_index = row["spi"] or 0
        self.sum_glide = row["sg"] or 0
        self.guard_hits = row["gh"] or 0
        self.max_steps = row["ms"] or 0
        self.max_peak = row["mp"] or 0
        if self.max_steps:
            ch = conn.execute(
                "SELECT start FROM sequences WHERE steps = ? LIMIT 1",
                (self.max_steps,)).fetchone()
            self.champion = (ch["start"], self.max_steps)
        if self.max_peak:
            ph = conn.execute(
                "SELECT start FROM sequences WHERE peak = ? LIMIT 1",
                (self.max_peak,)).fetchone()
            self.peak_holder = (ph["start"], self.max_peak)
        self.t0 = time.time()
        self.last_tick = self.t0
        self.last_count = self.count

    def tick(self) -> dict:
        """Aggregate everything written since the previous tick."""
        row = self.conn.execute(
            """
            SELECT COUNT(*) AS c, COALESCE(MAX(start), ?) AS frontier,
                   SUM(steps) AS ss, SUM(odd_steps) AS so,
                   SUM(peak_index) AS spi, SUM(glide) AS sg,
                   SUM(guard_hit IS NOT NULL) AS gh,
                   MAX(steps) AS ms, MAX(peak) AS mp
              FROM sequences WHERE start > ?
            """,
            (self.seen_to, self.seen_to),
        ).fetchone()
        if row["c"]:
            self.count += row["c"]
            self.sum_steps += row["ss"] or 0
            self.sum_odd += row["so"] or 0
            self.sum_peak_index += row["spi"] or 0
            self.sum_glide += row["sg"] or 0
            self.guard_hits += row["gh"] or 0
            if (row["ms"] or 0) > self.max_steps:
                self.max_steps = row["ms"]
                ch = self.conn.execute(
                    "SELECT start FROM sequences WHERE start > ? AND steps = ?"
                    " LIMIT 1", (self.seen_to, row["ms"])).fetchone()
                self.champion = (ch["start"], row["ms"])
            if (row["mp"] or 0) > self.max_peak:
                self.max_peak = row["mp"]
                ph = self.conn.execute(
                    "SELECT start FROM sequences WHERE start > ? AND peak = ?"
                    " LIMIT 1", (self.seen_to, row["mp"])).fetchone()
                self.peak_holder = (ph["start"], row["mp"])
        self.seen_to = row["frontier"]

        now = time.time()
        dt = now - self.last_tick
        rate = (self.count - self.last_count) / dt if dt > 0 else 0.0
        self.last_tick = now
        self.last_count = self.count
        even = self.sum_steps - self.sum_odd
        return {
            "frontier": self.seen_to,
            "count": self.count,
            "rate": rate,
            "mean_steps": self.sum_steps / self.count if self.count else 0.0,
            "odd_fraction": (self.sum_odd / self.sum_steps
                             if self.sum_steps else 0.0),
            "mean_glide": self.sum_glide / self.count if self.count else 0.0,
            "max_steps": self.max_steps,
            "champion": self.champion,
            "max_peak": self.max_peak,
            "peak_holder": self.peak_holder,
            "guard_hits": self.guard_hits,
            "mean_peak_index": (self.sum_peak_index / self.count
                                if self.count else 0.0),
            "even_total": even,
            "elapsed": now - self.t0,
        }


def _fmt_snapshot(snap, target, db_path) -> str:
    eta = "-"
    if target and snap["rate"] > 0 and snap["frontier"] < target:
        secs = (target - snap["frontier"]) / snap["rate"]
        h, r = divmod(int(secs), 3600)
        eta = f"{h:02d}:{r // 60:02d}:{r % 60:02d}"
    size = os.path.getsize(db_path) / 1e9 if os.path.exists(db_path) else 0.0
    ch = (f"{snap['champion'][0]:,} ({snap['max_steps']:,} steps)"
          if snap["champion"] else "-")
    ph = (f"{snap['peak_holder'][0]:,} ({snap['max_peak']:,})"
          if snap["peak_holder"] else "-")
    pct = (f" {100 * snap['frontier'] / target:.1f}%" if target else "")
    return "\n".join([
        f"collatzlab dashboard   db {db_path} ({size:,.2f} GB)"
        f"   {time.strftime('%H:%M:%S')}",
        f"  frontier        : {snap['frontier']:,}"
        f"{' / ' + format(target, ',') if target else ''}{pct}   eta {eta}",
        f"  rows logged     : {snap['count']:,}   "
        f"({snap['rate']:,.0f} rows/s, up {snap['elapsed'] / 60:.0f} min)",
        f"  mean steps      : {snap['mean_steps']:.2f}   "
        f"mean glide {snap['mean_glide']:.2f}   "
        f"odd fraction {snap['odd_fraction']:.4f}",
        f"  champion        : {ch}",
        f"  highest peak    : {ph}",
        f"  guard-exceeded  : {snap['guard_hits']:,}",
    ])


def run_dashboard(conn, *, target=None, interval=5.0, once=False,
                  db_path="collatz_lab.db", max_ticks=None) -> None:
    """Print the rolling dashboard until interrupted.

    `--once` prints a single snapshot and returns (script-friendly).
    """
    counters = RollingCounters(conn)
    ticks = 0
    try:
        while True:
            snap = counters.tick()
            text = _fmt_snapshot(snap, target, db_path)
            if once:
                print(text)
                return
            print("\x1b[2J\x1b[H" + text, flush=True)
            ticks += 1
            if max_ticks is not None and ticks >= max_ticks:
                return
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\ndashboard stopped.")
