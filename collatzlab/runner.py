"""Range runner: computes trajectories and writes the logs, resumably."""
from __future__ import annotations

import sys
import time
from typing import Optional

from .engine import CollatzEngine, walk
from .storage import BatchWriter


def _fmt_eta(seconds: float) -> str:
    seconds = max(0, int(seconds))
    h, r = divmod(seconds, 3600)
    m, s = divmod(r, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def _progress(done_upto: int, start: int, end: int, t0: float, processed: int,
               final: bool = False) -> None:
    elapsed = time.time() - t0
    rate = processed / elapsed if elapsed > 0 else 0.0
    remaining = end - done_upto
    eta = remaining / rate if rate > 0 else 0.0
    pct = 100.0 * (done_upto - start + 1) / max(1, end - start + 1)
    line = (f"\r  {done_upto:,} / {end:,} ({pct:5.1f}%)  "
            f"{rate:,.0f} numbers/s  eta {_fmt_eta(eta)}   ")
    endc = "\n" if final else ""
    print(line, end=endc, file=sys.stderr, flush=True)


def run_range(conn, start: int, end: int, *,
              log_trajectories: bool = False,
              batch_size: int = 100_000,
              max_steps: Optional[int] = None,
              cache_bound: int = 1 << 22,
              progress: bool = True,
              engine: Optional[CollatzEngine] = None) -> dict:
    """Run Collatz for every starting number in [start, end] (inclusive).

    Writes one ``sequences`` row per starting number, and - when
    ``log_trajectories`` is set - one ``visits`` row per value visited in
    every trajectory. Interrupt-safe: on Ctrl+C the buffered rows are
    committed and ``meta.next_number`` points at the first unprocessed number.
    Returns a summary dict.
    """
    if start < 1:
        raise ValueError("start must be >= 1")
    if end < start:
        raise ValueError("end must be >= start")
    if engine is None:
        engine = CollatzEngine(cache_bound=cache_bound, max_steps=max_steps)

    writer = BatchWriter(conn, batch_size=batch_size)
    t0 = time.time()
    n = start
    processed = 0
    guard_hits = 0
    interrupted = False

    try:
        while n <= end:
            res = engine.compute(n)
            if res.resolved:
                status = "resolved"
                steps = res.steps
            else:
                status = "guard_exceeded"
                steps = None
                guard_hits += 1
            writer.add_sequence(
                (res.start, steps, res.peak, res.peak_index,
                 res.odd_steps, res.even_steps, res.glide, status)
            )
            if log_trajectories:
                for step, value in enumerate(walk(n)):
                    writer.add_visit(n, step, value)
            n += 1
            processed += 1
            if writer.full():
                writer.flush(next_number=n)
                if progress:
                    _progress(n - 1, start, end, t0, processed)
        writer.flush(next_number=end + 1)
        if progress:
            _progress(end, start, end, t0, processed, final=True)
    except KeyboardInterrupt:
        writer.flush(next_number=n)
        interrupted = True
        if progress:
            print(f"\n  interrupted - state saved at {n:,}; "
                  f"resume with: collatzlab resume --end {end}", file=sys.stderr)

    elapsed = time.time() - t0
    return {
        "start": start,
        "end": end,
        "processed": processed,
        "guard_exceeded": guard_hits,
        "elapsed": elapsed,
        "rate": processed / elapsed if elapsed > 0 else 0.0,
        "next_number": n if interrupted else end + 1,
        "interrupted": interrupted,
    }
