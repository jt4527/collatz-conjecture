"""Distributed scanning: plan shard ranges, merge shard databases, find gaps.

A *shard* is an ordinary collatzlab database covering a contiguous range of
starting numbers - any machine can produce one with ``collatzlab run``.
This module completes the distributed workflow:

* :func:`plan_ranges`  - split a range into per-machine shard ranges
* :func:`merge_shards` - fold shard databases into a master database
* :func:`find_gaps`    - list unlogged ranges (holes to re-scan)

Merging is exact and idempotent: rows already present in the master are
skipped (INSERT OR IGNORE), and each shard reports how many rows were new.
"""
from __future__ import annotations

import os
import sqlite3
from typing import Dict, List, Optional, Tuple

from .storage import (GUARD_INDEX, SCHEMA, _configure_temp_dir,
                      schema_checksum)

COLUMNS = "start, steps, peak, peak_index, odd_steps, glide, guard_hit"


def plan_ranges(start: int, end: int, machines: int) -> List[Tuple[int, int]]:
    """Split [start, end] into `machines` contiguous, near-equal ranges."""
    if start < 1 or end < start:
        raise ValueError("invalid range")
    total = end - start + 1
    machines = min(max(1, machines), total)
    base, extra = divmod(total, machines)
    ranges = []
    lo = start
    for i in range(machines):
        hi = lo + base - 1 + (1 if i < extra else 0)
        ranges.append((lo, hi))
        lo = hi + 1
    return ranges


def merge_shards(master_path: str, shard_paths: List[str], *,
                 include_visits: bool = False) -> Dict:
    """Merge shard databases into the master database.

    Each shard must be a collatzlab database in the compact schema. Rows
    already present in the master are kept (INSERT OR IGNORE), so re-merging
    is safe. Returns a per-shard report plus the master's final checksum.

    The connection is opened with ``cached_statements=0`` and every shard is
    committed before it is detached - otherwise Python's prepared-statement
    cache and the open write transaction both make DETACH fail with
    "database shard is locked".
    """
    _configure_temp_dir(master_path)
    conn = sqlite3.connect(master_path, cached_statements=0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA temp_store=FILE")
    conn.executescript(SCHEMA)
    try:
        conn.execute(GUARD_INDEX)
    except sqlite3.OperationalError:
        pass
    report = {"master": master_path, "shards": [], "visits": include_visits}
    try:
        for path in shard_paths:
            if not os.path.exists(path):
                raise FileNotFoundError(f"shard not found: {path}")
            conn.execute("ATTACH DATABASE ? AS shard", (path,))
            cur = conn.execute("PRAGMA shard.table_info(sequences)")
            cols = {r[1] for r in cur.fetchall()}
            cur.close()
            if "guard_hit" not in cols:
                conn.execute("DETACH DATABASE shard")
                raise ValueError(
                    f"{path} is not in the compact schema - run "
                    f"'collatzlab compact --db {path}' on it first")
            cur = conn.execute("SELECT COUNT(*) FROM shard.sequences")
            shard_rows = cur.fetchone()[0]
            cur.close()
            before = conn.total_changes
            conn.execute(
                f"INSERT OR IGNORE INTO sequences ({COLUMNS})"
                f" SELECT {COLUMNS} FROM shard.sequences")
            inserted = conn.total_changes - before
            visits_inserted = 0
            if include_visits:
                before = conn.total_changes
                conn.execute(
                    "INSERT OR IGNORE INTO visits (start, step, value)"
                    " SELECT start, step, value FROM shard.visits")
                visits_inserted = conn.total_changes - before
            conn.commit()          # commit before DETACH - required
            conn.execute("DETACH DATABASE shard")
            report["shards"].append({
                "path": path, "rows": shard_rows, "inserted": inserted,
                "skipped": shard_rows - inserted,
                "visits_inserted": visits_inserted,
            })
        # If the master had no resume marker, point it past the merged data.
        cur = conn.execute("SELECT 1 FROM meta WHERE key='next_number'")
        has_next = cur.fetchone() is not None
        cur.close()
        if not has_next:
            cur = conn.execute("SELECT MAX(start) FROM sequences")
            hi = cur.fetchone()[0]
            cur.close()
            if hi is not None:
                conn.execute("INSERT INTO meta (key, value) VALUES (?, ?)",
                             ("next_number", str(hi + 1)))
        conn.commit()
        report["checksum"] = schema_checksum(conn)
    finally:
        conn.close()
    return report


def find_gaps(conn) -> List[Tuple[int, int]]:
    """Contiguous ranges of starting numbers NOT logged in [min, max].

    Returns [(gap_lo, gap_hi), ...]; empty list means the logged range has
    no holes. Rows with guard_hit are logged data and do not count as gaps.
    """
    rows = conn.execute(
        """
        SELECT start, nxt FROM (
            SELECT start, LEAD(start) OVER (ORDER BY start) AS nxt
              FROM sequences
        ) WHERE nxt IS NOT NULL AND nxt > start + 1
        ORDER BY start
        """
    ).fetchall()
    return [(r["start"] + 1, r["nxt"] - 1) for r in rows]
