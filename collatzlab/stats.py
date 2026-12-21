"""Statistical analyses relevant to the Collatz (3n+1) conjecture.

Each analysis function returns a dict with:
  name     - short section key
  title    - human-readable title
  markdown - ready-to-render markdown body (tables, findings)
  data     - plain data used by the chart generator / further tooling

Analyses that need full trajectories (Terras profile, Syracuse drift) are
computed on a random sample of starting numbers via the engine; everything
else is aggregated with SQL over the logged ``sequences`` table.
"""
from __future__ import annotations

import math
import random
import sqlite3
from typing import Dict, List

from .engine import CollatzEngine
from .experiments import (champion_extremes, class_walk_population,  # noqa: F401
                          cycle_basins, map_comparison,
                          class_walk_validation,
                          cycle_gaps,
                          cycle_nearmiss, cycle_theory,
                          glide_residue,
                          residue_spectrum,
                          tail_decomposition, terras_decay,
                          walk_validation)
from .storage import _row_count, _sample_clause, start_bounds

# Above this row count, some expensive aggregations sample instead of
# scanning everything (results are then clearly labelled as sampled).
EXPENSIVE_SCAN_LIMIT = 5_000_000

BENFORD_EXPECTED = [math.log10(1.0 + 1.0 / d) for d in range(1, 10)]


def overview(conn) -> Dict:
    row = conn.execute(
        """
        SELECT COUNT(*)                          AS n,
               MIN(start)                        AS min_start,
               MAX(start)                        AS max_start,
               SUM(guard_hit IS NULL)            AS resolved,
               SUM(guard_hit IS NOT NULL)        AS guard_hits,
               SUM(steps)                        AS total_steps,
               AVG(steps)                        AS mean_steps,
               AVG(steps * steps)                AS mean_sq_steps,
               MIN(steps)                        AS min_steps,
               MAX(steps)                        AS max_steps,
               SUM(odd_steps)                    AS total_odd,
               SUM(steps - odd_steps)            AS total_even,
               AVG(peak * 1.0 / start)           AS mean_peak_ratio,
               MAX(peak)                         AS max_peak,
               AVG(glide)                        AS mean_glide
          FROM sequences
        """
    ).fetchone()
    n = row["n"] or 0
    if n == 0:
        return {"name": "overview", "title": "Overview",
                "markdown": "_No data logged yet._", "data": {}}

    mean = row["mean_steps"] or 0.0
    mean_sq = row["mean_sq_steps"] or 0.0
    stdev = math.sqrt(max(0.0, mean_sq - mean * mean))
    steps_max_start = conn.execute(
        "SELECT start FROM sequences WHERE steps = ? LIMIT 1", (row["max_steps"],)
    ).fetchone()
    peak_max_start = conn.execute(
        "SELECT start FROM sequences WHERE peak = ? LIMIT 1", (row["max_peak"],)
    ).fetchone()

    quantile_note = ""
    quantiles = {}
    if n <= EXPENSIVE_SCAN_LIMIT:
        for label, frac in (("p10", .10), ("p25", .25), ("p50", .50),
                            ("p75", .75), ("p90", .90)):
            off = int(n * frac)
            r = conn.execute(
                "SELECT steps FROM sequences WHERE guard_hit IS NULL"
                " ORDER BY steps LIMIT 1 OFFSET ?", (off,)
            ).fetchone()
            quantiles[label] = r["steps"] if r else None
    else:
        quantile_note = (f" (quantiles skipped: {n:,} rows exceeds the "
                         f"{EXPENSIVE_SCAN_LIMIT:,} row limit for exact order statistics)")

    odd_frac = (row["total_odd"] / (row["total_odd"] + row["total_even"])
                if (row["total_odd"] or 0) + (row["total_even"] or 0) else 0.0)

    md = f"""\
**Numbers analysed:** {n:,} (start range {row['min_start']:,} - {row['max_start']:,})
**Resolved (reached 1):** {row['resolved']:,} &nbsp;|&nbsp; **Guard-exceeded (potential counterexample):** {row['guard_hits']:,}

| metric | total steps | mean | stdev | min | max |
|---|---:|---:|---:|---:|---:|
| stopping time | {row['total_steps']:,} | {mean:.2f} | {stdev:.2f} | {row['min_steps']} | {row['max_steps']} |

* Longest trajectory: **n = {steps_max_start['start']:,}** with {row['max_steps']:,} steps.
* Highest value reached: **{row['max_peak']:,}** (from n = {peak_max_start['start']:,}).
* Mean peak excursion (peak / start): **{row['mean_peak_ratio']:.3f}x**.
* Odd steps over all trajectories: **{row['total_odd']:,}** ({odd_frac:.4%} of all steps) - a coin-flip mix would give 50%.
* Mean glide (steps to first drop below start): **{(row['mean_glide'] or 0):.2f}**.
* Quantiles of stopping time: {quantiles or quantile_note}.
"""
    return {
        "name": "overview", "title": "Overview", "markdown": md,
        "data": {
            "n": n, "min_start": row["min_start"], "max_start": row["max_start"],
            "resolved": row["resolved"], "guard_hits": row["guard_hits"],
            "mean_steps": mean, "stdev_steps": stdev, "max_steps": row["max_steps"],
            "mean_peak_ratio": row["mean_peak_ratio"], "odd_fraction": odd_frac,
            "quantiles": quantiles,
        },
    }
def record_setters(conn, top: int = 15) -> Dict:
    """Numbers that set new records for stopping time and for peak value.

    One streaming pass over the table in start order with running maxima
    (O(1) memory - the window-function version materializes far too much
    at billions of rows).  Semantics match the window query exactly: a
    row is a stopping-time champion when its steps exceed every earlier
    row's (the running max includes guarded rows) and it is itself
    unguarded.
    """
    champs = []
    peak_champs = []
    max_steps = max_peak = -1
    for start, steps, peak, guard in conn.execute(
            "SELECT start, steps, peak, guard_hit FROM sequences"
            " ORDER BY start"):
        if guard is None and steps > max_steps:
            champs.append((start, steps))
        if steps > max_steps:
            max_steps = steps
        if peak > max_peak:
            peak_champs.append((start, peak))
            max_peak = peak

    def table(rows, label):
        show = rows[-top:]
        lines = [f"| # | start n | {label} |", "|---:|---:|---:|"]
        for i, (a, v) in enumerate(show, start=max(1, len(rows) - top + 1)):
            lines.append(f"| {i} | {a:,} | {v:,} |")
        return "\n".join(lines)

    md = f"""\
**Stopping-time champions** (start numbers setting a new record total
stopping time): **{len(champs):,}** found. Last {min(top, len(champs))}:

{table(champs, 'total steps')}

**Peak champions** (start numbers reaching a new maximum value):
**{len(peak_champs):,}** found. Last {min(top, len(peak_champs))}:

{table(peak_champs, 'peak value')}

If the conjecture is true, the stopping-time champions are the "hardest"
numbers - each takes longer than every smaller start.
"""
    return {
        "name": "records", "title": "Record setters (champions)", "markdown": md,
        "data": {
            "stopping_time": champs,
            "peak": peak_champs,
            "top": top,
        },
    }


def distribution(conn, bins: int = 24) -> Dict:
    row = conn.execute(
        "SELECT MIN(steps) AS lo, MAX(steps) AS hi, COUNT(*) AS n"
        " FROM sequences WHERE guard_hit IS NULL"
    ).fetchone()
    if not row["n"]:
        return {"name": "distribution", "title": "Distributions",
                "markdown": "_No resolved trajectories logged._", "data": {}}
    lo, hi = row["lo"], row["hi"]
    width = max(1, math.ceil((hi - lo + 1) / bins))

    # Histogram: aggregate per distinct stopping time (served in order by
    # idx_sequences_steps, so no giant temp sort), then fold into bins here.
    counts = [0] * bins
    centers = [lo + (b + 0.5) * width for b in range(bins)]
    for r in conn.execute(
        "SELECT steps, COUNT(*) AS c FROM sequences"
        " WHERE guard_hit IS NULL GROUP BY steps ORDER BY steps"
    ):
        b = min(bins - 1, (r["steps"] - lo) // width)
        counts[b] += r["c"]

    # Expression group-bys: sample on very large tables to keep temp
    # structures small; exact below EXPENSIVE_SCAN_LIMIT.
    pred = _sample_clause(_row_count(conn), EXPENSIVE_SCAN_LIMIT)
    sampled = pred != "1=1"
    ratio_hist = conn.execute(
        f"SELECT MIN(CAST(peak * 10.0 / start AS INTEGER), 60) AS b,"
        f" COUNT(*) AS c FROM sequences WHERE {pred} GROUP BY b ORDER BY b"
    ).fetchall()
    ratio_counts = [r["c"] for r in ratio_hist]
    ratio_edges = [r["b"] for r in ratio_hist]

    peak_means = conn.execute(
        f"SELECT (steps - {lo}) / {width} AS b, AVG(peak * 1.0 / start) AS m"
        f" FROM sequences WHERE guard_hit IS NULL AND {pred}"
        f" GROUP BY b ORDER BY b"
    ).fetchall()

    sample_note = (f" (peak-ratio rows sampled)" if sampled else "")
    occupied = [b for b in range(bins) if counts[b]]
    md = f"""\
Stopping times span **{lo} - {hi}** steps (bin width {width}).

| stopping time bin | count |
|---|---:|
""" + "\n".join(
        f"| {int(centers[b] - width / 2)} - {int(centers[b] + width / 2)} | {counts[b]:,} |"
        for b in occupied
    ) + "\n\n" + (
        "Peak excursion ratio (peak / start) in tenths, capped at 6.0x+"
        f"{sample_note}: "
        + ", ".join(f"{e / 10:.1f}x: {c:,}" for e, c in zip(ratio_edges, ratio_counts))
    )
    return {
        "name": "distribution", "title": "Distributions", "markdown": md,
        "data": {
            "hist_centers": [centers[b] for b in occupied],
            "hist_counts": [counts[b] for b in occupied],
            "hist_width": width,
            "ratio_edges": ratio_edges, "ratio_counts": ratio_counts,
            "peak_ratio_by_bin": [(r["b"], r["m"]) for r in peak_means],
        },
    }
def parity_summary(conn) -> Dict:
    """Odd/even mix of all logged trajectories (the parity structure)."""
    row = conn.execute(
        """
        SELECT SUM(odd_steps) AS so, SUM(steps - odd_steps) AS se,
               AVG(odd_steps * 1.0 / steps) AS mean_ratio,
               MIN(odd_steps * 1.0 / steps) AS min_ratio,
               MAX(odd_steps * 1.0 / steps) AS max_ratio,
               AVG(odd_steps) AS mean_odd,
               AVG(steps - odd_steps) AS mean_even
          FROM sequences WHERE steps > 0
        """
    ).fetchone()
    total = (row["so"] or 0) + (row["se"] or 0)
    if total == 0:
        return {"name": "parity", "title": "Parity structure",
                "markdown": "_No data logged yet._", "data": {}}
    overall = row["so"] / total
    md = f"""\
Across all logged steps: **{row['so']:,} odd** (3n+1) vs **{row['se']:,} even**
(halving) operations - odd fraction **{overall:.4f}**.

* Mean odd-fraction per trajectory: **{(row['mean_ratio'] or 0):.4f}**
  (min {row['min_ratio']:.4f}, max {row['max_ratio']:.4f}).
* Mean odd / even steps per trajectory: **{(row['mean_odd'] or 0):.2f} / {(row['mean_even'] or 0):.2f}**.

Every odd step is followed by at least one halving (3n+1 is even), so a
trajectory is a sequence of "odd bursts" separated by halving runs. The
observed odd fraction below 0.5 is the statistical shadow of the conjecture's
downward drift: each 3n+1 is (on average) more than paid for by halvings.
"""
    return {
        "name": "parity", "title": "Parity structure", "markdown": md,
        "data": {"odd_total": row["so"], "even_total": row["se"],
                 "odd_fraction": overall, "mean_ratio": row["mean_ratio"]},
    }


def residue_classes(conn, moduli=(4, 8, 16, 64, 256)) -> Dict:
    """Mean stopping time by starting residue class n mod 2^k.

    Aggregates once at the largest modulus, then folds exact statistics for
    the smaller moduli in Python (a residue mod m is determined by the
    residue mod any multiple of m) - one grouped scan instead of one per
    modulus.
    """
    moduli = tuple(sorted(set(moduli)))
    big = moduli[-1]
    base = []
    for r in conn.execute(
        "SELECT start % ? AS r, COUNT(*) AS c, AVG(steps) AS mean,"
        " MAX(steps) AS mx FROM sequences WHERE guard_hit IS NULL"
        " GROUP BY r ORDER BY r",
        (big,),
    ):
        base.append((r["r"], r["c"], r["mean"], r["mx"]))
    if not base:
        return {"name": "residue", "title": "Residue classes (n mod 2^k)",
                "markdown": "_No resolved trajectories logged._", "data": {}}

    out = []
    md_parts = []
    overall = conn.execute(
        "SELECT AVG(steps) FROM sequences WHERE guard_hit IS NULL"
    ).fetchone()[0] or 0.0
    for m in moduli:
        if m == big:
            means = base
        else:
            agg = {}
            for r, c, mean, mx in base:
                k = r % m
                if k in agg:
                    c0, s0, mx0 = agg[k]
                    agg[k] = (c0 + c, s0 + c * mean, max(mx0, mx))
                else:
                    agg[k] = (c, c * mean, mx)
            means = [(k, c, s / c, mx) for k, (c, s, mx) in sorted(agg.items())]
        lo = min(x[2] for x in means)
        hi = max(x[2] for x in means)
        spread = (hi - lo) / overall if overall else 0.0
        out.append({"modulus": m, "classes": means, "spread": spread})
        md_parts.append(
            f"* **n mod {m}**: mean stopping time ranges {lo:.1f} - {hi:.1f} "
            f"across {len(means)} classes (spread {spread:.1%} of overall mean) - "
            f"best class {min(means, key=lambda x: x[2])[0]}, "
            f"worst class {max(means, key=lambda x: x[2])[0]}."
        )
    md = ("Mean total stopping time depends on the starting residue mod 2^k - "
          "a well-known structure in the data (smaller residues do more work):\n\n"
          + "\n".join(md_parts))
    return {"name": "residue", "title": "Residue classes (n mod 2^k)",
            "markdown": md, "data": {"moduli": out}}
def benford_law(conn, limit: int = EXPENSIVE_SCAN_LIMIT) -> Dict:
    """Leading-digit (Benford) analysis of peak values."""
    count = _row_count(conn)
    pred = _sample_clause(count, limit)
    sampled = pred != "1=1"
    rows = conn.execute(
        f"SELECT substr(CAST(peak AS TEXT), 1, 1) AS d, COUNT(*) AS c"
        f" FROM sequences WHERE {pred} GROUP BY d"
    ).fetchall()
    total = sum(r["c"] for r in rows)
    if total == 0:
        return {"name": "benford", "title": "Benford's law",
                "markdown": "_No data logged yet._", "data": {}}
    obs_map = {int(r["d"]): r["c"] for r in rows
               if r["d"] and r["d"].isdigit() and r["d"] != "0"}
    observed = [obs_map.get(d, 0) / total for d in range(1, 10)]
    chi2 = sum((o - e) ** 2 / e for o, e in zip(observed, BENFORD_EXPECTED)) * total
    mad = sum(abs(o - e) for o, e in zip(observed, BENFORD_EXPECTED)) / 9
    if mad < 0.006:
        verdict = "close conformity"
    elif mad < 0.012:
        verdict = "acceptable conformity"
    elif mad < 0.015:
        verdict = "marginal conformity"
    else:
        verdict = "non-conformity"
    sample_note = (f"sampled {total:,} of {count:,} rows" if sampled
                   else f"all {total:,} rows")
    md = f"""\
Leading digits of peak values ({sample_note}) vs Benford's law
P(d) = log10(1 + 1/d):

| digit | observed | Benford expected | deviation |
|---|---:|---:|---:|
""" + "\n".join(
        f"| {d} | {observed[d - 1]:.4f} | {BENFORD_EXPECTED[d - 1]:.4f} | "
        f"{observed[d - 1] - BENFORD_EXPECTED[d - 1]:+.4f} |"
        for d in range(1, 10)
    ) + f"""

* chi-squared: **{chi2:.1f}** (8 degrees of freedom; >15.5 rejects at p=0.05)
* mean absolute deviation: **{mad:.5f}** -> **{verdict}** (Nigrini thresholds)

Hailstone peaks mix scales almost multiplicatively, so Benford-like leading
digits are expected; a large chi-squared would point at structure that the
multiplicative heuristic misses.
"""
    return {
        "name": "benford", "title": "Benford's law (peak values)", "markdown": md,
        "data": {"observed": observed, "expected": BENFORD_EXPECTED,
                 "chi2": chi2, "mad": mad, "verdict": verdict,
                 "sampled": sampled, "n": total},
    }


def log_regression(conn) -> Dict:
    """Least-squares fit of stopping time against log2(start)."""
    row = conn.execute(
        """
        SELECT COUNT(*) AS n, SUM(log2(start)) AS sx, SUM(steps) AS sy,
               SUM(log2(start) * log2(start)) AS sxx,
               SUM(log2(start) * steps) AS sxy,
               SUM(steps * steps) AS syy
          FROM sequences WHERE guard_hit IS NULL AND start >= 2
        """
    ).fetchone()
    n = row["n"] or 0
    if n < 2:
        return {"name": "regression", "title": "Growth of stopping time",
                "markdown": "_Not enough data._", "data": {}}
    sx, sy = row["sx"], row["sy"]
    sxx, sxy, syy = row["sxx"], row["sxy"], row["syy"]
    denom = n * sxx - sx * sx
    slope = (n * sxy - sx * sy) / denom
    intercept = (sy - slope * sx) / n
    r_den = math.sqrt(max(1e-30, (n * sxx - sx * sx) * (n * syy - sy * sy)))
    r = (n * sxy - sx * sy) / r_den
    md = f"""\
Regressing total stopping time T(n) on log2(n) over **{n:,}** starts (n >= 2):

    T(n) ~ {slope:.3f} * log2(n) + {intercept:.2f}      (r^2 = {r * r:.4f})

* Slope **{slope:.3f}** steps per doubling of n (i.e. {slope / math.log(2):.3f}
  per unit ln n). Quantitative bounds (Krasikov-Lagarias style) predict
  T(n) grows like a constant times ln n.
* r^2 = {r * r:.4f}: stopping time is heavily scattered around the trend -
  residue structure and record-setters both push points off the line.
"""
    return {
        "name": "regression", "title": "Growth of stopping time", "markdown": md,
        "data": {"n": n, "slope": slope, "intercept": intercept, "r2": r * r},
    }
def terras_profile(engine: CollatzEngine, starts: List[int], k_max: int = 200) -> Dict:
    """Terras statistics: distribution of the glide tau(n).

    tau(n) is the first step at which the trajectory drops below its start.
    Terras proved tau(n) < infinity for almost every n (natural density);
    the empirical tail P(tau > k) - starts that have *not* yet dropped below
    their starting value after k steps - is the classic measurement.
    """
    not_yet = [0] * k_max
    used = 0
    for s in starts:
        if s < 2:
            continue
        used += 1
        glide = engine.compute(s).glide
        if glide is None:
            continue
        for k in range(k_max):
            if glide > k + 1:
                not_yet[k] += 1
    if used == 0:
        return {"name": "terras", "title": "Terras statistics",
                "markdown": "_No sample available._", "data": {}}
    fractions = [c / used for c in not_yet]
    k_half = next((k + 1 for k, f in enumerate(fractions) if f <= 0.5), None)
    md = f"""\
Sampled **{used:,}** starting numbers. For each step k, the fraction of
starts whose trajectory has **not** yet dropped below the starting value
(i.e. glide tau > k):

| step k | fraction not yet below start |
|---:|---:|
""" + "\n".join(
        f"| {k + 1} | {fractions[k]:.4f} |"
        for k in range(0, k_max, max(1, k_max // 10))
    ) + f"""

* After 1 step: {fractions[0]:.4f} still at or above start (every even start
  drops immediately by halving).
* Median glide: **{k_half} steps**.

Terras' theorem predicts this tail tends to 0 as k grows for almost all n;
the measured profile shows exactly that decay.
"""
    return {
        "name": "terras", "title": "Terras statistics (drop below start)",
        "markdown": md,
        "data": {"fractions": fractions, "k_max": k_max, "sample": used,
                 "k_half": k_half},
    }


def syracuse_drift(engine: CollatzEngine, starts: List[int],
                   max_odd_steps: int = 60) -> Dict:
    """Odd-only (Syracuse) compression and its multiplicative drift.

    Collapsing each "3n+1 then halvings" block into o -> (3o+1)/2^k, the
    conjecture says these multiplicative factors must on average shrink the
    value. The random heuristic predicts a geometric mean factor of 3/4 per
    odd step (E[log factor] = log(3) - 2*log(2) + small).
    """
    k_counts: Dict[int, int] = {}
    log_factors = []
    odd_total = 0
    for s in starts:
        if s < 2:
            continue
        v = s
        used = 0
        while v != 1 and used < max_odd_steps:
            if not (v & 1):
                v >>= 1
                continue
            prev = v
            v = 3 * v + 1
            k = 0
            while not (v & 1):
                v >>= 1
                k += 1
            k_counts[k] = k_counts.get(k, 0) + 1
            log_factors.append(math.log(v) - math.log(prev))
            odd_total += 1
            used += 1
    if not log_factors:
        return {"name": "syracuse", "title": "Syracuse drift",
                "markdown": "_No sample available._", "data": {}}
    geo = math.exp(sum(log_factors) / len(log_factors))
    mean_k = sum(k * c for k, c in k_counts.items()) / odd_total
    md = f"""\
Over **{odd_total:,}** odd steps from {len(starts):,} sampled starts, each
odd block o -> (3o+1)/2^k shrank the value by a geometric-mean factor of
**{geo:.4f}** (the "coin-flip" random heuristic predicts 0.7500).

* Mean halving-run length k after a 3n+1 step: **{mean_k:.3f}**.
* Distribution of k: """ + ", ".join(
        f"k={k}: {c:,} ({c / odd_total:.1%})" for k, c in sorted(k_counts.items())
    ) + """

* A geometric mean below 1 is the multiplicative downward drift that makes
  almost every trajectory collapse to 1; drift above 1 would hint at escape.
"""
    return {
        "name": "syracuse", "title": "Syracuse drift (odd-only compression)",
        "markdown": md,
        "data": {"geo_mean": geo, "k_counts": dict(sorted(k_counts.items())),
                 "mean_k": mean_k, "odd_total": odd_total,
                 "heuristic": 0.75},
    }


def sample_starts(conn, count: int = 20_000, seed: int = 42) -> List[int]:
    """Random starting numbers drawn from the logged range."""
    lo, hi = start_bounds(conn)
    if lo is None:
        lo, hi = 1, 10_000
    lo = max(2, lo)
    if hi < lo:
        hi = lo
    rng = random.Random(seed)
    k = min(count, hi - lo + 1)
    return sorted(rng.sample(range(lo, hi + 1), k))


def delay_records(conn, per_class: int = 3) -> Dict:
    """"Hardest numbers" by digit length (delay records per magnitude class).

    For every digit-length class, the starts with the largest total stopping
    time - the classic record table of the Collatz literature (e.g. 27, 97,
    6171, 77031, ...). Implementation note: small classes scan their
    (tiny) primary-key range; large classes let the steps index drive the
    order so no multi-gigabyte sort is ever needed.
    """
    bounds_lo, hi_all = start_bounds(conn)
    if bounds_lo is None:
        return {"name": "delay_records", "title": "Delay records by digit length",
                "markdown": "_No data logged yet._", "data": {}}
    lo_all = bounds_lo

    by_class: Dict[int, list] = {}
    for d in range(len(str(lo_all)), len(str(hi_all)) + 1):
        clo = max(10 ** (d - 1), lo_all)
        chi = min(10 ** d - 1, hi_all)
        if chi < clo:
            continue
        if chi - clo + 1 <= 5_000_000:
            rows = conn.execute(
                "SELECT start, steps, peak FROM sequences"
                " WHERE start BETWEEN ? AND ? AND guard_hit IS NULL"
                " ORDER BY steps DESC, start ASC LIMIT ?",
                (clo, chi, per_class)).fetchall()
        else:
            try:
                rows = conn.execute(
                    "SELECT start, steps, peak FROM sequences"
                    " INDEXED BY idx_sequences_steps"
                    " WHERE start BETWEEN ? AND ? AND guard_hit IS NULL"
                    " ORDER BY steps DESC LIMIT ?",
                    (clo, chi, per_class * 4)).fetchall()
            except sqlite3.OperationalError:  # no steps index
                rows = conn.execute(
                    "SELECT start, steps, peak FROM sequences"
                    " WHERE start BETWEEN ? AND ? AND guard_hit IS NULL"
                    " ORDER BY steps DESC, start ASC LIMIT ?",
                    (clo, chi, per_class)).fetchall()
            rows = sorted(rows, key=lambda r: (-r["steps"], r["start"]))[:per_class]
        if rows:
            by_class[d] = [(r["start"], r["steps"], r["peak"]) for r in rows]

    if not by_class:
        return {"name": "delay_records", "title": "Delay records by digit length",
                "markdown": "_No resolved trajectories logged._", "data": {}}

    md_parts = []
    for d in sorted(by_class):
        entries = by_class[d]
        champ = entries[0]
        others = ", ".join(f"{s:,} ({st} steps)" for s, st, _ in entries[1:])
        md_parts.append(
            f"* **{d}-digit starts**: hardest is **n = {champ[0]:,}** with "
            f"**{champ[1]:,} steps** (peak {champ[2]:,})"
            + (f" - runners-up: {others}" if others else "")
        )
    md = ("The hardest number for each magnitude class - each sets a new "
          "record for total stopping time at its size:\n\n" + "\n".join(md_parts))
    return {
        "name": "delay_records", "title": "Delay records by digit length",
        "markdown": md, "data": {"per_class": per_class, "classes": by_class},
    }


SECTIONS = {
    "overview": overview,
    "records": record_setters,
    "delay_records": delay_records,
    "distribution": distribution,
    "parity": parity_summary,
    "residue": residue_classes,
    "benford": benford_law,
    "regression": log_regression,
    "glide_residue": glide_residue,
    "champion_extremes": champion_extremes,
    "cycle_basins": cycle_basins,
}
# Trajectory-sampling sections are wired up by the CLI (they need an engine).
SAMPLED_SECTIONS = {
    "terras": terras_profile,
    "terras_decay": terras_decay,
    "syracuse": syracuse_drift,
    "tail_decomposition": tail_decomposition,
    "cycle_nearmiss": cycle_nearmiss,
    "cycle_theory": cycle_theory,
    "cycle_gaps": cycle_gaps,
    "walk_validation": walk_validation,
    "class_walk_validation": class_walk_validation,
    "residue_spectrum": residue_spectrum,
}
# Full-scan sections: named explicitly only (they read every logged row,
# so they are deliberately excluded from the default "all" set).
# Sampled sections that are expensive (several full model DPs): named
# explicitly only, never part of "all".
OPT_IN_SAMPLED = {
    "map_comparison": map_comparison,
}
# Sections whose arithmetic or theory is specific to 3n+1; for other maps
# they are reported as not applicable instead of being run.
STANDARD_ONLY = {"syracuse", "cycle_nearmiss", "cycle_theory", "cycle_gaps",
                 "class_walk_population"}
HYBRID_SECTIONS = {
    "class_walk_population": class_walk_population,
}




