"""Range runner: computes trajectories and writes the logs, resumably."""
from __future__ import annotations

import json
import sys
import time
from typing import Dict, List, Optional, Tuple

from .engine import CollatzEngine, walk
from .maps import STANDARD, AffineMap
from .storage import BatchWriter, get_meta, set_meta


def _record_new_cycles(conn, new_cycles: List[Tuple[int, ...]]) -> None:
    """Append newly discovered cycles to meta.cycles_discovered (JSON)."""
    if not new_cycles:
        return
    known = json.loads(get_meta(conn, "cycles_discovered", "[]"))
    for c in new_cycles:
        if list(c) not in known:
            known.append(list(c))
    set_meta(conn, "cycles_discovered", json.dumps(known))
    conn.commit()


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
              engine: Optional[CollatzEngine] = None,
              amap: AffineMap = STANDARD) -> dict:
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
        engine = CollatzEngine(cache_bound=cache_bound, max_steps=max_steps,
                               amap=amap)
    amap = engine.amap
    known_before = len(engine.new_cycles)

    writer = BatchWriter(conn, batch_size=batch_size)
    t0 = time.time()
    n = start
    processed = 0
    guard_hits = 0
    interrupted = False
    cycles: Dict[int, int] = {}

    try:
        while n <= end:
            res = engine.compute(n)
            steps = res.steps if res.resolved else None
            if not res.resolved:
                guard_hits += 1
            else:
                cycles[res.cycle] = cycles.get(res.cycle, 0) + 1
                if res.cycle != 1:
                    writer.add_cycle(res.start, res.cycle)
            writer.add_sequence(
                (res.start, steps, res.peak, res.peak_index,
                 res.odd_steps, res.glide, None if res.resolved else 1)
            )
            if log_trajectories:
                for step, value in enumerate(walk(n, amap=amap)):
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

    new_cycles = list(engine.new_cycles[known_before:])
    _record_new_cycles(conn, new_cycles)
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
        "cycles": cycles,
        "new_cycles": new_cycles,
    }


# --------------------------------------------------------------------------
# Parallel scanning: worker processes compute chunks, one writer feeds SQLite
# --------------------------------------------------------------------------

_WORKER_ENGINE = None


def _compute_chunk(task):
    """Top-level worker: compute one chunk of starting numbers.

    Returns ``(rows, guard, new_cycles)``: sequence rows (start, steps,
    peak, peak_index, odd_steps, glide, guard_hit, cycle), the guard-hit
    count, and cycles first discovered in this chunk. Each worker keeps one
    warm tail cache across its chunks.
    """
    global _WORKER_ENGINE
    lo, hi, cache_bound, max_steps, a, b = task
    amap = AffineMap(a, b)
    if (_WORKER_ENGINE is None
            or _WORKER_ENGINE.cache_bound != cache_bound
            or _WORKER_ENGINE.max_steps_requested != max_steps
            or _WORKER_ENGINE.amap != amap):
        _WORKER_ENGINE = CollatzEngine(cache_bound=cache_bound,
                                       max_steps=max_steps, amap=amap)
        _WORKER_ENGINE.max_steps_requested = max_steps
    engine = _WORKER_ENGINE
    known_before = len(engine.new_cycles)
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
                     res.odd_steps, res.glide, None if res.resolved else 1,
                     res.cycle))
    return rows, guard, list(engine.new_cycles[known_before:])


def _bounded_imap(pool, func, tasks, window: int):
    """Like ``pool.imap`` (results in task order) but with backpressure.

    ``pool.imap`` keeps handing out tasks and unpickling finished results no
    matter how far the consumer has fallen behind, so a writer slower than
    the workers lets finished chunks pile up in memory without limit. Here at
    most ``window`` tasks are submitted and not yet consumed at any time.
    """
    from collections import deque
    window = max(1, window)
    it = iter(tasks)
    pending = deque()
    for task in it:
        pending.append(pool.apply_async(func, (task,)))
        if len(pending) >= window:
            break
    while pending:
        result = pending.popleft().get()
        for task in it:
            pending.append(pool.apply_async(func, (task,)))
            break
        yield result


def run_range_parallel(conn, start: int, end: int, *,
                       workers: int = 4,
                       chunk_size: int = 250_000,
                       batch_size: int = 250_000,
                       max_steps: Optional[int] = None,
                       cache_bound: int = 1 << 22,
                       progress: bool = True,
                       amap: AffineMap = STANDARD) -> dict:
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
    cycles: Dict[int, int] = {}
    new_cycles: List[Tuple[int, ...]] = []
    # The 'fork' context avoids re-importing __main__ in workers, so the
    # scanner works from the CLI, scripts, and even interactive sessions.
    try:
        ctx = mp.get_context("fork")
    except ValueError:  # pragma: no cover - platform without fork
        ctx = mp.get_context()
    pool = ctx.Pool(processes=workers)
    try:
        tasks = ((lo, hi, cache_bound, max_steps, amap.a, amap.b)
                 for lo, hi in chunks)
        # At most workers + 1 chunks are computed ahead of the writer, so
        # memory stays bounded however much faster the workers are.
        for (lo, hi), (rows, guard, found) in zip(
                chunks, _bounded_imap(pool, _compute_chunk, tasks,
                                      workers + 1)):
            for row in rows:
                cyc = row[7]
                if row[6] is None:          # resolved
                    cycles[cyc] = cycles.get(cyc, 0) + 1
                    if cyc != 1:
                        writer.add_cycle(row[0], cyc)
                writer.add_sequence(row[:7])
            for c in found:
                if c not in new_cycles:
                    new_cycles.append(c)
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

    _record_new_cycles(conn, new_cycles)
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
        "cycles": cycles,
        "new_cycles": new_cycles,
    }
