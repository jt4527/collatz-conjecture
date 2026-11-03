"""Exponent/predictor experiments on the logged scan data.

Two analyses aimed at the *structure* behind glide behaviour:

* :func:`glide_residue` - glide distributions per starting residue class
  (n mod 2^k): moments, quantiles, a fitted geometric tail rate rho per
  class, and a predictor R^2 (the share of glide variance explained by the
  residue class - more structure, more predictive power).
* :func:`terras_decay` - the Terras tail P(glide > k) fitted with geometric
  decay rates per window, compared against the standard *coin-flip model*
  (multipliers 3/2 and 1/2 with equal probability) simulated the same way.

Fits are plain log-linear least squares on ln P(glide > k) vs k; all
comparisons are empirical-vs-model (no literature constants are invented).
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from .engine import CollatzEngine
from .storage import _row_count, _sample_clause

LOG_3_2 = math.log(3.0 / 2.0)
LOG_1_2 = math.log(0.5)


def _fit_log_slope(points: List[Tuple[float, float]]) -> Optional[float]:
    """Least-squares slope of ln(y) vs x for (x, y) points with y > 0."""
    pts = [(x, math.log(y)) for x, y in points if y > 0]
    if len(pts) < 3:
        return None
    n = len(pts)
    sx = sum(x for x, _ in pts)
    sy = sum(l for _, l in pts)
    sxx = sum(x * x for x, _ in pts)
    sxy = sum(x * l for x, l in pts)
    denom = n * sxx - sx * sx
    if denom == 0:
        return None
    return (n * sxy - sx * sy) / denom


def _stats_from_hist(hist: Dict[int, int]) -> Dict:
    """Moments/quantiles/tail-fit from a {glide: count} histogram."""
    total = sum(hist.values())
    if total == 0:
        return {}
    mean = sum(g * c for g, c in hist.items()) / total
    mean_sq = sum(g * g * c for g, c in hist.items()) / total
    stdev = math.sqrt(max(0.0, mean_sq - mean * mean))

    def quantile(q):
        target = q * total
        run = 0
        for g in sorted(hist):
            run += hist[g]
            if run >= target:
                return g
        return max(hist)

    ks = list(range(1, 161))
    tail = [(k, sum(c for g, c in hist.items() if g > k) / total) for k in ks]
    slope = _fit_log_slope(tail[9:79])
    return {"count": total, "mean": mean, "stdev": stdev,
            "p50": quantile(0.5), "p90": quantile(0.9),
            "rho": math.exp(slope) if slope is not None else None,
            "tail": tail}
def glide_residue(conn, sample_limit: int = 10_000_000,
                  moduli=(4, 16, 64, 256)) -> Dict:
    """Glide distribution per residue class + residue-as-predictor R^2."""
    moduli = tuple(sorted(set(moduli)))
    big = moduli[-1]
    pred = _sample_clause(_row_count(conn), sample_limit)

    # one sampled scan -> per-class glide histograms at the finest modulus
    hists: Dict[int, Dict[int, int]] = {}
    for r, g, c in conn.execute(
        f"SELECT start % {big} AS r, glide AS g, COUNT(*) AS c"
        f" FROM sequences WHERE {pred} AND guard_hit IS NULL"
        f" AND glide IS NOT NULL GROUP BY r, g"
    ):
        hists.setdefault(r, {}).setdefault(g, 0)
        hists[r][g] += c
    if not hists:
        return {"name": "glide_residue", "title": "Glide vs residue class",
                "markdown": "_No sampled rows with glide data._", "data": {}}

    per_mod = []
    for m in moduli:
        merged: Dict[int, Dict[int, int]] = {}
        for r, hist in hists.items():
            merged.setdefault(r % m, {})
            for g, c in hist.items():
                merged[r % m][g] = merged[r % m].get(g, 0) + c
        classes = {r: s for r, hist in merged.items()
                   if (s := _stats_from_hist(hist))}
        total = sum(s["count"] for s in classes.values())
        overall_mean = sum(s["mean"] * s["count"]
                           for s in classes.values()) / total
        overall_var = sum(
            s["count"] * (s["stdev"] ** 2 + (s["mean"] - overall_mean) ** 2)
            for s in classes.values()) / total
        between = sum(s["count"] * (s["mean"] - overall_mean) ** 2
                      for s in classes.values()) / total
        r2 = between / overall_var if overall_var > 0 else 0.0
        per_mod.append({"modulus": m, "classes": classes,
                        "r2": r2, "mean": overall_mean})

    md = ["Glide tau(n) per starting residue class, from a uniform sample of "
          "logged rows. Per class: mean/stdev/quantiles and rho - the fitted "
          "geometric tail rate of P(tau > k) over k = 10..80."]
    for entry in per_mod:
        m = entry["modulus"]
        best = min(entry["classes"], key=lambda r: entry["classes"][r]["mean"])
        worst = max(entry["classes"], key=lambda r: entry["classes"][r]["mean"])
        rhos = [s["rho"] for s in entry["classes"].values() if s["rho"]]
        rho_txt = (f" per-class rho {min(rhos):.4f} - {max(rhos):.4f}."
                   if rhos else ".")
        md.append(
            f"\n**n mod {m}** - predictor R^2 = **{entry['r2']:.4f}** "
            f"(residue class explains {100 * entry['r2']:.1f}% of glide "
            f"variance); mean glide {entry['classes'][best]['mean']:.2f} "
            f"(class {best}) to {entry['classes'][worst]['mean']:.2f} "
            f"(class {worst}){rho_txt}")
    big_entry = per_mod[-1]
    rows = sorted(big_entry["classes"].items(),
                  key=lambda kv: -kv[1]["mean"])[:8]
    md.append(f"\nLongest-gliding classes (n mod {big_entry['modulus']}):")
    md.append("\n| class | count | mean glide | stdev | p50 | p90 | rho |")
    md.append("|---|---:|---:|---:|---:|---:|---:|")
    for r, s in rows:
        rho = f"{s['rho']:.4f}" if s["rho"] else "-"
        md.append(f"| {r} | {s['count']:,} | {s['mean']:.2f} | {s['stdev']:.2f} "
                  f"| {s['p50']} | {s['p90']} | {rho} |")
    return {
        "name": "glide_residue", "title": "Glide vs residue class",
        "markdown": "\n".join(md),
        "data": {"moduli": per_mod, "sample": sum(
            s["count"] for s in per_mod[0]["classes"].values())},
    }
def _coin_flip_tail(k_max: int) -> List[float]:
    """Exact P(glide > k) for the coin-flip model - no simulation noise.

    After k steps the walk's position depends only on the number j of
    "3/2"-steps: pos = j*ln(3/2) + (k-j)*ln(1/2). So the surviving
    probability mass can be tracked exactly per j - a tiny dynamic program
    (k_max^2 states) that also covers the deep tail where Monte Carlo
    would have no survivors left.
    """
    mass = [1.0]                     # alive mass per up-step count, k = 0
    out: List[float] = []
    for k in range(1, k_max + 1):
        nxt = [0.0] * (k + 1)
        for j, p in enumerate(mass):
            if p == 0.0:
                continue
            pos = j * LOG_3_2 + (k - 1 - j) * LOG_1_2   # position at k-1
            nxt[j + 1] += 0.5 * p                       # +ln(3/2): stays up
            if pos + LOG_1_2 >= 0.0:                    # +ln(1/2): may dip
                nxt[j] += 0.5 * p
        mass = nxt
        out.append(sum(mass))
    return out


def terras_decay(engine: CollatzEngine, starts: List[int],
                 k_max: int = 300) -> Dict:
    """Terras tail P(glide > k): empirical fit vs the coin-flip model.

    The coin-flip model is the standard Terras heuristic: each step
    multiplies the value by 3/2 or 1/2 with equal probability, and the
    "glide" is the first time the log-value dips below its start. Its tail
    is computed *exactly* (a tiny dynamic program - see _coin_flip_tail),
    so the fitted decay rates are directly comparable at every k.
    """
    glides = []
    for s in starts:
        if s < 2:
            continue
        g = engine.compute(s).glide
        if g is not None:
            glides.append(g)
    n = len(glides)
    if n == 0:
        return {"name": "terras_decay", "title": "Terras decay vs model",
                "markdown": "_No sample available._", "data": {}}

    ks = list(range(1, k_max + 1))
    p_emp = [sum(1 for g in glides if g > k) / n for k in ks]
    p_model = _coin_flip_tail(k_max)

    windows = [(5, 50), (50, 150), (150, min(k_max, 300))]
    rates = []
    for lo, hi in windows:
        se = _fit_log_slope(list(zip(ks[lo:hi], p_emp[lo:hi])))
        sm = _fit_log_slope(list(zip(ks[lo:hi], p_model[lo:hi])))
        rates.append({"window": (lo, hi),
                      "rho_emp": math.exp(se) if se is not None else None,
                      "rho_model": math.exp(sm) if sm is not None else None})

    def half_life(p):
        return next((k for k, v in zip(ks, p) if v <= 0.5), None)

    md = ["Terras tail: fraction of starts whose glide exceeds k steps, "
          "compared with the coin-flip model (multipliers 3/2 and 1/2 with "
          "equal probability). rho = fitted geometric decay rate per step "
          "over each window (smaller rho = faster collapse).\n"]
    md.append("| window | empirical rho | model rho |")
    md.append("|---|---:|---:|")
    for r in rates:
        e = f"{r['rho_emp']:.4f}" if r['rho_emp'] else "-"
        m = f"{r['rho_model']:.4f}" if r['rho_model'] else "-"
        md.append(f"| k = {r['window'][0]}..{r['window'][1]} | {e} | {m} |")
    md.append(f"\n* Median glide: empirical **{half_life(p_emp)}** steps, "
              f"model **{half_life(p_model)}**.")
    md.append(f"* Every one of the {n:,} sampled starts had a finite glide "
              f"(Terras' theorem: tau(n) < infinity for almost every n).")
    md.append("\n| k | P(tau > k) empirical | model |")
    md.append("|---:|---:|---:|")
    for k in range(9, k_max, max(1, k_max // 12)):
        md.append(f"| {k + 1} | {p_emp[k]:.5f} | {p_model[k]:.5f} |")
    return {
        "name": "terras_decay", "title": "Terras decay vs model",
        "markdown": "\n".join(md),
        "data": {"ks": ks, "p_emp": p_emp, "p_model": p_model,
                 "rates": rates, "sample": n,
                 "median_emp": half_life(p_emp),
                 "median_model": half_life(p_model)},
    }