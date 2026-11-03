"""SQLite storage layer for collatzlab.

Schema
------
meta       : key/value store for run bookkeeping (e.g. ``next_number`` so a
             scan can be resumed exactly where it stopped).
sequences  : one row per *starting number* run - the summary log. Columns:
             start, steps (total stopping time; NULL if the safety guard was
             hit), peak, peak_index, odd_steps, glide, guard_hit (NULL =
             resolved). Even steps = steps - odd_steps and are not stored.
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
    glide       INTEGER,
    guard_hit   INTEGER
);
CREATE INDEX IF NOT EXISTS idx_sequences_steps ON sequences (steps);
CREATE TABLE IF NOT EXISTS visits (
    start  INTEGER NOT NULL,
    step   INTEGER NOT NULL,
    value  INTEGER NOT NULL,
    PRIMARY KEY (start, step)
) WITHOUT ROWID;
"""

# Created separately (not in SCHEMA) so open_db can also open pre-compact
# databases whose `sequences` table lacks the guard_hit column.
GUARD_INDEX = (
    "CREATE INDEX IF NOT EXISTS idx_guard ON sequences (start)"
    " WHERE guard_hit IS NOT NULL"
)

SEQUENCE_INSERT = (
    "INSERT OR REPLACE INTO sequences"
    "(start, steps, peak, peak_index, odd_steps, glide, guard_hit)"
    " VALUES (?, ?, ?, ?, ?, ?, ?)"
)
VISIT_INSERT = "INSERT OR REPLACE INTO visits (start, step, value) VALUES (?, ?, ?)"


def _configure_temp_dir(path: str) -> str:
    """Point SQLite's temp files at the database's directory (real disk).

    SQLite temp structures (sorts, GROUP BY spools) must not land in /tmp:
    on this machine /tmp is tmpfs (RAM-backed) and big aggregations over
    hundreds of millions of rows would overflow it ("database or disk is
    full"). Environment is respected if already set. Returns the directory.
    """
    tmpdir = os.path.dirname(os.path.abspath(path)) or "."
    os.environ.setdefault("SQLITE_TMPDIR", tmpdir)
    os.environ.setdefault("TMPDIR", tmpdir)
    return tmpdir


def open_db(path: str, *, read_only: bool = False) -> sqlite3.Connection:
    """Open (and initialise, unless read-only) a collatzlab database."""
    tmpdir = _configure_temp_dir(path)
    if read_only:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    else:
        conn = sqlite3.connect(path)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA temp_store=FILE")
        try:  # deprecated pragma, but honoured by some builds
            conn.execute(f"PRAGMA temp_store_directory = '{tmpdir}'")
        except sqlite3.OperationalError:
            pass
        conn.execute("PRAGMA cache_size=-64000")  # 64 MiB page cache
        conn.executescript(SCHEMA)
        try:
            conn.execute(GUARD_INDEX)
        except sqlite3.OperationalError:
            pass  # pre-compact database; index appears after compact
    conn.row_factory = sqlite3.Row
    return conn


def open_db_read(path: str) -> sqlite3.Connection:
    """Open an existing database strictly read-only (no schema changes).

    Safe to use while another process is writing: WAL readers never block
    and never acquire write locks. All read-only commands (status, stats,
    records, report, trajectory, export-csv) use this.
    """
    _configure_temp_dir(path)  # read paths sort too - keep spills off /tmp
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


def _row_count(conn) -> int:
    """Approximate row count via rowid arithmetic (O(log n)).

    Rows written by collatzlab are contiguous, so this equals COUNT(*) and
    avoids a full-table scan just to size a sample.
    """
    row = conn.execute(
        "SELECT MAX(rowid) AS hi, MIN(rowid) AS lo FROM sequences").fetchone()
    if row["hi"] is None:
        return 0
    return row["hi"] - row["lo"] + 1


def _sample_clause(count: int, limit: int) -> str:
    """SQL predicate sampling ~limit/count of starts uniformly.

    Uses a multiplicative hash of ``start`` so the sample is not biased by
    ordering and stays uniform across residue classes.
    """
    if count <= limit:
        return "1=1"
    q = max(1, int(4096 * (limit / count)))
    return f"(start * 2654435761) % 4096 < {q}"


def start_bounds(conn) -> Tuple[Optional[int], Optional[int]]:
    """(min start, max start) - each O(log n) via the rowid btree.

    Note: must stay as two separate queries - SQLite's O(1) min/max
    optimisation only fires for a *single* min/max aggregate per SELECT;
    combined, it degrades to a full table scan on big databases.
    """
    lo = conn.execute("SELECT MIN(start) FROM sequences").fetchone()[0]
    hi = conn.execute("SELECT MAX(start) FROM sequences").fetchone()[0]
    return lo, hi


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


# --------------------------------------------------------------------------
# Schema compaction (lossless)
# --------------------------------------------------------------------------

def _sequence_columns(conn) -> set:
    # r[1] is the column name; positional access works with or without the
    # sqlite3.Row row factory.
    return {r[1] for r in conn.execute("PRAGMA table_info(sequences)")}


def needs_migration(conn) -> bool:
    """True if `sequences` is in the pre-compact schema (even_steps/status)."""
    cols = _sequence_columns(conn)
    return bool(cols) and "guard_hit" not in cols


def schema_checksum(conn) -> dict:
    """Exact aggregate fingerprint of the logged data.

    Works with both schemas: even steps are read directly or derived as
    steps - odd_steps (identical values), guard status from `status` or
    `guard_hit`. Peak is fingerprinted modulo two primes so the sums stay
    in exact 64-bit integer range.
    """
    cols = _sequence_columns(conn)
    even_expr = "even_steps" if "even_steps" in cols else "(steps - odd_steps)"
    guard_expr = ("CASE WHEN status = 'guard_exceeded' THEN 1 ELSE 0 END"
                  if "status" in cols
                  else "CASE WHEN guard_hit IS NOT NULL THEN 1 ELSE 0 END")
    row = conn.execute(
        f"SELECT COUNT(*), SUM(steps), SUM(odd_steps), SUM({even_expr}),"
        f" SUM(peak_index), SUM(glide),"
        f" SUM(peak % 1000000007), SUM(peak % 1000000009),"
        f" SUM({guard_expr}) FROM sequences"
    ).fetchone()
    keys = ("count", "sum_steps", "sum_odd", "sum_even", "sum_peak_index",
            "sum_glide", "peak_mod1", "peak_mod2", "guard_hits")
    return dict(zip(keys, row))


def compact_sequences(conn, *, drop_steps_index: bool = False) -> dict:
    """Rewrite `sequences` into the compact schema, then VACUUM. Lossless.

    Compaction drops only storage redundancy:
      * ``even_steps`` disappears (always equal to steps - odd_steps);
      * the ``status`` TEXT column becomes ``guard_hit`` INTEGER where NULL
        means "resolved" - NULLs occupy zero per-row bytes.

    Everything collected (start, steps, peak, peak_index, odd_steps, glide,
    guard status) is preserved exactly; :func:`schema_checksum` before and
    after proves it.
    """
    migrated = needs_migration(conn)
    if migrated:
        conn.execute("DROP TABLE IF EXISTS sequences_compact")
        conn.execute(
            "CREATE TABLE sequences_compact ("
            " start INTEGER PRIMARY KEY, steps INTEGER, peak INTEGER,"
            " peak_index INTEGER, odd_steps INTEGER, glide INTEGER,"
            " guard_hit INTEGER)"
        )
        conn.execute(
            "INSERT INTO sequences_compact"
            " (start, steps, peak, peak_index, odd_steps, glide, guard_hit)"
            " SELECT start, steps, peak, peak_index, odd_steps, glide,"
            "        CASE WHEN status = 'guard_exceeded' THEN 1 ELSE NULL END"
            "   FROM sequences ORDER BY start"
        )
        conn.execute("DROP TABLE sequences")
        conn.execute("ALTER TABLE sequences_compact RENAME TO sequences")
    if drop_steps_index:
        conn.execute("DROP INDEX IF EXISTS idx_sequences_steps")
    else:
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sequences_steps"
                     " ON sequences (steps)")
    conn.execute(GUARD_INDEX)
    conn.commit()
    conn.execute("VACUUM")
    return {"migrated": migrated, "drop_steps_index": drop_steps_index}
