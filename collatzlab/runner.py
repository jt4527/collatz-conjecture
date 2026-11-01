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
            steps = res.steps if res.resolved else None
            if not res.resolved:
                guard_hits += 1
            writer.add_sequence(
                (res.start, steps, res.peak, res.peak_index,
                 res.odd_steps, res.glide, None if res.resolved else 1)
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


# --------------------------------------------------------------------------
# Parallel scanning: worker processes compute chunks, one writer feeds SQLite
# --------------------------------------------------------------------------

_WORKER_ENGINE = None


def _compute_chunk(task):
    """Top-level worker: compute one chunk of starting numbers.

    Returns sequence rows (start, steps, peak, peak_index, odd_steps, glide,
    guard_hit). Each worker keeps one warm tail cache across its chunks.
    """
    global _WORKER_ENGINE
    lo, hi, cache_bound, max_steps = task
    if (_WORKER_ENGINE is None
            or _WORKER_ENGINE.cache_bound != cache_bound
            or _WORKER_ENGINE.max_steps != max_steps):
        _WORKER_ENGINE = CollatzEngine(cache_bound=cache_bound,
                                       max_steps=max_steps)
    engine = _WORKER_ENGINE
    rows = []
    guard = 0
    for n in range(lo, hi + 1):
        res = engine.compute(n)
        if res.resolved:
            steps = res.steps
        else:
            steps = None
            guard += 1
        rows.append((res.start, steps, res.peak, res.peak_index,
                     res.odd_steps, res.glide, None if res.resolved else 1))
    return rows, guard


def run_range_parallel(conn, start: int, end: int, *,
                       workers: int = 4,
                       chunk_size: int = 250_000,
                       batch_size: int = 250_000,
                       max_steps: Optional[int] = None,
                       cache_bound: int = 1 << 22,
                       progress: bool = True) -> dict:
    """Parallel variant of :func:`run_range`.

    The range is split into chunks that worker processes compute in
    parallel; a single writer process commits each chunk (plus the resume
    marker) in one transaction, so results are identical to the serial run
    and an interruption can never leave the log and resume point out of
    sync. Chunk boundaries are the resume granularity.
    """
    import multiprocessing as mp

    if start < 1 or end < start:
        raise ValueError("invalid range")
    workers = max(1, workers)
    chunks = []
    lo = start
    while lo <= end:
        hi = min(end, lo + chunk_size - 1)
        chunks.append((lo, hi))
        lo = hi + 1

    writer = BatchWriter(conn, batch_size=batch_size)
    t0 = time.time()
    processed = 0
    guard_hits = 0
    interrupted = False
    next_number = start
    # The 'fork' context avoids re-importing __main__ in workers, so the
    # scanner works from the CLI, scripts, and even interactive sessions.
    try:
        ctx = mp.get_context("fork")
    except ValueError:  # pragma: no cover - platform without fork
        ctx = mp.get_context()
    pool = ctx.Pool(processes=workers)
    try:
        tasks = ((lo, hi, cache_bound, max_steps) for lo, hi in chunks)
        for (lo, hi), (rows, guard) in zip(chunks, pool.imap(_compute_chunk,
                                                            tasks)):
            for row in rows:
                writer.add_sequence(row)
            guard_hits += guard
            processed += hi - lo + 1
            next_number = hi + 1
            writer.flush(next_number=next_number)
            if progress:
                _progress(hi, start, end, t0, processed)
    except KeyboardInterrupt:
        interrupted = True
        writer.flush(next_number=next_number)
        if progress:
            print(f"\n  interrupted - state saved at {next_number:,}; "
                  f"resume with: collatzlab resume --end {end}", file=sys.stderr)
    finally:
        pool.terminate()
        pool.join()

    elapsed = time.time() - t0
    return {
        "start": start,
        "end": end,
        "processed": processed,
        "guard_exceeded": guard_hits,
        "elapsed": elapsed,
        "rate": processed / elapsed if elapsed > 0 else 0.0,
        "next_number": next_number if interrupted else end + 1,
        "interrupted": interrupted,
    }
