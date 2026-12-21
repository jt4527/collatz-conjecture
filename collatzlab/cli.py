"""Command-line interface for collatzlab.

Run ``python3 -m collatzlab --help`` (or ``collatzlab`` via the launcher
script) for the full command list.
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import sys
import time

from . import __version__
from . import stats as statsmod
from .engine import CollatzEngine, walk
from .maps import STANDARD, default_db, parse_map
from .runner import run_range, run_range_parallel
from .storage import (MapMismatchError, compact_sequences, get_meta, open_db,
                      open_db_read, schema_checksum, set_meta, start_bounds)

DEFAULT_DB = "collatz_lab.db"
DEFAULT_REPORT = os.path.join("reports", "collatz_report.md")
DEFAULT_CHARTS = os.path.join("reports", "charts")


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 1
    if hasattr(args, "map"):
        try:
            args.amap = parse_map(args.map)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        args.db = _resolve_db(args)
    try:
        return args.func(args) or 0
    except MapMismatchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def _resolve_db(args) -> str:
    """--db if given, else the map's default database."""
    return args.db or default_db(parse_map(args.map))


def _add_map_arg(sp):
    sp.add_argument("--map", default=STANDARD.name,
                    help="the map to run: 3n+1 (default), 3n-1, ... "
                         "(non-default maps use their own database)")


def _add_run_args(sp):
    _add_map_arg(sp)
    sp.add_argument("--db", default=None, help="SQLite database path "
                    "(default: collatz_lab.db, or the map's own database)")
    sp.add_argument("--log-trajectories", action="store_true",
                    help="also log every value visited (the visits table)")
    sp.add_argument("--max-steps", type=int, default=None,
                    help="safety guard: log as unresolved if a trajectory "
                         "exceeds this many steps without reaching 1")
    sp.add_argument("--batch-size", type=int, default=100_000,
                    help="rows per committed batch")
    sp.add_argument("--cache-bound", type=int, default=1 << 22,
                    help="tail cache size (values)")
    sp.add_argument("--workers", type=int, default=1,
                    help="parallel compute workers (1 = serial)")
    sp.add_argument("--chunk-size", type=int, default=250_000,
                    help="starting numbers per parallel chunk / resume unit")
    sp.add_argument("--quiet", action="store_true", help="suppress progress")
def build_parser():
    p = argparse.ArgumentParser(
        prog="collatzlab",
        description="Run the Collatz (3n+1) conjecture, log every number "
                    "run, and generate statistics about it.")
    p.add_argument("--version", action="version",
                   version=f"collatzlab {__version__}")
    sub = p.add_subparsers(dest="command")

    r = sub.add_parser("run", help="run Collatz for every start in [--start, --end]")
    r.add_argument("--start", type=int, default=1, help="first starting number")
    r.add_argument("--end", type=int, required=True, help="last starting number")
    _add_run_args(r)
    r.set_defaults(func=cmd_run)

    rs = sub.add_parser("resume", help="continue a previous scan from its saved state")
    rs.add_argument("--end", type=int, required=True, help="last starting number")
    _add_run_args(rs)
    rs.set_defaults(func=cmd_resume)

    st = sub.add_parser("status", help="show what is logged in the database")
    st.add_argument("--db", default=None)
    _add_map_arg(st)
    st.set_defaults(func=cmd_status)

    tr = sub.add_parser("trajectory", help="show the hailstone sequence of one number")
    tr.add_argument("n", type=int, help="starting number")
    tr.add_argument("--full", action="store_true", help="print every step")
    tr.add_argument("--max-steps", type=int, default=None)
    tr.add_argument("--db", default=None,
                    help="optional db to cross-check the logged row")
    _add_map_arg(tr)
    tr.set_defaults(func=cmd_trajectory)

    sa = sub.add_parser("stats", help="compute and print statistics")
    sa.add_argument("--db", default=None)
    _add_map_arg(sa)
    sa.add_argument("--sections", default="all",
                    help="comma list: overview,records,delay_records,"
                         "distribution,parity,residue,benford,regression,"
                         "glide_residue,terras,terras_decay,syracuse,"
                         "tail_decomposition,cycle_nearmiss,cycle_theory,"
                         "cycle_gaps,"
                         "walk_validation,champion_extremes,"
                         "class_walk_validation,residue_spectrum,"
                         "class_walk_population or 'all'"
                         " (class_walk_population is a full-table scan,"
                         " opt-in by name only)")
    sa.add_argument("--sample", type=int, default=20_000,
                    help="sample size for trajectory-based sections")
    sa.add_argument("--seed", type=int, default=42)
    sa.set_defaults(func=cmd_stats)

    rc = sub.add_parser("records", help="show the champion (record-setting) numbers")
    rc.add_argument("--db", default=DEFAULT_DB)
    rc.add_argument("--top", type=int, default=25)
    rc.set_defaults(func=cmd_records)

    rp = sub.add_parser("report", help="write a full markdown report (+ charts)")
    rp.add_argument("--db", default=None)
    _add_map_arg(rp)
    rp.add_argument("--output", default=DEFAULT_REPORT, help="markdown output path")
    rp.add_argument("--charts-dir", default=DEFAULT_CHARTS)
    rp.add_argument("--no-charts", action="store_true")
    rp.add_argument("--sections", default="all")
    rp.add_argument("--sample", type=int, default=20_000)
    rp.add_argument("--seed", type=int, default=42)
    rp.set_defaults(func=cmd_report)

    im = sub.add_parser("import-csv",
                        help="import a legacy collatz_data.csv into the database")
    im.add_argument("csv_path", help="path to the CSV file")
    im.add_argument("--db", default=DEFAULT_DB)
    im.add_argument("--limit", type=int, default=None,
                    help="stop after this many data rows")
    im.add_argument("--batch-size", type=int, default=200_000)
    im.set_defaults(func=cmd_import_csv)

    ex = sub.add_parser("export-csv", help="export the sequences log to CSV")
    ex.add_argument("csv_path", help="destination CSV path")
    ex.add_argument("--db", default=DEFAULT_DB)
    ex.add_argument("--start", type=int, default=None)
    ex.add_argument("--end", type=int, default=None)
    ex.set_defaults(func=cmd_export_csv)

    be = sub.add_parser("bench", help="benchmark the engine (no logging)")
    be.add_argument("--start", type=int, default=1)
    be.add_argument("--end", type=int, default=1_000_000)
    be.add_argument("--cache-bound", type=int, default=1 << 22)
    be.set_defaults(func=cmd_bench)

    cp = sub.add_parser("compact",
                        help="losslessly compact the database (smaller on disk)")
    cp.add_argument("--db", default=DEFAULT_DB)
    cp.add_argument("--drop-steps-index", action="store_true",
                    help="also drop the steps index (smaller file, slower "
                         "histograms)")
    cp.set_defaults(func=cmd_compact)

    db = sub.add_parser("dashboard",
                        help="rolling live statistics for a long-running scan")
    db.add_argument("--db", default=DEFAULT_DB)
    db.add_argument("--interval", type=float, default=5.0,
                    help="seconds between refreshes")
    db.add_argument("--target", type=int, default=None,
                    help="scan target (enables percentage + ETA)")
    db.add_argument("--once", action="store_true",
                    help="print one snapshot and exit")
    db.set_defaults(func=cmd_dashboard)

    ex2 = sub.add_parser("export-trajectories",
                         help="stream full trajectories (every visited value)")
    ex2.add_argument("output", help=".parquet or .csv.gz output path")
    ex2.add_argument("--start", type=int, required=True)
    ex2.add_argument("--end", type=int, required=True)
    ex2.add_argument("--format", choices=["auto", "parquet", "csv.gz"],
                     default="auto")
    ex2.add_argument("--from-visits", action="store_true",
                     help="export the logged visits table instead of "
                          "computing trajectories")
    ex2.add_argument("--db", default=DEFAULT_DB,
                     help="database (only used with --from-visits)")
    ex2.add_argument("--max-steps", type=int, default=None)
    ex2.add_argument("--batch-rows", type=int, default=500_000)
    ex2.set_defaults(func=cmd_export_trajectories)

    sv = sub.add_parser("serve", help="local web UI (dashboard + explorer)")
    sv.add_argument("--db", default=DEFAULT_DB)
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8172)
    sv.add_argument("--charts-dir", default=DEFAULT_CHARTS,
                    help="directory of report charts to display")
    sv.set_defaults(func=cmd_serve)

    pl = sub.add_parser("plan", help="plan a distributed scan (per-machine ranges)")
    pl.add_argument("--start", type=int, required=True)
    pl.add_argument("--end", type=int, required=True)
    pl.add_argument("--machines", type=int, required=True,
                    help="how many machines/shards to split across")
    pl.add_argument("--machine", type=int, default=None,
                    help="print only this machine's command (1-based)")
    pl.add_argument("--workers", type=int, default=4,
                    help="workers per machine in the printed commands")
    pl.set_defaults(func=cmd_plan)

    mg = sub.add_parser("merge", help="merge shard databases into a master")
    mg.add_argument("shards", nargs="+", help="shard database files")
    mg.add_argument("--into", required=True, help="master database path")
    mg.add_argument("--include-visits", action="store_true",
                    help="also merge full trajectory (visits) logs")
    mg.set_defaults(func=cmd_merge)

    gp = sub.add_parser("gaps", help="list unlogged ranges (holes to re-scan)")
    gp.add_argument("--db", default=DEFAULT_DB)
    gp.set_defaults(func=cmd_gaps)

    bs = sub.add_parser("bulk-scan",
                        help="compute a range into a packed binary file "
                             "(GPU-ready bulk pipeline)")
    bs.add_argument("--start", type=int, required=True)
    bs.add_argument("--end", type=int, required=True)
    bs.add_argument("--out", required=True, help="packed .bin output path")
    bs.add_argument("--backend", choices=["auto", "cpu", "opencl"],
                    default="auto")
    bs.add_argument("--max-steps", type=int, default=None)
    bs.set_defaults(func=cmd_bulk_scan)

    bi = sub.add_parser("bulk-import",
                        help="stream a packed binary file into a database")
    bi.add_argument("packed", help="packed file from bulk-scan")
    bi.add_argument("--db", default=DEFAULT_DB)
    bi.add_argument("--batch-rows", type=int, default=250_000)
    bi.add_argument("--ignore-existing", action="store_true",
                    help="keep existing rows (INSERT OR IGNORE)")
    bi.set_defaults(func=cmd_bulk_import)

    bb = sub.add_parser("bulk-bench",
                        help="compare the bulk pipeline with the standard "
                             "scanner (and verify identical output)")
    bb.add_argument("--start", type=int, default=1)
    bb.add_argument("--end", type=int, default=2_000_000)
    bb.add_argument("--backend", choices=["auto", "cpu", "opencl"],
                    default="auto",
                    help="kernel backend for the bulk-scan stage "
                         "(auto = GPU when an OpenCL device is present)")
    bb.set_defaults(func=cmd_bulk_bench)

    bp = sub.add_parser("bulk-pipeline",
                        help="scan+import a range with both stages "
                             "overlapped (scan i+1 while importing i)")
    bp.add_argument("--db", default=DEFAULT_DB)
    bp.add_argument("--start", type=int, required=True)
    bp.add_argument("--end", type=int, required=True)
    bp.add_argument("--chunk-rows", type=int, default=250_000_000)
    bp.add_argument("--backend", choices=["auto", "cpu", "opencl"],
                    default="auto")
    bp.add_argument("--workdir", default=None,
                    help="where packed chunks are staged (default: next "
                         "to the database)")
    bp.set_defaults(func=cmd_bulk_pipeline)
    return p
def _run_scan(args, start: int) -> int:
    conn = open_db(args.db, amap=args.amap)
    workers = max(1, args.workers)
    if workers > 1 and args.log_trajectories:
        print("note: --log-trajectories requires serial mode; using 1 worker",
              file=sys.stderr)
        workers = 1
    if workers > 1:
        summary = run_range_parallel(
            conn, start, args.end,
            workers=workers,
            chunk_size=args.chunk_size,
            batch_size=args.batch_size,
            max_steps=args.max_steps,
            cache_bound=args.cache_bound,
            progress=not args.quiet,
            amap=args.amap,
        )
    else:
        summary = run_range(
            conn, start, args.end,
            log_trajectories=args.log_trajectories,
            batch_size=args.batch_size,
            max_steps=args.max_steps,
            cache_bound=args.cache_bound,
            progress=not args.quiet,
            amap=args.amap,
        )
    set_meta(conn, "last_run_end", args.end)
    conn.commit()
    _print_run_summary(summary, args.db, args.amap)
    return 0


def cmd_run(args) -> int:
    return _run_scan(args, args.start)


def cmd_resume(args) -> int:
    conn = open_db(args.db, amap=args.amap)
    nxt = int(get_meta(conn, "next_number", "1") or 1)
    conn.close()
    if nxt > args.end:
        print(f"nothing to do: state is at {nxt:,}, end is {args.end:,}")
        return 0
    print(f"resuming at {nxt:,}")
    return _run_scan(args, nxt)


def _print_run_summary(summary, db_path, amap=STANDARD):
    print(f"\nrun complete: {summary['processed']:,} numbers in "
          f"{summary['elapsed']:.1f}s ({summary['rate']:,.0f}/s)")
    if summary["guard_exceeded"]:
        print(f"WARNING: {summary['guard_exceeded']:,} trajectories hit the "
              f"step guard - possible counterexamples! See status output.")
    if summary["interrupted"]:
        print(f"stopped early; next number: {summary['next_number']:,} "
              f"(use 'collatzlab resume --end ...')")
    if amap != STANDARD:
        total = sum(summary.get("cycles", {}).values()) or 1
        for c, k in sorted(summary.get("cycles", {}).items()):
            print(f"cycle {c}: {k:,} starts ({100 * k / total:.2f}%)")
        for c in summary.get("new_cycles", []):
            print(f"NEW CYCLE discovered (min {c[0]}, length {len(c)}): "
                  f"{list(c)}")
    print(f"database: {db_path}")


def _require_db(path, amap=STANDARD):
    """Open an existing database read-only, or print an error and return None."""
    if not os.path.exists(path):
        print(f"error: no database at {path} - run 'collatzlab run' first",
              file=sys.stderr)
        return None
    return open_db_read(path, amap)


def cmd_status(args) -> int:
    if not os.path.exists(args.db):
        print(f"no database at {args.db} yet - run 'collatzlab run' first")
        return 0
    conn = open_db_read(args.db, args.amap)
    # All of these are O(log n) / index-only even on billion-row tables:
    # rowid MIN/MAX for the range and count (rows are written contiguously),
    # and the partial idx_guard index for counterexample lookups.
    lo, hi = start_bounds(conn)
    guard_hits = conn.execute(
        "SELECT COUNT(*) FROM sequences WHERE guard_hit IS NOT NULL"
    ).fetchone()[0]
    visits = conn.execute("SELECT COUNT(*) FROM visits").fetchone()[0]
    nxt = get_meta(conn, "next_number", "-")
    size = os.path.getsize(args.db)
    size_str = (f"{size / 1e6:,.1f} MB" if size < 1e9 else f"{size / 1e9:,.2f} GB")
    n = (hi - lo + 1) if hi is not None else 0
    print(f"database          : {args.db} ({size_str} on disk)")
    print(f"sequences logged  : {n:,}")
    print(f"start range       : {lo:,} - {hi:,}")
    print(f"visits logged     : {visits:,}")
    print(f"resume point      : {nxt}")
    print(f"guard-exceeded    : {guard_hits:,}")
    if args.amap != STANDARD:
        print(f"map: {args.amap.name}")
        counts = dict(conn.execute(
            "SELECT cycle, COUNT(*) FROM cycle_starts GROUP BY cycle"))
        resolved = n - guard_hits
        counts[1] = resolved - sum(counts.values())
        for c in sorted(counts):
            share = 100 * counts[c] / resolved if resolved else 0.0
            print(f"cycle {c}: {counts[c]:,} starts ({share:.2f}%)")
    return 0


def cmd_trajectory(args) -> int:
    engine = CollatzEngine(max_steps=args.max_steps, amap=args.amap)
    res = engine.compute(args.n)
    vals = list(walk(args.n, max_steps=args.max_steps, amap=args.amap))
    peak = max(vals)
    width = len(str(peak))
    log_peak = max(1.0, math.log10(peak + 1))
    print(f"Collatz trajectory for n = {args.n:,}"
          + ("" if args.amap == STANDARD else f" under {args.amap.name}"))
    print(f"  total steps : {res.steps:,}   peak: {res.peak:,} "
          f"(step {res.peak_index})")
    print(f"  odd / even  : {res.odd_steps} / {res.even_steps}"
          f"   glide: {res.glide}"
          f"{'' if res.resolved else '   [UNRESOLVED - guard exceeded]'}")
    if args.amap != STANDARD and res.resolved:
        print(f"  cycle reached: {res.cycle}")
    print()
    print(f"  {'step':>6}  {'value':>{width}}  trail")

    def show(i):
        v = vals[i]
        bar = "#" * int(40 * math.log10(v + 1) / log_peak)
        print(f"  {i:6d}  {v:{width},}  {bar}")

    if args.full or len(vals) <= 60:
        for i in range(len(vals)):
            show(i)
    else:
        for i in range(40):
            show(i)
        print(f"  {'...':>6}  ({len(vals) - 50} more steps)")
        for i in range(len(vals) - 10, len(vals)):
            show(i)

    row = None
    if os.path.exists(args.db):
        conn = open_db_read(args.db, args.amap)
        row = conn.execute("SELECT * FROM sequences WHERE start = ?",
                           (args.n,)).fetchone()
        conn.close()
    if row is not None:
        even = (row['steps'] or 0) - (row['odd_steps'] or 0)
        st = 'guard_exceeded' if row['guard_hit'] is not None else 'resolved'
        print(f"\n  logged row: steps={row['steps']} peak={row['peak']:,} "
              f"odd={row['odd_steps']} even={even} "
              f"glide={row['glide']} status={st}")
    return 0


def _collect_sections(conn, sections_arg, sample, seed, amap=STANDARD):
    """Run the requested analyses; returns list of result dicts."""
    names = ([s.strip() for s in sections_arg.split(",") if s.strip()])
    if "all" in names:
        names = (list(statsmod.SECTIONS) + list(statsmod.SAMPLED_SECTIONS)
                 + [n for n in names
                    if n != "all" and n not in statsmod.SECTIONS
                    and n not in statsmod.SAMPLED_SECTIONS])
    results = []
    engine = None
    starts = None
    for name in names:
        if amap != STANDARD and name in statsmod.STANDARD_ONLY:
            results.append({"name": name, "title": f"{name} (not applicable)",
                            "markdown": f"_This section applies to 3n+1 only;"
                                        f" skipped for {amap.name}._",
                            "data": {}})
            continue
        try:
            if name in statsmod.SECTIONS:
                results.append(statsmod.SECTIONS[name](conn))
            elif (name in statsmod.SAMPLED_SECTIONS
                  or name in statsmod.OPT_IN_SAMPLED):
                if engine is None:
                    engine = CollatzEngine(amap=amap)
                    starts = statsmod.sample_starts(conn, sample, seed)
                fn = (statsmod.SAMPLED_SECTIONS.get(name)
                      or statsmod.OPT_IN_SAMPLED[name])
                results.append(fn(engine, starts))
            elif name in statsmod.HYBRID_SECTIONS:
                # full-scan sections: never part of 'all', opt-in by name
                results.append(statsmod.HYBRID_SECTIONS[name](conn))
            else:
                print(f"warning: unknown section '{name}' skipped",
                      file=sys.stderr)
        except Exception as exc:  # keep the report alive if one section fails
            print(f"warning: section '{name}' failed: {exc}", file=sys.stderr)
            results.append({"name": name, "title": f"{name} (failed)",
                            "markdown": f"_This section failed: {exc}_",
                            "data": {}})
    return results


def cmd_stats(args) -> int:
    conn = _require_db(args.db, args.amap)
    if conn is None:
        return 1
    results = _collect_sections(conn, args.sections, args.sample, args.seed,
                                args.amap)
    for r in results:
        print(f"\n{'=' * 70}\n{r['title']}\n{'=' * 70}")
        print(r["markdown"])
    return 0


def cmd_records(args) -> int:
    conn = _require_db(args.db)
    if conn is None:
        return 1
    r = statsmod.record_setters(conn, top=args.top)
    print(r["markdown"])
    return 0
def cmd_report(args) -> int:
    conn = _require_db(args.db, args.amap)
    if conn is None:
        return 1
    print("computing statistics...", file=sys.stderr)
    results = _collect_sections(conn, args.sections, args.sample, args.seed,
                                args.amap)
    chart_paths = []
    real_paths = []
    if not args.no_charts:
        try:
            from . import charts
            print("rendering charts...", file=sys.stderr)
            real_paths = charts.generate_all(conn, results, args.charts_dir)
            # embed paths relative to the report's directory for portability
            rel_dir = os.path.relpath(args.charts_dir,
                                      os.path.dirname(os.path.abspath(args.output))
                                      or ".")
            chart_paths = [os.path.join(rel_dir, os.path.basename(p))
                           for p in real_paths]
        except Exception as exc:
            print(f"charts skipped: {exc}", file=sys.stderr)
    from . import report as reportmod
    out_dir = os.path.dirname(os.path.abspath(args.output))
    os.makedirs(out_dir, exist_ok=True)
    path = reportmod.write_report(args.output, results, args.db, chart_paths)
    print(f"report written to {path}")
    for p in (real_paths if not args.no_charts else []):
        print(f"chart written to {p}")
    return 0


def cmd_import_csv(args) -> int:
    """Import the legacy collatz_data.csv (start_number,total_steps,...).

    Fills in rows that are not already in the database; existing rows are
    kept (they may carry extra fields the CSV lacks)."""
    if not os.path.exists(args.csv_path):
        print(f"error: no such file: {args.csv_path}", file=sys.stderr)
        return 1
    conn = open_db(args.db)
    t0 = time.time()
    rows = []
    done = 0
    header_skipped = False

    def flush():
        nonlocal rows, done
        if not rows:
            return
        # INSERT OR IGNORE: rows already computed locally (which carry extra
        # fields the legacy CSV lacks) are preserved; the import fills gaps.
        conn.executemany(
            "INSERT OR IGNORE INTO sequences"
            "(start, steps, peak, peak_index, odd_steps, glide, guard_hit)"
            " VALUES (?, ?, ?, NULL, ?, NULL, NULL)", rows)
        conn.commit()
        done += len(rows)
        rows = []
        elapsed = time.time() - t0
        rate = done / elapsed if elapsed else 0
        print(f"\r  imported {done:,} rows ({rate:,.0f} rows/s)", end="",
              flush=True)

    with open(args.csv_path, newline="") as fh:
        reader = csv.reader(fh)
        for fields in reader:
            if not fields:
                continue
            if not header_skipped:
                header_skipped = True
                if fields[0].strip().lower().startswith("start"):
                    continue
            if args.limit is not None and done + len(rows) >= args.limit:
                break
            # legacy schemas: 3 columns (start, steps, peak) or 5 columns
            start = int(fields[0])
            steps = int(fields[1])
            peak = int(fields[2])
            odd = int(fields[3]) if len(fields) > 3 and fields[3] != "" else None
            rows.append((start, steps, peak, odd))
            if len(rows) >= args.batch_size:
                flush()
    flush()
    if done:
        hi = conn.execute("SELECT MAX(start) FROM sequences").fetchone()[0]
        nxt = int(get_meta(conn, "next_number", "1") or 1)
        if hi is not None and nxt <= hi:
            set_meta(conn, "next_number", hi + 1)
        conn.commit()
    print(f"\ndone: {done:,} rows imported in {time.time() - t0:.1f}s "
          f"-> {args.db}")
    return 0


def cmd_export_csv(args) -> int:
    conn = _require_db(args.db)
    if conn is None:
        return 1
    sql = ("SELECT start, steps, peak, odd_steps,"
           " steps - odd_steps AS even_steps, glide,"
           " CASE WHEN guard_hit IS NULL THEN 'resolved'"
           " ELSE 'guard_exceeded' END AS status FROM sequences")
    conds, params = [], []
    if args.start is not None:
        conds.append("start >= ?")
        params.append(args.start)
    if args.end is not None:
        conds.append("start <= ?")
        params.append(args.end)
    if conds:
        sql += " WHERE " + " AND ".join(conds)
    sql += " ORDER BY start"
    cur = conn.execute(sql, params)
    written = 0
    with open(args.csv_path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["start_number", "total_steps", "peak_value",
                    "odd_steps", "even_steps", "glide", "status"])
        while True:
            batch = cur.fetchmany(100_000)
            if not batch:
                break
            w.writerows(batch)
            written += len(batch)
    print(f"exported {written:,} rows to {args.csv_path}")
    return 0


def cmd_bench(args) -> int:
    engine = CollatzEngine(cache_bound=args.cache_bound)
    t0 = time.time()
    n = args.start
    steps_total = 0
    while n <= args.end:
        steps_total += engine.compute(n).steps
        n += 1
    elapsed = time.time() - t0
    count = args.end - args.start + 1
    print(f"computed {count:,} trajectories in {elapsed:.2f}s "
          f"({count / elapsed:,.0f} numbers/s, "
          f"cache hits {engine.cache_hits:,})")
    print(f"checksum of total steps: {steps_total:,}")
    return 0


def cmd_compact(args) -> int:
    """Losslessly compact the database and prove nothing was lost."""
    if not os.path.exists(args.db):
        print(f"error: no database at {args.db}", file=sys.stderr)
        return 1
    size_before = os.path.getsize(args.db)
    conn = open_db(args.db)
    print("checksumming before compaction (full scan)...", file=sys.stderr)
    before = schema_checksum(conn)
    print("compacting (rewrite + VACUUM)...", file=sys.stderr)
    result = compact_sequences(conn, drop_steps_index=args.drop_steps_index)
    after = schema_checksum(conn)

    print(f"\ndatabase      : {args.db}")
    print(f"size          : {size_before / 1e9:,.2f} GB -> "
          f"{os.path.getsize(args.db) / 1e9:,.2f} GB "
          f"({100 * (1 - os.path.getsize(args.db) / size_before):.1f}% smaller)")
    print(f"schema        : {'migrated to compact' if result['migrated'] else 'already compact'}"
          f"{' + steps index dropped' if result['drop_steps_index'] else ''}")
    print(f"rows          : {after['count']:,}")
    for key in before:
        mark = "OK " if before[key] == after[key] else "DIFF"
        print(f"  [{mark}] {key}: {before[key]:,} -> {after[key]:,}")
    if before == after:
        print("\nverification: all aggregates identical - no data lost.")
        return 0
    print("\nVERIFICATION FAILED - aggregates differ, investigate before "
          "deleting anything!")
    return 1


def cmd_dashboard(args) -> int:
    from . import dashboard as dashmod
    conn = _require_db(args.db)
    if conn is None:
        return 1
    dashmod.run_dashboard(conn, target=args.target, interval=args.interval,
                          once=args.once, db_path=args.db)
    return 0


def cmd_export_trajectories(args) -> int:
    from . import export as exportmod
    if args.start < 1 or args.end < args.start:
        print("error: invalid range", file=sys.stderr)
        return 1
    conn = None
    if args.from_visits:
        conn = _require_db(args.db)
        if conn is None:
            return 1
    print(f"exporting trajectories {args.start:,}..{args.end:,} "
          f"to {args.output} ...", file=sys.stderr)
    info = exportmod.export_trajectories(
        args.output, args.start, args.end,
        fmt=args.format, from_visits=args.from_visits, conn=conn,
        max_steps=args.max_steps, batch_rows=args.batch_rows)
    print(f"done: {info['rows']:,} trajectory rows -> {info['path']} "
          f"({info['size'] / 1e6:,.1f} MB)")
    return 0


def cmd_serve(args) -> int:
    from . import web as webmod
    conn = _require_db(args.db)
    if conn is None:
        return 1
    conn.close()
    charts = args.charts_dir if os.path.isdir(args.charts_dir) else None
    webmod.serve(args.db, host=args.host, port=args.port, charts_dir=charts)
    return 0


def cmd_plan(args) -> int:
    from .distributed import plan_ranges
    ranges = plan_ranges(args.start, args.end, args.machines)
    total = args.end - args.start + 1
    print(f"distributed scan plan: {args.start:,} - {args.end:,} "
          f"({total:,} numbers in {len(ranges)} shards)\n")
    for i, (lo, hi) in enumerate(ranges, 1):
        if args.machine is not None and i != args.machine:
            continue
        print(f"shard {i}/{len(ranges)}: {lo:,} - {hi:,} ({hi - lo + 1:,} numbers)")
        print(f"    collatzlab run --db collatz_shard_{i}.db "
              f"--start {lo} --end {hi} --workers {args.workers}")
    if args.machine is None:
        names = " ".join(f"collatz_shard_{i}.db"
                         for i in range(1, len(ranges) + 1))
        print("\nwhen every shard is finished, gather them on one machine:")
        print(f"    collatzlab merge --into collatz_lab.db {names}")
        print("    collatzlab gaps --db collatz_lab.db    # verify coverage")
    return 0


def cmd_merge(args) -> int:
    from .distributed import merge_shards
    print(f"merging {len(args.shards)} shard(s) into {args.into} ...")
    report = merge_shards(args.into, args.shards,
                          include_visits=args.include_visits)
    total_new = 0
    for s in report["shards"]:
        total_new += s["inserted"]
        extra = (f", {s['visits_inserted']:,} visits" if report["visits"]
                 else "")
        print(f"  {os.path.basename(s['path'])}: {s['rows']:,} rows -> "
              f"{s['inserted']:,} new, {s['skipped']:,} already present{extra}")
    c = report["checksum"]
    print(f"\nmaster rows: {c['count']:,} ({total_new:,} added by this merge)")
    print(f"checksum: count={c['count']:,} sum_steps={c['sum_steps']:,} "
          f"peak_mod1={c['peak_mod1']:,}")
    print("verify coverage with: collatzlab gaps --db " + args.into)
    return 0


def cmd_gaps(args) -> int:
    from .distributed import find_gaps
    conn = _require_db(args.db)
    if conn is None:
        return 1
    lo, hi = start_bounds(conn)
    if lo is None:
        print("database is empty - nothing logged yet")
        return 0
    gaps = find_gaps(conn)
    if not gaps:
        print(f"coverage complete: {lo:,} - {hi:,} (no gaps)")
        return 0
    print(f"coverage: {lo:,} - {hi:,} with {len(gaps)} gap(s):")
    for glo, ghi in gaps:
        print(f"  {glo:,} - {ghi:,}  ({ghi - glo + 1:,} numbers missing)")
    return 1


def cmd_bulk_scan(args) -> int:
    from .bulk import bulk_scan
    if args.start < 1 or args.end < args.start:
        print("error: invalid range", file=sys.stderr)
        return 1
    info = bulk_scan(args.out, args.start, args.end,
                     backend=args.backend, max_steps=args.max_steps)
    dev = f" on {info['device']}" if info["device"] else ""
    print(f"bulk-scan[{info['backend']}{dev}]: {info['rows']:,} rows -> "
          f"{info['path']} ({info['size'] / 1e6:,.1f} MB) in "
          f"{info['elapsed']:.2f}s ({info['rate']:,.0f} rows/s)")
    return 0


def cmd_bulk_import(args) -> int:
    from .bulk import bulk_import
    if not os.path.exists(args.packed):
        print(f"error: no such file: {args.packed}", file=sys.stderr)
        return 1
    info = bulk_import(args.db, args.packed, batch_rows=args.batch_rows,
                       replace=not args.ignore_existing)
    print(f"bulk-import: {info['rows']:,} rows -> {info['db']} in "
          f"{info['elapsed']:.2f}s ({info['rate']:,.0f} rows/s)")
    return 0


def cmd_bulk_pipeline(args) -> int:
    from .bulk import bulk_pipeline
    if args.start < 1 or args.end < args.start:
        print("error: invalid range", file=sys.stderr)
        return 1
    info = bulk_pipeline(args.db, args.start, args.end,
                         chunk_rows=args.chunk_rows, backend=args.backend,
                         workdir=args.workdir)
    for c in info["chunks"]:
        s, i = c["scan"], c["import"]
        print(f"chunk {c['start']:,}..{c['end']:,}: "
              f"scan {s['rate']:,.0f} rows/s ({s['backend']}), "
              f"import {i['rate']:,.0f} rows/s")
    print(f"bulk-pipeline: {info['rows']:,} rows -> {info['db']} in "
          f"{info['elapsed']:.2f}s ({info['rate']:,.0f} rows/s)")
    return 0


def cmd_bulk_bench(args) -> int:
    import tempfile
    from .bulk import bulk_import, bulk_scan
    from .runner import run_range
    from .storage import open_db, schema_checksum
    if args.start < 1 or args.end < args.start:
        print("error: invalid range", file=sys.stderr)
        return 1
    n = args.end - args.start + 1
    tmp = tempfile.mkdtemp(prefix="collatzlab-bulk-")
    std_db = os.path.join(tmp, "standard.db")
    bulk_db = os.path.join(tmp, "bulk.db")
    packed = os.path.join(tmp, "scan.bin")

    t0 = time.time()
    conn = open_db(std_db)
    run_range(conn, args.start, args.end, progress=False)
    conn.close()
    std_t = time.time() - t0

    scan = bulk_scan(packed, args.start, args.end, backend=args.backend)
    imp = bulk_import(bulk_db, packed)
    bulk_t = scan["elapsed"] + imp["elapsed"]

    c_std = schema_checksum(open_db(std_db))
    c_bulk = schema_checksum(open_db(bulk_db))
    identical = c_std == c_bulk

    print(f"bulk-bench: {n:,} numbers ({args.start:,} - {args.end:,})\n")
    print(f"  standard scan (compute + insert) : {std_t:6.2f}s "
          f"({n / std_t:,.0f} rows/s)")
    print(f"  bulk-scan    (compute + pack)    : {scan['elapsed']:6.2f}s "
          f"({scan['rate']:,.0f} rows/s)")
    print(f"  bulk-import  (pack -> sqlite)    : {imp['elapsed']:6.2f}s "
          f"({imp['rate']:,.0f} rows/s)")
    print(f"  bulk pipeline total              : {bulk_t:6.2f}s "
          f"({n / bulk_t:,.0f} rows/s)")
    print(f"\n  output checksums identical: {identical}")
    if not identical:
        print("  VERIFICATION FAILED - pipelines disagree!")
        return 1
    dev = scan.get("device")
    print(f"  kernel backend: {scan['backend']}"
          + (f" on {dev}" if dev else ""))
    print("  (the bulk-scan stage is what a GPU accelerates; the import")
    print("   stage is the same measured fast path on every backend)")
    return 0
