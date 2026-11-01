"""SQLite storage layer for collatzlab.

Schema
------
meta       : key/value store for run bookkeeping (e.g. ``next_number`` so a
             scan can be resumed exactly where it stopped).
sequences  : one row per *starting number* run - the summary log. Columns:
             start, steps (total stopping time; NULL if the safety guard was
             hit), peak, peak_index, odd_steps, even_steps, glide, status.
visits     : optional full trajectory log - one row per *value visited* in
             every trajectory ("all of the numbers run"), keyed by
             (start, step). Enable per-run; it multiplies storage by the
             average trajectory length.
"""
from __future__ import annotations

import os
import sqlite3
from typing import Iterable, Optional, Sequence, Tuple

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sequences (
    start       INTEGER PRIMARY KEY,
    steps       INTEGER,
    peak        INTEGER NOT NULL,
    peak_index  INTEGER,
    odd_steps   INTEGER,
    even_steps  INTEGER,
    glide       INTEGER,
    status      TEXT NOT NULL DEFAULT 'resolved'
);
CREATE INDEX IF NOT EXISTS idx_sequences_steps ON sequences (steps);
-- partial index: guard-exceeded rows are almost always absent, so this
-- makes counterexample checks O(log n) even on billion-row tables
CREATE INDEX IF NOT EXISTS idx_guard ON sequences (start)
    WHERE status != 'resolved';
CREATE TABLE IF NOT EXISTS visits (
    start  INTEGER NOT NULL,
    step   INTEGER NOT NULL,
    value  INTEGER NOT NULL,
    PRIMARY KEY (start, step)
) WITHOUT ROWID;
"""

SEQUENCE_INSERT = (
    "INSERT OR REPLACE INTO sequences"
    "(start, steps, peak, peak_index, odd_steps, even_steps, glide, status)"
    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
)
VISIT_INSERT = "INSERT OR REPLACE INTO visits (start, step, value) VALUES (?, ?, ?)"


def open_db(path: str, *, read_only: bool = False) -> sqlite3.Connection:
    """Open (and initialise, unless read-only) a collatzlab database."""
    # SQLite temp structures (sorts, GROUP BY spools) must spill to real
    # disk: /tmp is tmpfs (RAM-backed) on this machine and big aggregations
    # over hundreds of millions of rows would otherwise OOM the process.
    tmpdir = os.path.dirname(os.path.abspath(path)) or "."
    os.environ.setdefault("SQLITE_TMPDIR", tmpdir)
    if read_only:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    else:
        conn = sqlite3.connect(path)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA temp_store=FILE")
        conn.execute("PRAGMA cache_size=-64000")  # 64 MiB page cache
        conn.executescript(SCHEMA)
    conn.row_factory = sqlite3.Row
    return conn


def open_db_read(path: str) -> sqlite3.Connection:
    """Open an existing database strictly read-only (no schema changes).

    Safe to use while another process is writing: WAL readers never block
    and never acquire write locks. All read-only commands (status, stats,
    records, report, trajectory, export-csv) use this.
    """
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def get_meta(conn: sqlite3.Connection, key: str, default: Optional[str] = None):
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row is not None else default


def set_meta(conn: sqlite3.Connection, key: str, value) -> None:
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?)"
        " ON CONFLICT (key) DO UPDATE SET value = excluded.value",
        (key, str(value)),
    )


def insert_sequences(conn: sqlite3.Connection, rows: Iterable[Tuple]) -> None:
    conn.executemany(SEQUENCE_INSERT, rows)


def insert_visits(conn: sqlite3.Connection, rows: Iterable[Tuple]) -> None:
    conn.executemany(VISIT_INSERT, rows)


class BatchWriter:
    """Buffered writer that commits sequences/visits in batches.

    Every :meth:`flush` is one transaction covering both the buffered rows
    and the resume marker (``meta.next_number``), so an interruption can
    never leave the log and the resume point out of sync.
    """

    def __init__(self, conn: sqlite3.Connection, batch_size: int = 100_000):
        self.conn = conn
        self.batch_size = max(1, batch_size)
        self._seq: list = []
        self._vis: list = []
        self.pending = 0

    def add_sequence(self, row: Tuple) -> None:
        self._seq.append(tuple(row))
        self.pending += 1

    def add_visit(self, start: int, step: int, value: int) -> None:
        self._vis.append((start, step, value))
        self.pending += 1

    def full(self) -> bool:
        return self.pending >= self.batch_size

    def flush(self, next_number: Optional[int] = None) -> None:
        if self._seq:
            self.conn.executemany(SEQUENCE_INSERT, self._seq)
            self._seq = []
        if self._vis:
            self.conn.executemany(VISIT_INSERT, self._vis)
            self._vis = []
        if next_number is not None:
            set_meta(self.conn, "next_number", next_number)
        self.conn.commit()
        self.pending = 0
