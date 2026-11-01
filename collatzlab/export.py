"""Streaming export of full Collatz trajectories.

Exports every value visited along every trajectory ("all of the numbers
run") in constant memory, as either:

* **Parquet** (via pyarrow, when installed - e.g. inside the project
  virtualenv): columnar, compressed, directly loadable in pandas/polars.
* **gzip CSV** (stdlib fallback): universally readable.

Values are written as decimal strings so arbitrarily large trajectory
values are preserved exactly. Column schema: start (int), step (int),
value (string).
"""
from __future__ import annotations

import csv
import gzip
import os
from typing import Iterable, List, Optional, Tuple

from .engine import walk

Row = Tuple[int, int, str]


class GzipCsvSink:
    def __init__(self, path: str):
        self.path = path
        self._fh = gzip.open(path, "wt", newline="")
        self._w = csv.writer(self._fh)
        self._w.writerow(["start", "step", "value"])
        self.rows = 0

    def write(self, rows: List[Row]) -> None:
        self._w.writerows(rows)
        self.rows += len(rows)

    def close(self) -> None:
        self._fh.close()


class ParquetSink:
    def __init__(self, path: str):
        import pyarrow as pa  # optional dependency
        import pyarrow.parquet as pq
        self._pa = pa
        self._pq = pq
        self._schema = pa.schema([("start", pa.int64()), ("step", pa.int32()),
                                  ("value", pa.string())])
        self._writer = pq.ParquetWriter(
            path, self._schema, compression="zstd")
        self.rows = 0

    def write(self, rows: List[Row]) -> None:
        if not rows:
            return
        starts, steps, values = zip(*rows)
        table = self._pa.Table.from_pydict(
            {"start": starts, "step": steps, "value": values},
            schema=self._schema)
        self._writer.write_table(table)
        self.rows += len(rows)

    def close(self) -> None:
        self._writer.close()


def make_sink(path: str, fmt: str = "auto"):
    """Create a sink: 'parquet', 'csv.gz', or 'auto' (parquet if possible)."""
    if fmt == "auto":
        fmt = "parquet" if path.endswith(".parquet") else "csv.gz"
    if fmt == "parquet":
        try:
            return ParquetSink(path)
        except ImportError:
            if path.endswith(".parquet"):
                raise SystemExit(
                    "pyarrow is not installed - use a .csv.gz output name, or\n"
                    "run inside the project virtualenv (collatz/bin/python) "
                    "where pyarrow is available.")
            return GzipCsvSink(path)
    return GzipCsvSink(path)


def _iter_computed(start: int, end: int, batch_rows: int,
                   max_steps: Optional[int]) -> Iterable[List[Row]]:
    """Compute trajectories for [start, end] and yield (start, step, value)
    rows in batches - constant memory regardless of range size."""
    batch: List[Row] = []
    for n in range(start, end + 1):
        for step, value in enumerate(walk(n, max_steps=max_steps)):
            batch.append((n, step, str(value)))
            if len(batch) >= batch_rows:
                yield batch
                batch = []
    if batch:
        yield batch


def _iter_from_visits(conn, start: int, end: int,
                      batch_rows: int) -> Iterable[List[Row]]:
    """Stream an existing `visits` log to the same row format."""
    cur = conn.execute(
        "SELECT start, step, value FROM visits WHERE start BETWEEN ? AND ?"
        " ORDER BY start, step", (start, end))
    batch: List[Row] = []
    while True:
        rows = cur.fetchmany(batch_rows)
        if not rows:
            break
        for r in rows:
            batch.append((r["start"], r["step"], str(r["value"])))
        yield batch
        batch = []


def export_trajectories(path: str, start: int, end: int, *,
                        fmt: str = "auto", from_visits: bool = False,
                        conn=None, max_steps: Optional[int] = None,
                        batch_rows: int = 500_000) -> dict:
    """Stream all trajectory values for starts in [start, end] to `path`."""
    if from_visits:
        if conn is None:
            raise ValueError("from_visits requires a database connection")
        batches = _iter_from_visits(conn, start, end, batch_rows)
    else:
        batches = _iter_computed(start, end, batch_rows, max_steps)
    sink = make_sink(path, fmt)
    try:
        for batch in batches:
            sink.write(batch)
    finally:
        sink.close()
    return {"path": path, "rows": sink.rows, "start": start, "end": end,
            "size": os.path.getsize(path)}
