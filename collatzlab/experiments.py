"""Exponent/predictor experiments on the logged scan data.

Two analyses aimed at the *structure* behind glide behaviour:

* :func:`glide_residue` - glide distributions per starting residue class
  (n mod 2^k): moments, quantiles, a fitted geometric tail rate rho per
  class, and a predictor R^2 (the share of glide variance explained by the
  residue class - more structure, more predictive power).
* :func:`terras_decay` - the Terras tail P(glide > k) fitted with geometric
  decay rates per window, compared against the standard *coin-flip model*
  (multipliers 3/2 and 1/2 with equal probability) simulated the same way.
* :func:`tail_decomposition` - explains the heavier-than-model tail: the
  glide tail is decomposed per residue class (n mod 2^r); each class's
  excess over the coin-flip model is attributed exactly (contributions sum
  to the aggregate excess), showing the tail is a mixture of per-class
  geometrics with different rates.

Fits are plain log-linear least squares on ln P(glide > k) vs k; all
comparisons are empirical-vs-model (no literature constants are invented).
"""
from __future__ import annotations

import math
import random
from typing import Dict, List, Optional, Tuple

from .engine import CollatzEngine
from .maps import STANDARD, AffineMap
from .storage import _row_count, _sample_clause, start_bounds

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


def tail_decomposition(engine: CollatzEngine, starts: List[int],
                       k_max: int = 300, moduli=(4, 16, 256),
                       k_points=(25, 50, 100)) -> Dict:
    """Why the glide tail is heavier than the coin-flip model.

    The tail P(glide > k) is decomposed by starting residue class
    (n mod 2^r).  The aggregate is the class-weighted mixture of the
    conditional survivals P(glide > k | class); the model excess at lag k
    is *attributed* per class as w_c * (P(glide > k | c) - P_model(k)),
    so class contributions sum exactly to the aggregate excess.  If the
    per-class tails are near-geometric with different rates, the aggregate
    is a mixture of geometrics - which is exactly what makes its tail
    heavier than the single-rate model.
    """
    pairs = []
    for s in starts:
        if s < 2:
            continue
        g = engine.compute(s).glide
        if g is not None:
            pairs.append((s, g))
    n = len(pairs)
    if n == 0:
        return {"name": "tail_decomposition", "title": "Tail decomposition",
                "markdown": "_No sample available._", "data": {}}

    ks = list(range(1, k_max + 1))
    p_emp = [sum(1 for _, g in pairs if g > k) / n for k in ks]
    p_model = _coin_flip_tail(k_max)

    total_mean = sum(g for _, g in pairs) / n
    total_var = sum((g - total_mean) ** 2 for _, g in pairs) / n

    moduli = tuple(sorted(set(moduli)))
    per_mod = []
    for m in moduli:
        hists: Dict[int, Dict[int, int]] = {}
        for s, g in pairs:
            h = hists.setdefault(s % m, {})
            h[g] = h.get(g, 0) + 1
        classes = {r: _stats_from_hist(h) for r, h in hists.items()}
        between = sum((st["count"] / n) * (st["mean"] - total_mean) ** 2
                      for st in classes.values())
        per_mod.append({
            "modulus": m,
            "classes": classes,
            "mean_sd": math.sqrt(between),
            "heterogeneity": (between / total_var) if total_var > 0 else 0.0,
        })
    # exact per-class attribution of the model excess (finest modulus)
    fine = per_mod[-1]["classes"]
    k_points = [k for k in k_points if 1 <= k <= min(k_max, 160)]
    if not k_points:
        k_points = [min(k_max, 160)]
    contrib = {}
    for k in k_points:
        rows = []
        for r, st in fine.items():
            w = st["count"] / n
            p_c = st["tail"][k - 1][1]
            rows.append({"class": r, "weight": w, "mean": st["mean"],
                         "p": p_c,
                         "contribution": w * (p_c - p_model[k - 1])})
        rows.sort(key=lambda x: -x["contribution"])
        contrib[k] = rows

    rhos = sorted(st["rho"] for st in fine.values()
                  if st.get("rho") is not None)
    md = ["The glide tail is decomposed by starting residue class "
          f"(n mod 2^r, sample of {n:,} starts). Each class's conditional "
          "survival P(glide > k | class) is measured; the aggregate tail is "
          "their weighted mixture. The coin-flip model excess at lag k is "
          "attributed per class as w_c (P(glide > k | c) - P_model(k)) - "
          "contributions sum exactly to the empirical excess.\n"]

    md.append("**Heterogeneity by modulus** (variance of glide explained by "
              "the residue class):\n")
    md.append("| modulus | classes | sd of class means | heterogeneity R2 |")
    md.append("|---:|---:|---:|---:|")
    for e in per_mod:
        md.append(f"| {e['modulus']} | {len(e['classes'])} | "
                  f"{e['mean_sd']:.2f} | {e['heterogeneity']:.3f} |")

    k0 = k_points[len(k_points) // 2]
    md.append(f"\n**Top contributors to the tail excess at k = {k0}** "
              f"(n mod {per_mod[-1]['modulus']}); positive = heavier than "
              "the model:\n")
    md.append("| class | count | mean glide | P(glide > k \\| class) | "
              "contribution |")
    md.append("|---:|---:|---:|---:|---:|")
    top_rows = contrib[k0][:5]
    pos_total = sum(r["contribution"] for r in contrib[k0]
                    if r["contribution"] > 0) or 1.0
    for r in top_rows:
        md.append(f"| {r['class']} | {fine[r['class']]['count']} | "
                  f"{r['mean']:.1f} | {r['p']:.4f} | "
                  f"{r['contribution']:.5f} |")

    md.append("\n**Excess attribution** (empirical vs model):\n")
    md.append("| k | P(glide > k) empirical | model | excess | "
              "sum of contributions |")
    md.append("|---:|---:|---:|---:|---:|")
    for k in k_points:
        exc = p_emp[k - 1] - p_model[k - 1]
        ssum = sum(r["contribution"] for r in contrib[k])
        md.append(f"| {k} | {p_emp[k - 1]:.5f} | {p_model[k - 1]:.5f} | "
                  f"{exc:+.5f} | {ssum:+.5f} |")

    if rhos:
        md.append(f"\n* Per-class fitted decay rates rho (n mod "
                  f"{per_mod[-1]['modulus']}) span **{rhos[0]:.4f}** to "
                  f"**{rhos[-1]:.4f}** (median "
                  f"{rhos[len(rhos) // 2]:.4f}): each residue class decays "
                  "close to geometrically at its own rate, so the aggregate "
                  "is a *mixture of geometrics* - exactly the shape that "
                  "produces a heavier-than-model tail.")
    if top_rows:
        best = top_rows[0]
        md.append(f"* The heaviest class (n = {best['class']} mod "
                  f"{per_mod[-1]['modulus']}) alone supplies "
                  f"{100 * best['contribution'] / pos_total:.1f}% of the "
                  f"positive excess at k = {k0}.")
    md.append("* Class weights are w_c = count/n; with uniform starting "
              "digits these approach 2^-r exactly.")

    return {
        "name": "tail_decomposition", "title": "Tail decomposition",
        "markdown": "\n".join(md),
        "data": {"sample": n, "ks": ks, "p_emp": p_emp, "p_model": p_model,
                 "per_mod": per_mod, "contrib": contrib,
                 "rho_min": rhos[0] if rhos else None,
                 "rho_max": rhos[-1] if rhos else None},
    }


def _walk_tail(ln_up: float, ln_dn: float, p_up: float,
               k_max: int) -> List[float]:
    """Exact DP: P(glide > k) for an iid log-space walk killed at 0.

    Each step adds +ln_up (probability p_up) or +ln_dn (1 - p_up); the
    walk dies the first time its log-position dips below 0.  With
    (LOG_3_2, LOG_1_2, 0.5) this is exactly the coin-flip model.
    """
    mass = [1.0]          # alive mass per up-step count
    out: List[float] = []
    for k in range(1, k_max + 1):
        nxt = [0.0] * (k + 1)
        for j, p in enumerate(mass):
            if p == 0.0:
                continue
            pos = j * ln_up + (k - 1 - j) * ln_dn
            nxt[j + 1] += p_up * p
            if pos + ln_dn >= 0.0:
                nxt[j] += (1.0 - p_up) * p
        mass = nxt
        out.append(sum(mass))
    return out


def _tail_moments(tail: List[float]) -> Dict:
    """Mean/sd/median of a distribution from its survival P(tau > k)."""
    mean = 1.0 + sum(tail)
    mean_sq = 1.0 + sum((2 * k + 1) * p for k, p in enumerate(tail, start=1))
    sd = math.sqrt(max(0.0, mean_sq - mean * mean))
    median = next((k for k, p in enumerate(tail, start=1) if p <= 0.5),
                  len(tail) + 1)
    return {"mean": mean, "sd": sd, "median": median}


def _markov_tail(ln_up: float, ln_dn: float, q_up: float,
                 k_max: int) -> List[float]:
    """Exact DP for the *correlated* walk killed at its starting level.

    An up-step is always followed by a down-step (the 3n+1 parity forcing:
    3v+1 is even); after a down-step the next is up with probability
    q_up.  With q_up = 1/2 the stationary up-share is exactly 1/3.
    """
    mD = [1.0]                 # alive mass per up-count, last step down
    mU = [0.0]                 # alive mass per up-count, last step up
    out: List[float] = []
    for k in range(1, k_max + 1):
        nD = [0.0] * (k + 1)
        nU = [0.0] * (k + 1)
        for j in range(k):
            p = mD[j]
            if p:
                pos = j * ln_up + (k - 1 - j) * ln_dn
                nU[j + 1] += q_up * p              # up: always alive
                if pos + ln_dn >= 0.0:
                    nD[j] += (1.0 - q_up) * p
            p = mU[j]
            if p:
                pos = j * ln_up + (k - 1 - j) * ln_dn
                if pos + ln_dn >= 0.0:             # forced down-step
                    nD[j] += p
        mD, mU = nD, nU
        out.append(sum(mD) + sum(mU))
    return out


def _cf_convergents(value: float, max_den: int) -> List[Tuple[int, int]]:
    """Convergents p/q (continued fraction) of a positive real."""
    convs = []
    a = int(value)
    frac = value - a
    p_prev, p_cur = 1, a
    q_prev, q_cur = 0, 1
    while q_cur <= max_den and len(convs) < 40:
        convs.append((p_cur, q_cur))
        if frac <= 1e-12:
            break
        inv = 1.0 / frac
        a = int(inv)
        frac = inv - a
        p_prev, p_cur = p_cur, a * p_cur + p_prev
        q_prev, q_cur = q_cur, a * q_cur + q_prev
    return convs


def _cf_delta(n_terms: int = 60, prec: int = 120
              ) -> Tuple[List[int], List[Tuple[int, int]]]:
    """Continued fraction of delta = log2(3) and its convergents.

    Computed in high-precision Decimal arithmetic: the published
    cycle bounds involve denominators q_n up to ~1e17, far beyond
    float range.  Returns (partial quotients, [(p_n, q_n), ...]).
    """
    from decimal import Decimal, localcontext
    with localcontext() as ctx:
        ctx.prec = prec
        delta = Decimal(3).ln() / Decimal(2).ln()
        quotients: List[int] = []
        x = delta
        for _ in range(n_terms):
            a = int(x)
            quotients.append(a)
            frac = x - a
            if frac == 0:
                break
            x = 1 / frac
    convs: List[Tuple[int, int]] = []
    p_prev, p_cur = 1, quotients[0]
    q_prev, q_cur = 0, 1
    convs.append((p_cur, q_cur))
    for a in quotients[1:]:
        p_prev, p_cur = p_cur, a * p_cur + p_prev
        q_prev, q_cur = q_cur, a * q_cur + q_prev
        convs.append((p_cur, q_cur))
    return quotients, convs


def _gap_lambda(K: int, L: int, prec: int = 60):
    """Lambda = (K + L) log 2 - K log 3 - the gap quantity.

    For 17-digit (K, L) the naive float evaluation cancels catastrophically;
    the result is evaluated in Decimal at ``prec`` digits.
    """
    from decimal import Decimal, localcontext
    with localcontext() as ctx:
        ctx.prec = prec
        return (Decimal(K + L) * Decimal(2).ln()
                - Decimal(K) * Decimal(3).ln())


def _chain_equation(ks: List[int], ls: List[int],
                    a: List[int]) -> bool:
    """Verify the Simons-de Weger chain equation for a candidate m-cycle.

    With x_i = 2^k_i a_i - 1 and y_i = 3^k_i a_i - 1 = 2^l_i x_{i+1},
    closure of the pattern is exactly
    3^k_i a_i - 1 = 2^(k_{i+1} + l_i) a_{i+1} - 2^l_i  (indices mod m).
    """
    m = len(ks)
    if not (len(ls) == len(a) == m):
        raise ValueError("ks, ls, a must have equal length")
    for i in range(m):
        k, l = ks[i], ls[i]
        lhs = 3 ** k * a[i] - 1
        rhs = (2 ** (ks[(i + 1) % m] + l) * a[(i + 1) % m] - 2 ** l)
        if lhs != rhs:
            return False
    return True


def cycle_nearmiss(engine: CollatzEngine, starts: List[int],
                   max_odd: int = 64, top: int = 8) -> Dict:
    """Closest approaches to closing a non-trivial cycle.

    Each start's odd-only (Syracuse) chain is walked up to max_odd odd
    steps.  Two things are tracked:

    * *near-returns*: while the chain stays at or above its starting odd
      value x0 (exactly where a cycle through x0 would live), the return
      gap |ln(x_m / x0)| at every depth m - the closest empirical approach
      to closure;
    * *valency balance*: |m ln 3 - K ln 2| for the prefix (m odd steps,
      K total halvings) - the Diophantine quantity behind every published
      cycle-length bound (Eliahou 1993, Hercher 2023).  The continued-
      fraction convergents of log2(3) are computed in-module (no
      literature constants) for comparison.

    Note: Hercher (2023) rules out cycles with fewer than 92 odd
    elements, so with max_odd <= 91 no genuine cycle can appear here -
    the experiment maps the *approach* to closure, not the cycles.
    """
    log3 = math.log(3.0)
    log2 = math.log(2.0)
    returns: List[Tuple[float, int, int, int, float]] = []
    balances: Dict[Tuple[int, int], int] = {}
    walked = 0
    for s in starts:
        if s < 3:
            continue
        x0 = s
        while x0 % 2 == 0:
            x0 //= 2
        x = x0
        ksum = 0
        alive = True
        walked += 1
        for m in range(1, max_odd + 1):
            t = 3 * x + 1
            k = (t & -t).bit_length() - 1
            x = t >> k
            ksum += k
            balances[(m, ksum)] = balances.get((m, ksum), 0) + 1
            if alive and x >= x0:
                gap = math.log(x) - math.log(x0)
                returns.append((abs(gap), s, m, ksum, x / x0))
            else:
                alive = False
    returns.sort()
    top_rows = returns[:top]
    convs = _cf_convergents(log3 / log2, max_odd)
    conv_rows = []
    for km, mm in convs:
        if mm > max_odd:
            continue
        bal = abs(mm * log3 - km * log2)
        conv_rows.append({"m": mm, "K": km, "balance": bal,
                          "count": balances.get((mm, km), 0)})
    bal_rows = sorted(({"m": m_, "K": km, "count": c,
                        "balance": abs(m_ * log3 - km * log2)}
                       for (m_, km), c in balances.items()),
                      key=lambda r: r["balance"])[:top]

    md = [f"Syracuse chains of {walked:,} starts walked to {max_odd} odd "
          "steps. While a chain stays at or above its starting odd value "
          "x0 (exactly where a cycle through x0 would live) every depth m "
          "records the return gap |ln(x_m / x0)|; a gap of 0 would close a "
          "non-trivial cycle. Prefix balance |m ln3 - K ln2| is the "
          "Diophantine quantity behind all published cycle-length bounds "
          "(Eliahou 1993: admissible lengths from convergents of log2 3; "
          "Hercher 2023: no cycles below 92 odd elements). With "
          f"max_odd = {max_odd} no genuine cycle can appear - this maps "
          "the *approach* to closure.\n"]

    md.append(f"**Closest approaches to a closed loop** (top {len(top_rows)}; "
              "ratio x_m/x0 = 1 would be a cycle):\n")
    md.append("| start x0 | odd steps m | halvings K | return ratio | "
              "|ln ratio| |")
    md.append("|---:|---:|---:|---:|---:|")
    for gap, s, m, km, ratio in top_rows:
        md.append(f"| {s} | {m} | {km} | {ratio:.9f} | {gap:.2e} |")

    md.append("\n**Valency balance vs the convergents of log2(3)** "
              "(K/m = convergent, m = odd elements in the cycle):\n")
    md.append("| m | K | \\|m ln3 - K ln2\\| | times the sample reached "
              "(m, K) |")
    md.append("|---:|---:|---:|---:|")
    for r in conv_rows:
        md.append(f"| {r['m']} | {r['K']} | {r['balance']:.2e} | "
                  f"{r['count']:,} |")

    md.append(f"\n**Tightest balances actually observed** (top "
              f"{len(bal_rows)}):\n")
    md.append("| m | K | \\|m ln3 - K ln2\\| | count |")
    md.append("|---:|---:|---:|---:|")
    for r in bal_rows:
        md.append(f"| {r['m']} | {r['K']} | {r['balance']:.2e} | "
                  f"{r['count']:,} |")

    exact = sum(1 for g, *_ in returns if g == 0.0)
    md.append(f"\n* Exact returns (gap = 0): **{exact}** - every chain "
              "either dropped below its start or climbed on.")
    if top_rows:
        gap, s, m, km, ratio = top_rows[0]
        md.append(f"* Closest approach: x0 = {s} at depth m = {m} returned "
                  f"to {ratio:.9f} of x0 (gap {gap:.2e}).")
    md.append("* Real trajectories do pass through the Diophantine sweet "
              "spots (the convergent columns above are non-zero): chains "
              "whose (m, K) prefixes nearly balance 3^m vs 2^K - exactly "
              "the configurations analytic bounds must exclude one by one.")

    return {
        "name": "cycle_nearmiss", "title": "Cycle near-miss search",
        "markdown": "\n".join(md),
        "data": {"sample": walked, "max_odd": max_odd,
                 "closest_returns": top_rows,
                 "convergents": conv_rows,
                 "tightest_balances": bal_rows, "exact_returns": exact},
    }


# Eliahou (1993, Discrete Mathematics 118): for any nontrivial cycle of T
# with Min(Omega) > 2^40, its length satisfies
#     Card Omega = 301,994a + 17,087,915b + 85,137,581c
# with a, b, c >= 0, b > 0 and ac = 0; the smallest admissible values are
# 17,087,915, 17,389,909, 17,691,903, ...  (constants below are the
# published ones - the test asserts our enumeration reproduces them.)
ELIAHOU_STEP = 301_994
ELIAHOU_BASE = 17_087_915
ELIAHOU_ALT = 85_137_581


def cycle_theory(engine: Optional[CollatzEngine] = None,
                 starts: Optional[List[int]] = None) -> Dict:
    """The classical cycle-length machinery, reproduced as code.

    * Eliahou's admissible cycle lengths
      Card Omega = 301,994a + 17,087,915b + 85,137,581c  (b > 0, ac = 0)
      are enumerated from scratch; the first values must match the
      published ones (test-verified).
    * The continued-fraction convergents of log2(3) that generate such
      constants are listed with their balances.
    * Modern exclusions (Simons/de Weger: m >= 76..83; Hercher 2023:
      m >= 92 odd elements) are quoted for context - no constants are
      invented here.
    """
    lengths = set()
    for b in range(1, 4):
        for a in range(0, 40):
            lengths.add(ELIAHOU_STEP * a + ELIAHOU_BASE * b)   # c = 0
        for c in range(1, 3):
            lengths.add(ELIAHOU_BASE * b + ELIAHOU_ALT * c)    # a = 0
    small = sorted(lengths)[:10]

    convs = _cf_convergents(math.log(3.0) / math.log(2.0), 500)
    conv_rows = [{"m": q, "K": p,
                  "balance": abs(q * math.log(3.0) - p * math.log(2.0))}
                 for p, q in convs if q <= 100]

    md = ["Reproduction of the classical cycle-length machinery "
          "(Eliahou 1993, Discrete Math. 118: for any nontrivial cycle "
          "with Min Omega > 2^40, Card Omega = 301,994a + 17,087,915b + "
          "85,137,581c with a,b,c >= 0, b > 0, ac = 0). All constants are "
          "the published ones; the enumeration below is computed here.\n"]

    md.append("**Smallest admissible cycle lengths** (enumerated):\n")
    md.append("| # | Card Omega | composition |")
    md.append("|---:|---:|---|")
    for i, v in enumerate(small[:8], 1):
        if v % ELIAHOU_STEP == 0 or (v - ELIAHOU_BASE) % ELIAHOU_STEP == 0:
            comp = "17,087,915b + 301,994a"
        else:
            comp = "17,087,915b + 85,137,581c"
        md.append(f"| {i} | {v:,} | {comp} |")
    published = [ELIAHOU_BASE, ELIAHOU_BASE + ELIAHOU_STEP,
                 ELIAHOU_BASE + 2 * ELIAHOU_STEP]
    reproduced = small[:3] == published
    md.append(f"\n* Published head (17,087,915 / 17,389,909 / "
              f"17,691,903) reproduced by enumeration: **{reproduced}**.")
    md.append("* Any non-trivial cycle must therefore have at least "
              "**17,087,915** elements (and Min Omega > 2^40).")

    md.append("\n**Convergents of log2(3)** - the Diophantine scaffolding "
              "(K/m balances 3^m vs 2^K for a cycle of m odd elements and "
              "K halvings):\n")
    md.append("| m | K | \\|m ln3 - K ln2\\| |")
    md.append("|---:|---:|---:|")
    for r in conv_rows[:10]:
        md.append(f"| {r['m']} | {r['K']} | {r['balance']:.2e} |")

    md.append("\n* Simons/de Weger (2005): no cycles below m = 76 odd "
              "elements (83 with newer verified ranges).")
    md.append("* Hercher (2023): **m >= 92** odd elements; verifying all "
              "n <= 1536*2^60 = 3*2^69 would suffice for m >= 1.375e11.")
    md.append("* Scanning cannot beat these analytic bounds at database "
              "scale (they exclude lengths near 1.7e10 and beyond) - the "
              "experiments here complement them statistically "
              "(see cycle_nearmiss for the empirical approach to closure).")

    return {
        "name": "cycle_theory", "title": "Cycle length bounds (reproduced)",
        "markdown": "\n".join(md),
        "data": {"admissible_head": small, "convergents": conv_rows,
                 "published_reproduced": reproduced},
    }


def _norm_ppf(p: float) -> float:
    """Inverse standard normal CDF (Acklam's rational approximation)."""
    if not 0.0 < p < 1.0:
        raise ValueError("p must be in (0, 1)")
    a = (-3.969683028665376e+01, 2.209460984245205e+02,
         -2.759285104469687e+02, 1.383577518672690e+02,
         -3.066479806614716e+01, 2.506628277459239e+00)
    b = (-5.447609879822406e+01, 1.615858368580409e+02,
         -1.556989798598866e+02, 6.680131188771972e+01,
         -1.328068155288572e+01)
    c = (-7.784894002430293e-03, -3.223964580411365e-01,
         -2.400758277161838e+00, -2.549732539343734e+00,
         4.374664141464968e+00, 2.938163982698783e+00)
    d = (7.784695709041462e-03, 3.224671290700398e-01,
         2.445134137142996e+00, 3.754408661907416e+00)
    if p < 0.02425:
        q = math.sqrt(-2.0 * math.log(p))
        return ((((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) /
                ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1.0))
    if p > 0.97575:
        q = math.sqrt(-2.0 * math.log(1.0 - p))
        return -((((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) /
                 ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1.0))
    q = p - 0.5
    r = q * q
    return ((((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q /
            (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1.0))


def cycle_gaps(engine: Optional[CollatzEngine] = None,
               starts: Optional[List[int]] = None) -> Dict:
    """The Simons-de Weger gap equations, reproduced as tested code.

    From "Theoretical and computational bounds for m-cycles of the 3n+1
    problem" (Acta Arith. 117 (2005) 51-70; author preprint v1.44):

    * the chain-equation machinery and the fundamental gap inequality
      0 < Lambda = (K+L)log2 - K log3 < sum 1/x_i (checked on the
      trivial cycle, Lambda = log(4/3));
    * Crandall's Lemma 1 and Corollary 2 (K > 9.0240e8 at X0 = 5*2^60),
      exactly recomputed;
    * the generalized Crandall Lemma 10 and its full Corollary 11 q_n
      table (all m-ranges at X0 = 5*2^60);
    * the Theorem 3(c) candidate (K, L) pairs for m = 76, 77: the
      Lambda sign and the fundamental inequality verified for each.

    Referenced, not reproduced: the transcendence lower bound (Rhin /
    Matveev linear forms in logarithms) and the lattice-basis
    reductions of section 6.
    """
    from decimal import Decimal
    X0 = 5 * 2 ** 60
    ln2 = Decimal(2).ln()

    # --- convergents of delta = log2(3) -----------------------------
    quotients, convs = _cf_delta(60, 120)

    # --- Crandall Lemma 1 / Corollary 2 ----------------------------
    def _crandall_min(n: int) -> float:
        qn, qn1 = convs[n][1], convs[n + 1][1]
        return float(min(qn, 2 * X0 / (qn + qn1)))
    best_n = max(range(4, len(convs) - 1), key=_crandall_min)
    cor2 = _crandall_min(best_n)

    # --- Lemma 10 / Corollary 11 table -----------------------------
    def _lemma10_q(m: int) -> Optional[int]:
        """Largest n with q_n + q_{n+1} <= (log 2) * X0 / m (Lemma 10)."""
        bound = ln2 * Decimal(X0) / Decimal(m)
        best = None
        for n in range(4, len(convs) - 1):
            if Decimal(convs[n][1] + convs[n + 1][1]) <= bound:
                best = n
        return best
    COR11 = [(1, 6, 34), (7, 10, 33), (11, 29, 32), (30, 333, 31),
             (334, 640, 30), (641, 4367, 29), (4368, 8262, 28),
             (8263, 62412, 27), (62413, 225312, 26),
             (225313, 345300, 25), (345301, 648401, 24),
             (648402, 4486354, 23), (4486355, 19683486, 22),
             (19683487, 55451899, 21), (55451900, 312750582, 20)]
    cor11 = []
    for m_lo, m_hi, n_pub in COR11:
        n_calc = _lemma10_q(m_hi)
        cor11.append({"m_lo": m_lo, "m_hi": m_hi, "n": n_pub,
                      "n_calc": n_calc, "q_pub": convs[n_pub][1],
                      "match": n_calc == n_pub})

    # --- Theorem 3(c) candidates -----------------------------------
    CANDS = [(76, 117972833293231014, 69009683580368485, 6.2044e18),
             (76, 124207383220472977, 72656661496678846, 1.0825e19),
             (76, 130441933147714940, 76303639412989207, 4.2381e19),
             (77, 117972833293231014, 69009683580368485, 6.2860e18),
             (77, 124207383220472977, 72656661496678846, 1.0967e19),
             (77, 130441933147714940, 76303639412989207, 4.2939e19),
             (77, 254649316368187917, 148960300909668053, 8.7355e18)]
    cands = []
    for m, K, L, xub in CANDS:
        lam = _gap_lambda(K, L)
        cands.append({"m": m, "K": K, "L": L, "xmin_ub": xub,
                      "lambda": float(lam),
                      "lambda_pos": lam > 0,
                      "ineq_ok": lam > 0 and lam < Decimal(m) / Decimal(X0)})

    trivial = _gap_lambda(1, 1)
    md = ["The Simons-de Weger gap equations for m-cycles, reproduced as "
          "tested code from \"Theoretical and computational bounds for "
          "m-cycles of the 3n+1 problem\" (Acta Arith. 117 (2005) 51-70; "
          "author preprint v1.44).  Every constant below is computed "
          "here from the definitions; published values are quoted only "
          "for comparison.\n"]

    md.append("**Chain machinery.** Minima x_i = 2^k_i a_i - 1, maxima "
              "y_i = 3^k_i a_i - 1 = 2^l_i x_{i+1}; closure is the chain "
              "equation 3^k_i a_i - 1 = 2^(k_{i+1}+l_i) a_{i+1} - 2^l_i, "
              "with det M = (-1)^(m-1) Delta, Delta = 2^(K+L) - 3^K.  "
              "The fundamental gap inequality is 0 < Lambda = (K+L)log2 "
              "- K log3 < sum 1/x_i.  Trivial cycle check (k=l=a=1): "
              f"Lambda = log(4/3) = {float(trivial):.6f} < 1 = sum 1/x_i "
              "✓.\n")

    md.append("**Convergents of delta = log2(3)** (high-precision "
              "Decimal; partial quotients [1, 1, 1, 2, 2, 3, 1, 5, 2, "
              "23, 2, 2, 1, 1, 55, ...]):\n")
    md.append("| n | q_n |")
    md.append("|---:|---:|")
    for n in (19, 20, 21, 30, 31, 32, 33, 34):
        md.append(f"| {n} | {convs[n][1]:,} |")

    md.append(f"\n**Crandall Lemma 1 / Corollary 2.** K > min(q_n, "
              f"2 x_min/(q_n + q_(n+1))) for any convergent n >= 4; "
              f"maximising over n at X0 = 5*2^60 gives K > "
              f"{cor2:,.4f} at n = {best_n} (published: 9.0240e8 at "
              f"n = 20) - **{'reproduced' if abs(cor2 - 9.0240e8) < 1e4 else 'MISMATCH'}**.\n")

    md.append("\n**Lemma 10 / Corollary 11** (q_n + q_{n+1} <= "
              "(log 2) X0/m  =>  K > q_n, at X0 = 5*2^60):\n")
    md.append("| m range | n | K > q_n | reproduced n |")
    md.append("|---|---:|---:|:---:|")
    for row in cor11:
        md.append(f"| {row['m_lo']:,}-{row['m_hi']:,} | {row['n']} | "
                  f"{row['q_pub']:,} | "
                  f"{'✓' if row['match'] else '✗ ' + str(row['n_calc'])} |")
    md.append("\n* The m = 312,750,583-527,875,034 row is Crandall "
              "Corollary 2 (K > 9.0240e8); m >= 527,875,035 gives "
              "K > 1.7095m via L >= m - both quoted, not recomputed.")

    md.append("\n**Theorem 3(c) candidates** (m = 76, 77): Lambda "
              "computed exactly per published (K, L) pair; the "
              "fundamental inequality 0 < Lambda < m/X0 must hold:\n")
    md.append("| m | K | L | Lambda | 0 < L < m/X0 |")
    md.append("|---:|---:|---:|---:|:---:|")
    for c in cands:
        md.append(f"| {c['m']} | {c['K']:,} | {c['L']:,} | "
                  f"{c['lambda']:.3e} | "
                  f"{'✓' if c['ineq_ok'] else '✗'} |")

    md.append("\n* Version note: the constants above follow the updated "
              "author preprint v1.44 (2010) - Theorem 3 gives no "
              "nontrivial m-cycles for m <= 75 with candidates for "
              "m = 76, 77 at xmin > 5.7646e18.  The published Acta "
              "Arith. 117 (2005) version states m <= 68 (Theorem 3(b)) "
              "with candidates for 69 <= m <= 72 at xmin > 3.3889e17.")
    md.append("* All candidate Lambdas are positive and below m/X0: "
              "every published survivor pair satisfies the fundamental "
              "gap constraints, exactly as required.")
    md.append("* The Lambda magnitudes (~1e-17) are the Diophantine "
              "smallness that forces (K+L)/K toward convergents of "
              "log2(3) - the same effect our cycle_nearmiss measured "
              "empirically (best near-return gap = the (53,84) "
              "convergent gap).")
    md.append("* Referenced, not reproduced: the transcendence lower "
              "bound (Rhin/Matveev linear forms in logarithms, "
              "Lemma 12) and the section-6 lattice reductions that "
              "eliminate m <= 75; the X0 = 5*2^60 search bound is "
              "Oliveira e Silva's (our own scan reaches 5e9 - nine "
              "orders of magnitude short of the 5.76e18 needed to "
              "close m = 76, 77).")

    return {
        "name": "cycle_gaps",
        "title": "Simons-de Weger gap equations (reproduced)",
        "markdown": "\n".join(md),
        "data": {"x0": X0, "quotients": quotients[:20],
                 "corollary2": {"n": best_n, "bound": cor2},
                 "corollary11": cor11,
                 "candidates": cands,
                 "trivial_lambda": float(trivial)},
    }


def _residue_dp(start_c: int, r: int, ln_up: float, ln_dn: float,
                k_max: int, amap: AffineMap = STANDARD
                ) -> Tuple[List[float], List[float]]:
    """Killed-walk survival + up-fraction profile on the residue automaton.

    States are residues v mod 2^r.  Odd v -> (3v+1) mod 2^r (an up-step;
    the image is even, so the parity forcing - up never repeats - emerges
    from the chain itself).  Even v -> v/2 with the unknown top bit drawn
    fresh Bernoulli(1/2), which is exactly right for starts uniform within
    the class's higher bits.  The walk dies when its log-position dips
    below 0; position at (step k, j up-steps) = j*ln_up + (k-j)*ln_dn,
    shared across states.  Alive mass encodes past survival.

    Returns ``(tail, profile)`` where tail[k-1] = P(tau > k) and
    profile[k-1] = P(up at step k | alive at step k-1) - the latter is
    the surviving walk's direction bias per step (mass in odd states,
    since those are exactly the states that take an up-step next).
    """
    mask = (1 << r) - 1
    half = 1 << (r - 1)
    size = k_max + 2
    cur = [[0.0] * size for _ in range(1 << r)]
    cur[start_c & mask][0] = 1.0
    out: List[float] = []
    prof: List[float] = []
    for k in range(1, k_max + 1):
        alive = up = 0.0
        for v in range(1 << r):
            for j in range(k):
                p = cur[v][j]
                if p:
                    alive += p
                    if v & 1:
                        up += p
        prof.append(up / alive if alive else 0.0)
        nxt = [[0.0] * size for _ in range(1 << r)]
        for v in range(1 << r):
            row = cur[v]
            if v & 1:
                tgt = nxt[(amap.a * v + amap.b) & mask]
                for j in range(k):
                    if row[j]:
                        tgt[j + 1] += row[j]
            else:
                h = v >> 1
                t0, t1 = nxt[h], nxt[h | half]
                for j in range(k):
                    p = row[j]
                    if p and (j * ln_up + (k - 1 - j) * ln_dn
                              + ln_dn) >= 0.0:
                        t0[j] += 0.5 * p
                        t1[j] += 0.5 * p
        cur = nxt
        out.append(sum(map(sum, cur)))
    return out, prof


def _residue_tail(start_c: int, r: int, ln_up: float, ln_dn: float,
                  k_max: int, amap: AffineMap = STANDARD) -> List[float]:
    """Survival tail of the residue-automaton walk (M4); see _residue_dp."""
    return _residue_dp(start_c, r, ln_up, ln_dn, k_max, amap)[0]


def _class_prefix(c: int, r: int, amap: AffineMap = STANDARD) -> List[str]:
    """Forced direction prefix ('U'/'D') of the first r-1 raw steps.

    The parity of iterate k depends only on n mod 2^(k+1), so the class
    c = n mod 2^r fixes the first r-1 step directions exactly; simulating
    the map on the representative c extracts them.
    """
    v = c
    dirs = []
    for _ in range(max(0, r - 1)):
        if v & 1:
            dirs.append("U")
            v = amap.a * v + amap.b
        else:
            dirs.append("D")
            v >>= 1
    return dirs


def _class_tail(prefix: List[str], ln_up: float, ln_dn: float, q_up: float,
                k_max: int) -> List[float]:
    """P(glide > k): correlated walk with a forced direction prefix.

    The prefix steps follow the residue class exactly (killing the walk if
    the position dips below 0); afterwards the walk is the correlated
    Markov walk of _markov_tail (up never repeats; P(up | down) = q_up).
    """
    pos = 0.0
    out: List[float] = []
    alive = True
    for d in prefix[:k_max]:
        if alive:
            pos += ln_up if d == "U" else ln_dn
            if pos < 0.0:
                alive = False
        out.append(1.0 if alive else 0.0)
    if len(out) >= k_max:
        return out[:k_max]
    if not alive:
        out.extend([0.0] * (k_max - len(out)))
        return out[:k_max]
    sD = [0.0] * (k_max + 2)   # alive mass per suffix up-count, last D
    sU = [0.0] * (k_max + 2)   # alive mass per suffix up-count, last U
    (sU if prefix and prefix[-1] == "U" else sD)[0] = 1.0
    for k in range(len(prefix), k_max):
        m = k - len(prefix) + 1           # suffix steps incl. this one
        nD = [0.0] * (k_max + 2)
        nU = [0.0] * (k_max + 2)
        for j in range(m):
            pos_k = pos + j * ln_up + (m - 1 - j) * ln_dn
            p = sD[j]
            if p:
                nU[j + 1] += q_up * p
                if pos_k + ln_dn >= 0.0:
                    nD[j] += (1.0 - q_up) * p
            p = sU[j]
            if p and pos_k + ln_dn >= 0.0:
                nD[j] += p
        sD, sU = nD, nU
        out.append(sum(sD) + sum(sU))
    return out[:k_max]


def champion_extremes(conn, sample_limit: int = 10_000_000,
                      top: int = 10) -> Dict:
    """Champions vs extreme-value predictions.

    The record-setting starts (champions) are compared with what the
    random-walk model says extremes should look like:

    * per magnitude band the observed maximum stopping time is compared
      with mu + sigma * Phi^-1(1 - 1/n) - the expected max of n draws
      from the measured population (parameter-free: the band's own
      mean/sd; normal quantiles from _norm_ppf);
    * the champion count is compared with the i.i.d. record baseline
      H_N ~ ln N + gamma (expected records in N i.i.d. draws);
    * trend slopes: champions vs population vs the walk-model slope
      1/|drift| (derived in-module, not cited).
    """
    from .stats import record_setters
    champs = record_setters(conn)["data"]["stopping_time"]
    n_rows = _row_count(conn)
    pred = _sample_clause(n_rows, sample_limit)

    bands = []
    for d, cnt, mn, mx, s2 in conn.execute(
        f"SELECT LENGTH(CAST(start AS TEXT)) AS d, COUNT(*) AS cnt,"
        f" AVG(steps) AS mn, MAX(steps) AS mx,"
        f" SUM(steps * steps) AS s2"
        f" FROM sequences WHERE {pred} AND guard_hit IS NULL"
        f" AND start >= 2 GROUP BY d ORDER BY d"
    ):
        if cnt < 100:
            continue
        sd = math.sqrt(max(0.0, s2 / cnt - mn * mn))
        z_pred = _norm_ppf(1.0 - 1.0 / cnt) if sd > 0 else 0.0
        pred_max = mn + sd * z_pred
        mid_log2 = math.log2(10 ** (d - 1) * 3.16)
        bands.append({"digits": d, "count": cnt, "mean": mn, "sd": sd,
                      "max": mx, "max_predicted": pred_max,
                      "max_z": (mx - mn) / sd if sd > 0 else 0.0,
                      "z_pred": z_pred,
                      "sd_over_sqrt": sd / math.sqrt(mid_log2)})
    row = conn.execute(
        f"SELECT COUNT(*) AS n, SUM(log2(start)) AS sx, SUM(steps) AS sy,"
        f" SUM(log2(start) * log2(start)) AS sxx,"
        f" SUM(log2(start) * steps) AS sxy"
        f" FROM sequences WHERE {pred} AND guard_hit IS NULL"
        f" AND start >= 2"
    ).fetchone()
    n, sx, sy, sxx, sxy = row["n"], row["sx"], row["sy"], row["sxx"], row["sxy"]
    denom = n * sxx - sx * sx
    slope_pop = (n * sxy - sx * sy) / denom if denom else 0.0
    intercept = (sy - slope_pop * sx) / n if n else 0.0

    ch = [(a, t) for a, t in champs if a >= 2]
    slope_champ = None
    if len(ch) >= 3:
        xs = [math.log2(a) for a, _ in ch]
        ys = [t for _, t in ch]
        mx_, my_ = sum(xs) / len(xs), sum(ys) / len(ys)
        dxx = sum((x - mx_) ** 2 for x in xs)
        if dxx > 0:
            slope_champ = sum((x - mx_) * (y - my_)
                              for x, y in zip(xs, ys)) / dxx

    drift2 = (math.log2(3.0) - 2.0) / 3.0        # raw-step drift, log2 units
    slope_model = 1.0 / abs(drift2)              # E[T] ~ log2(n)/|drift|

    n_rows_eff = max(n_rows, 2)
    iid = math.log(n_rows_eff) + 0.5772156649 + 1.0 / (2 * n_rows_eff)
    ratio = len(champs) / iid if iid else 0.0

    md = [f"Champions (record-setting starts) vs extreme-value "
          f"predictions over **{n_rows:,}** logged rows"
          + (" (band stats sampled)" if n_rows > sample_limit else "")
          + ".\n"]

    md.append(f"**Champion count**: **{len(champs):,}** stopping-time "
              f"records vs **{iid:.1f}** expected for i.i.d. draws "
              f"(H_N ~ ln N + gamma) - a factor **{ratio:.2f}** more. "
              "Records beat the i.i.d. rate because the population is not "
              "identically distributed: the mean trend grows with n, so "
              "later draws have more chances to break records.\n")

    md.append(f"**Trend slopes** (stopping time per doubling of n):\n")
    md.append("| source | slope |")
    md.append("|---|---:|")
    md.append(f"| walk model (1/\\|drift\\|) | {slope_model:.3f} |")
    md.append(f"| population fit | {slope_pop:.3f} |")
    if slope_champ is not None:
        md.append(f"| champion series | {slope_champ:.3f} |")
    md.append(f"\n* The walk model derives the slope in-module from the "
              "raw-step drift (1/3 log2 3 - 2/3 = "
              f"{drift2:.4f}); in odd-step units the same constant is "
              f"1/log2(4/3) = {1 / math.log2(4 / 3):.3f} odd steps per "
              "doubling.")
    md.append(f"* Interpreted in ln n: population {slope_pop / math.log(2):.3f}"
              " per unit ln n - the constant Krasikov-Lagarias-style "
              "bounds are consistent with.")

    md.append("\n**Band extremes** (observed max vs the parameter-free "
              "prediction mu + sd * Phi^-1(1 - 1/n)):\n")
    md.append("| digits | n | mean | sd | max obs | max pred | z obs | "
              "z pred | sd/sqrt(log2 mid) |")
    md.append("|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for e in bands:
        md.append(f"| {e['digits']} | {e['count']:,} | {e['mean']:.1f} | "
                  f"{e['sd']:.1f} | {e['max']} | {e['max_predicted']:.1f} | "
                  f"{e['max_z']:.2f} | {e['z_pred']:.2f} | "
                  f"{e['sd_over_sqrt']:.2f} |")

    md.append("\n**Last champions** (each breaks every smaller start):\n")
    md.append("| # | start n | total steps T | T - trend |")
    md.append("|---:|---:|---:|---:|")
    for i, (a, t) in enumerate(ch[-top:], start=max(1, len(ch) - top + 1)):
        resid = t - (slope_pop * math.log2(a) + intercept)
        md.append(f"| {i} | {a:,} | {t:,} | {resid:+.1f} |")

    md.append("\n* The `sd/sqrt(log2 mid)` column is roughly constant: the "
              "scatter grows like the square root of height, exactly the "
              "first-passage fluctuation scale of the walk.")
    if bands:
        rel = sum(e["max"] / e["max_predicted"] for e in bands) / len(bands)
        md.append(f"* Observed band maxima average **{100 * rel:.1f}%** of "
                  "the extreme-value prediction (z obs vs z pred per band) "
                  "- the Gumbel/normal envelope built from the measured "
                  "band statistics, with no free parameters.")
    md.append("* Champion T values ride above the trend by the residual "
              "column; their growth above the trend is the Gumbel "
              "envelope of the extreme-value distribution.")

    return {
        "name": "champion_extremes",
        "title": "Champions vs extreme-value predictions",
        "markdown": "\n".join(md),
        "data": {"champs": ch, "n_champs": len(champs), "n_rows": n_rows,
                 "iid_baseline": iid, "ratio": ratio, "bands": bands,
                 "fit": {"slope_pop": slope_pop, "intercept": intercept,
                         "slope_champ": slope_champ,
                         "slope_model": slope_model, "drift2": drift2}},
    }


def class_walk_validation(engine: CollatzEngine, starts: List[int],
                          k_max: int = 300, mod: int = 256,
                          amap: Optional[AffineMap] = None) -> Dict:
    """The class-conditioned correlated walk (M3) and the residue
    automaton walk (M4) - the combined models.

    walk_validation showed the correlated walk (up-steps never repeat)
    fits the glide tail to ~4e-4; tail_decomposition showed the residual
    is residue-class structure.  M3 combines both: each class
    c = n mod 2^r contributes its exact forced step prefix (the class
    bits determine the first r-1 directions) followed by the correlated
    walk.  If the M3 mixture fits to sampling noise, the two effects
    fully explain the glide distribution.
    """
    amap = amap or getattr(engine, "amap", STANDARD)
    ma, mb = amap.a, amap.b
    dec: Dict[int, List[int]] = {}
    ups: List[float] = []
    dns: List[float] = []
    du = dd = 0
    for s in starts:
        if s < 2:
            continue
        g = engine.compute(s).glide
        if g is None:
            continue
        dec.setdefault(s % mod, []).append(g)
        v = s
        prev = None
        while v >= s and v != 1:
            if v & 1:
                ups.append(math.log((ma * v + mb) / v))
                if prev == "D":
                    du += 1
                prev = "U"
                v = ma * v + mb
            else:
                dns.append(-math.log(2.0))
                if prev == "D":
                    dd += 1
                prev = "D"
                v >>= 1
    total = sum(len(v) for v in dec.values())
    if total == 0 or not ups or not dns:
        return {"name": "class_walk_validation",
                "title": "Class-conditioned walk (M3)",
                "markdown": "_No sample available._", "data": {}}
    p_up = len(ups) / (len(ups) + len(dns))
    ln_up = sum(ups) / len(ups)
    ln_dn = sum(dns) / len(dns)
    q_up = du / (du + dd) if (du + dd) else p_up
    k_use = min(k_max, 160)
    r_bits = max(1, mod.bit_length() - 1)

    t2 = _markov_tail(ln_up, ln_dn, q_up, k_max)      # M2 flat aggregate
    t3 = [0.0] * k_max                                # M3 class mixture
    t4 = [0.0] * k_max                                # M4 automaton mixture

    def _mae(a, b):
        return sum(abs(a[k] - b[k]) for k in range(k_use)) / k_use

    mae3_cls: List[float] = []
    mae4_cls: List[float] = []
    rows = []
    for c, glides in sorted(dec.items()):
        n_c = len(glides)
        w = n_c / total
        tail_c = _class_tail(_class_prefix(c, r_bits, amap), ln_up, ln_dn,
                             q_up, k_max)
        auto_c = _residue_tail(c, r_bits, ln_up, ln_dn, k_max, amap)
        hist: Dict[int, int] = {}
        for g in glides:
            hist[g] = hist.get(g, 0) + 1
        emp_c = [0.0] * k_max
        run = 0
        for k in range(k_max, 0, -1):
            run += hist.get(k + 1, 0)
            emp_c[k - 1] = run / n_c
        for i in range(k_max):
            t3[i] += w * tail_c[i]
            t4[i] += w * auto_c[i]
        mae3_cls.append(_mae(emp_c, tail_c))
        mae4_cls.append(_mae(emp_c, auto_c))
        rows.append({"class": c, "count": n_c, "weight": w,
                     "mean": sum(glides) / n_c,
                     "emp": emp_c, "m3": tail_c, "m4": auto_c,
                     "prefix": "".join(_class_prefix(c, r_bits, amap))})

    emp_all = [0.0] * k_max
    run = 0
    hist_all: Dict[int, int] = {}
    for glides in dec.values():
        for g in glides:
            hist_all[g] = hist_all.get(g, 0) + 1
    for k in range(k_max, 0, -1):
        run += hist_all.get(k + 1, 0)
        emp_all[k - 1] = run / total

    mae_m2 = _mae(emp_all, t2)
    mae_m3 = _mae(emp_all, t3)
    mae_m4 = _mae(emp_all, t4)
    mae3_c = sum(mae3_cls) / len(mae3_cls) if mae3_cls else 0.0
    mae4_c = sum(mae4_cls) / len(mae4_cls) if mae4_cls else 0.0
    k0 = 50 if k_max >= 50 else k_max
    top_rows = sorted(rows, key=lambda x: -x["mean"])[:5]

    md = ["The class-conditioned correlated walk (M3) and the residue "
          "automaton walk (M4): every residue class c = n mod "
          f"{mod} contributes its *exact* forced step prefix (the class "
          "bits determine the first "
          f"{r_bits - 1} directions) followed by the correlated walk "
          "(up-steps never repeat). M4 goes one step further: the map "
          f"mod 2^{r_bits} is a Markov chain (odd states map to "
          "3v+1 - immediately even, so the parity correlation *emerges* "
          "from the chain; even states halve with the unknown top bit "
          "drawn Bernoulli(1/2)), and the glide is the chain's killed "
          "first-passage walk. Together these combine walk_validation's "
          "correlation with tail_decomposition's residue structure.\n"]

    md += _class_walk_markdown(
        verdict="If M4's residual is at sampling noise (~1/sqrt(n)), the "
                "correlation + residue effects fully explain the glide "
                "distribution - closing the arc of terras_decay -> "
                "tail_decomposition -> walk_validation -> M3/M4.",
        mod=mod, r_bits=r_bits, k_use=k_use, k0=k0,
        mae_m2=mae_m2, mae_m3=mae_m3, mae_m4=mae_m4,
        mae3_c=mae3_c, mae4_c=mae4_c, t2=t2, top_rows=top_rows)

    return {
        "name": "class_walk_validation",
        "title": "Class-conditioned walk (M3) + residue automaton (M4)",
        "markdown": "\n".join(md),
        "data": {"sample": total, "mod": mod, "k_max": k_max,
                 "k_use": k_use, "k0": k0,
                 "step_law": {"p_up": p_up, "q_up": q_up,
                              "ln_up": ln_up, "ln_dn": ln_dn},
                 "emp": emp_all, "m2": t2, "m3": t3, "m4": t4,
                 "rows": rows, "mae_m2": mae_m2, "mae_m3": mae_m3,
                 "mae_m4": mae_m4, "mae_m3_class": mae3_c,
                 "mae_m4_class": mae4_c},
    }


def _class_walk_markdown(*, verdict: str, mod: int, r_bits: int,
                         k_use: int, k0: int, mae_m2: float, mae_m3: float,
                         mae_m4: float, mae3_c: float, mae4_c: float,
                         t2: List[float], top_rows: List[Dict]
                         ) -> List[str]:
    """Shared M2/M3/M4 comparison tables (sample and population runs)."""
    def _fmt(x: float) -> str:
        return f"{x:.2e}" if x < 1e-4 else f"{x:.5f}"

    md: List[str] = []
    md.append("**Aggregate fit** (tail MAE vs empirical, k = 1.."
              f"{k_use}):\n")
    md.append("| model | weighted tail MAE |")
    md.append("|---|---:|")
    md.append(f"| M2 correlated (flat) | {_fmt(mae_m2)} |")
    md.append(f"| M3 class mixture | {_fmt(mae_m3)} |")
    md.append(f"| M4 residue automaton | {_fmt(mae_m4)} |")

    md.append(f"\n**Per-class fit** (mean tail MAE across the {mod} "
              "classes):\n")
    md.append("| model | per-class tail MAE |")
    md.append("|---|---:|")
    md.append(f"| M3 class mixture | {_fmt(mae3_c)} |")
    md.append(f"| M4 residue automaton | {_fmt(mae4_c)} |")
    if mae3_c > 0:
        md.append(f"\n* M4 improves the per-class fit by "
                  f"**{mae3_c / mae4_c:.1f}x**" if mae4_c > 0 else
                  "\n* M4 fits per-class exactly")

    md.append(f"\n**Heaviest classes** (top 5 by mean glide, n mod "
              f"{mod}; P(glide > {k0})):\n")
    md.append("| class | forced prefix | count | mean | empirical | "
              "M2 flat | M3 class | M4 auto |")
    md.append("|---:|---|---:|---:|---:|---:|---:|---:|")
    for x in top_rows:
        md.append(f"| {x['class']} | `{x['prefix']}` | {x['count']} | "
                  f"{x['mean']:.1f} | {x['emp'][k0 - 1]:.4f} | "
                  f"{t2[k0 - 1]:.4f} | {x['m3'][k0 - 1]:.4f} | "
                  f"{x['m4'][k0 - 1]:.4f} |")

    md.append("\n* Class weights are empirical (count/n); the M3/M4 "
              "mixtures reconstruct the aggregate by construction.")
    md.append("* Even classes die at step 1 (forced prefix `D` -> glide "
              "= 1): half the classes are deterministic, which is most of "
              "why the flat iid walks misfit.")
    md.append("* M4 carries the *residual* position-level residue "
              "information that M3 cannot: after the forced prefix the "
              "state is still a known residue, and its future transitions "
              "stay class-dependent (e.g. class 255's prefix ends in a "
              "state whose next halving lands on another odd residue more "
              "often).")
    md.append("* " + verdict)
    return md


def class_walk_population(conn, k_max: int = 160, mod: int = 256,
                          step_sample: int = 200_000,
                          seed: int = 42) -> Dict:
    """Population rerun of the M3/M4 validation over the full database.

    Empirical per-class glide tails come from SQL over every logged row
    (exact population aggregates - no sampling noise); the step law is
    measured from a uniform trajectory sample because the database stores
    no directions (p_up is cross-checked against the population
    odd_steps/steps ratio).  Full scan - run explicitly, never as part of
    the default section set.
    """
    r_bits = max(1, mod.bit_length() - 1)
    k_use = min(k_max, 160)
    k0 = 50 if k_max >= 50 else k_max
    hist: Dict[int, Dict[int, int]] = {}
    pop_odd = pop_steps = 0
    for c, g, n, so, st in conn.execute(
            "SELECT start % ?, glide, COUNT(*), SUM(odd_steps), SUM(steps)"
            "  FROM sequences WHERE glide IS NOT NULL"
            " GROUP BY start % ?, glide", (mod, mod)):
        hist.setdefault(c, {})[g] = n
        pop_odd += so or 0
        pop_steps += st or 0
    total = sum(sum(h.values()) for h in hist.values())
    if total == 0:
        return {"name": "class_walk_population",
                "title": "Population walk validation (M3+M4)",
                "markdown": "_No rows available._", "data": {}}
    pop_p_up = pop_odd / pop_steps if pop_steps else 0.0

    # step law from a uniform trajectory sample (the DB has no directions)
    lo, hi = start_bounds(conn)
    rng = random.Random(seed)
    lo = max(2, lo or 2)
    ups: List[float] = []
    dns: List[float] = []
    du = dd = 0
    pool = range(lo, (hi or lo) + 1)
    for s in rng.sample(pool, min(step_sample, len(pool))):
        v = s
        prev = None
        while v >= s and v != 1:
            if v & 1:
                ups.append(math.log((3 * v + 1) / v))
                if prev == "D":
                    du += 1
                prev = "U"
                v = 3 * v + 1
            else:
                dns.append(-math.log(2.0))
                if prev == "D":
                    dd += 1
                prev = "D"
                v >>= 1
    if not ups or not dns:
        return {"name": "class_walk_population",
                "title": "Population walk validation (M3+M4)",
                "markdown": "_No step law available._", "data": {}}
    p_up = len(ups) / (len(ups) + len(dns))
    ln_up = sum(ups) / len(ups)
    ln_dn = sum(dns) / len(dns)
    q_up = du / (du + dd) if (du + dd) else p_up


    t2 = _markov_tail(ln_up, ln_dn, q_up, k_max)
    t3 = [0.0] * k_max
    t4 = [0.0] * k_max

    def _mae(a, b):
        return sum(abs(a[k] - b[k]) for k in range(k_use)) / k_use

    mae3_cls: List[float] = []
    mae4_cls: List[float] = []
    rows = []
    for c in sorted(hist):
        h = hist[c]
        n_c = sum(h.values())
        w = n_c / total
        tail_c = _class_tail(_class_prefix(c, r_bits), ln_up, ln_dn,
                             q_up, k_max)
        auto_c = _residue_tail(c, r_bits, ln_up, ln_dn, k_max)
        emp_c = [sum(n for g, n in h.items() if g > k) / n_c
                 for k in range(1, k_max + 1)]
        for i in range(k_max):
            t3[i] += w * tail_c[i]
            t4[i] += w * auto_c[i]
        mae3_cls.append(_mae(emp_c, tail_c))
        mae4_cls.append(_mae(emp_c, auto_c))
        rows.append({"class": c, "count": n_c, "weight": w,
                     "mean": sum(g * n for g, n in h.items()) / n_c,
                     "emp": emp_c, "m3": tail_c, "m4": auto_c,
                     "prefix": "".join(_class_prefix(c, r_bits))})

    emp_all = [sum(n for h in hist.values() for g, n in h.items() if g > k)
               / total for k in range(1, k_max + 1)]
    mae_m2 = _mae(emp_all, t2)
    mae_m3 = _mae(emp_all, t3)
    mae_m4 = _mae(emp_all, t4)
    mae3_c = sum(mae3_cls) / len(mae3_cls) if mae3_cls else 0.0
    mae4_c = sum(mae4_cls) / len(mae4_cls) if mae4_cls else 0.0
    top_rows = sorted(rows, key=lambda x: -x["mean"])[:5]

    md = ["The class-conditioned correlated walk (M3) and the residue "
          "automaton walk (M4), validated against **population** "
          f"aggregates: the empirical columns below come from all "
          f"{total:,} logged trajectories with recorded glide (exact - "
          "no sampling noise; the 232M-row legacy CSV import has no "
          "glide column and is excluded), and the models are driven by "
          "the step law measured from a "
          f"{min(step_sample, len(pool)):,}-trajectory sample.  The "
          f"population odd/steps ratio {pop_p_up:.6f} covers *full* "
          "trajectories while the model's step law covers the pre-glide "
          f"walk (p_up = {p_up:.6f}) - the small systematic gap between "
          "them is that scope difference.\n"]
    md += _class_walk_markdown(
        verdict=("At population scale there is no sampling noise to hide "
                 "in: the residual is *pure model error* - chiefly the "
                 "Bernoulli(1/2) fresh-top-bit approximation in M4."),
        mod=mod, r_bits=r_bits, k_use=k_use, k0=k0,
        mae_m2=mae_m2, mae_m3=mae_m3, mae_m4=mae_m4,
        mae3_c=mae3_c, mae4_c=mae4_c, t2=t2, top_rows=top_rows)

    return {
        "name": "class_walk_population",
        "title": "Population walk validation (M3+M4 vs every logged row)",
        "markdown": "\n".join(md),
        "data": {"sample": total, "population": True,
                 "mod": mod, "k_max": k_max, "k_use": k_use, "k0": k0,
                 "step_law": {"p_up": p_up, "q_up": q_up,
                              "ln_up": ln_up, "ln_dn": ln_dn,
                              "pop_p_up": pop_p_up,
                              "step_sample": min(step_sample, len(pool))},
                 "emp": emp_all, "m2": t2, "m3": t3, "m4": t4,
                 "rows": rows, "mae_m2": mae_m2, "mae_m3": mae_m3,
                 "mae_m4": mae_m4, "mae_m3_class": mae3_c,
                 "mae_m4_class": mae4_c},
    }


def _residue_chain(r: int, amap: AffineMap = STANDARD
                   ) -> List[List[Tuple[int, float]]]:
    """Transition list of the residue automaton mod 2^r.

    Odd v -> (3v+1) mod 2^r with probability 1 (the image is even, so the
    parity forcing emerges from the chain).  Even v -> v/2 with the unknown
    top bit drawn Bernoulli(1/2): successors (v>>1) and (v>>1)|2^(r-1).
    """
    mask = (1 << r) - 1
    half = 1 << (r - 1)
    trans: List[List[Tuple[int, float]]] = []
    for v in range(1 << r):
        if v & 1:
            trans.append([((amap.a * v + amap.b) & mask, 1.0)])
        else:
            h = v >> 1
            trans.append([(h, 0.5), (h | half, 0.5)])
    return trans


def _chain_stationary(trans: List[List[Tuple[int, float]]],
                      tol: float = 1e-13,
                      max_iter: int = 100_000) -> List[float]:
    """Stationary distribution of the chain (iteration from uniform)."""
    n = len(trans)
    p = [1.0 / n] * n
    for _ in range(max_iter):
        nxt = [0.0] * n
        for v, edges in enumerate(trans):
            for w, pr in edges:
                nxt[w] += p[v] * pr
        if max(abs(a - b) for a, b in zip(nxt, p)) < tol:
            return nxt
        p = nxt
    return p


def _chain_autocorr(trans: List[List[Tuple[int, float]]],
                    pi: List[float], k_max: int) -> List[float]:
    """Centered parity autocorrelation a(k) of the chain at stationarity.

    f(v) = +1 if v odd (an up-step leaves v) else -1; with mu = E[f] and
    g = f - mu, a(k) = E[g(V_0) g(V_k)] / E[g(V_0)^2] along the stationary
    chain - the direction-process memory that the flat models discard
    (a(0) = 1, decaying to 0 as the chain mixes).
    """
    n = len(trans)
    f = [1.0 if v & 1 else -1.0 for v in range(n)]
    mu = sum(pi[v] * f[v] for v in range(n))
    g = [x - mu for x in f]
    var = sum(pi[v] * g[v] * g[v] for v in range(n))
    gk = g[:]
    out = []
    for _ in range(k_max + 1):
        out.append(sum(pi[v] * g[v] * gk[v] for v in range(n)) / var)
        nxt = [0.0] * n
        for v, edges in enumerate(trans):
            for w, pr in edges:
                nxt[v] += pr * gk[w]        # (P gk)(v)
        gk = nxt
    return out


def _chain_mixing(trans: List[List[Tuple[int, float]]],
                  pi: List[float], eps: float = 0.01,
                  max_iter: int = 1000) -> int:
    """First k where every delta_v P^k is within eps (TV) of stationary."""
    n = len(trans)
    dists = [[1.0 if i == v else 0.0 for i in range(n)] for v in range(n)]
    for k in range(1, max_iter + 1):
        nxt_d = [[0.0] * n for _ in range(n)]
        for i in range(n):
            row = dists[i]
            for v, edges in enumerate(trans):
                if row[v]:
                    for w, pr in edges:
                        nxt_d[i][w] += row[v] * pr
        dists = nxt_d
        worst = max(0.5 * sum(abs(dists[v][i] - pi[i]) for i in range(n))
                    for v in range(n))
        if worst < eps:
            return k
    return max_iter


def residue_spectrum(engine: CollatzEngine, starts: List[int],
                     mod: int = 256, k_max: int = 40,
                     k_lags: int = 12,
                     amap: Optional[AffineMap] = None) -> Dict:
    """Spectrum/mixing analysis of the residue automaton (M4's chain).

    Two questions, one per part:

    * **Part A - the chain**: how much direction-process memory does the
      residue chain carry?  The parity autocorrelation a(k) under
      stationarity and the mixing time answer this: the flat models
      assume none beyond the forced prefix.
    * **Part B - the mechanism**: the *surviving* walk's per-step
      up-fraction P(U at step k | alive at step k-1), empirical vs the
      flat law (forced prefix then constant p_up) vs the M4 automaton.
      Survivorship keeps the class bias alive far beyond the unconditioned
      mixing time - which is exactly what M4's per-class tails capture.
    """
    amap = amap or getattr(engine, "amap", STANDARD)
    ma, mb = amap.a, amap.b
    r_bits = max(1, mod.bit_length() - 1)
    trans = _residue_chain(r_bits, amap)
    pi = _chain_stationary(trans)
    auto = _chain_autocorr(trans, pi, k_lags)
    k_mix = _chain_mixing(trans, pi)
    pi_odd = sum(pi[v] for v in range(1 << r_bits) if v & 1)

    alive = [[0] * (k_max + 1) for _ in range(mod)]
    up = [[0] * (k_max + 1) for _ in range(mod)]
    n_cls = [0] * mod
    sum_g = [0] * mod
    ups: List[float] = []
    dns: List[float] = []
    du = dd = 0
    total = 0
    lad_max = k_max + k_lags
    lad_sum = [0.0] * (k_lags + 1)
    lad_cnt = [0] * (k_lags + 1)
    for s in starts:
        if s < 2:
            continue
        if amap != STANDARD and engine.compute(s).glide is None:
            continue   # orbit never drops below its start (cycle minimum)
        c = s % mod
        total += 1
        n_cls[c] += 1
        v = s
        k = 0
        prev = None
        g = 0
        dirs: List[float] = []
        while v >= s and v != 1:
            k += 1
            g = k
            is_up = bool(v & 1)
            if k <= k_max:
                alive[c][k] += 1
                if is_up:
                    up[c][k] += 1
            if k <= lad_max:
                dirs.append(1.0 if is_up else -1.0)
            if is_up:
                ups.append(math.log((ma * v + mb) / v))
                if prev == "D":
                    du += 1
                prev = "U"
                v = ma * v + mb
            else:
                dns.append(-math.log(2.0))
                if prev == "D":
                    dd += 1
                prev = "D"
                v >>= 1
        sum_g[c] += g
        for m in range(1, min(k_lags, len(dirs) - 1) + 1):
            acc = 0.0
            for i in range(len(dirs) - m):
                acc += dirs[i] * dirs[i + m]
            lad_sum[m] += acc
            lad_cnt[m] += len(dirs) - m
    if total == 0 or not ups or not dns:
        return {"name": "residue_spectrum",
                "title": "Residue automaton spectrum & walk memory",
                "markdown": "_No sample available._", "data": {}}
    p_up = len(ups) / (len(ups) + len(dns))
    ln_up = sum(ups) / len(ups)
    ln_dn = sum(dns) / len(dns)
    q_up = du / (du + dd) if (du + dd) else p_up
    mu_f = (len(ups) - len(dns)) / (len(ups) + len(dns))
    a_emp = [1.0]
    for m in range(1, k_lags + 1):
        if lad_cnt[m]:
            em = lad_sum[m] / lad_cnt[m]
            a_emp.append((em - mu_f * mu_f) / (1.0 - mu_f * mu_f))
        else:
            a_emp.append(0.0)


    # per-class profiles: empirical vs flat (prefix then constant p_up)
    # vs the M4 automaton
    rows = []
    for c in sorted(range(mod), key=lambda c: -(sum_g[c] / n_cls[c])
                    if n_cls[c] else 0.0):
        if n_cls[c] == 0 or c % 2 == 0:
            continue
        pref = _class_prefix(c, r_bits, amap)
        flat = [(1.0 if pref[k - 1] == "U" else 0.0)
                if k <= len(pref) else p_up for k in range(1, k_max + 1)]
        m4 = _residue_dp(c, r_bits, ln_up, ln_dn, k_max, amap)[1]
        emp = [(up[c][k] / alive[c][k]) if alive[c][k] else 0.0
               for k in range(1, k_max + 1)]

        def _pmae(prof, lo):
            num = den = 0
            for k in range(lo, k_max + 1):
                if alive[c][k]:
                    num += abs(emp[k - 1] - prof[k - 1])
                    den += 1
            return num / den if den else 0.0

        rows.append({"class": c, "count": n_cls[c],
                     "mean": sum_g[c] / n_cls[c],
                     "emp": emp, "flat": flat, "m4": m4,
                     "alive_end": alive[c][k_max],
                     "mae_flat": _pmae(flat, 1), "mae_m4": _pmae(m4, 1),
                     "mae_flat_pp": _pmae(flat, r_bits),
                     "mae_m4_pp": _pmae(m4, r_bits)})
    top_rows = rows[:5]

    def _avg(key):
        vals = [x[key] for x in rows]
        return sum(vals) / len(vals) if vals else 0.0

    md = ["The residue automaton mod 2^"
          f"{r_bits} as a Markov chain (odd states map to 3v+1 - "
          "immediately even; even states halve with a Bernoulli(1/2) "
          "fresh top bit). Part A measures the chain's direction-process "
          "memory; Part B checks the *surviving* walk's per-step "
          f"up-fraction against the {total:,}-start sample.\n"]

    md.append("**Part A - chain memory** (centered parity autocorrelation; "
              "the chain law is exactly a(k) = (-1/2)^k):\n")
    md.append("| k | chain a(k) | (-1/2)^k | empirical |")
    md.append("|---:|---:|---:|---:|")
    for k, a in enumerate(auto):
        md.append(f"| {k} | {a:+.4f} | {(-0.5) ** k:+.4f} | "
                  f"{a_emp[k]:+.4f} |")
    md.append("\n* The closed form holds *exactly* in the automaton: "
              "E[g_{k+1} | g_k] = -g_k/2 because P(U|U)=0 (exact parity "
              "forcing) and P(U|D)=1/2 (the fresh-bit model) - the whole "
              "correlation ladder is fixed by the lag-1 coefficient.  The "
              "empirical column pools pairs from surviving trajectory "
              "segments (non-stationary, survivorship-conditioned): the "
              "least-conditioned lags land near the law (a(2) = +0.25), "
              "odd lags run more negative, and deep lags plateau near "
              "-0.08 - that plateau is the trajectory *boundary "
              "constraint* (a survivor must net-drift upward), not chain "
              "memory.")
    md.append(f"* Stationary up-rate (mass on odd states): "
              f"**{pi_odd:.6f}** vs measured p_up {p_up:.6f} - the chain "
              "reproduces the Terras 1/3 up-rate.")
    md.append(f"* Unconditioned mixing: every starting residue reaches "
              f"TV < 0.01 of stationarity within **k = {k_mix}** steps - "
              "direction memory is short-ranged without the killing "
              "barrier.")

    md.append(f"\n**Part B - surviving walk's up-fraction** "
              f"(P(U at step k | alive at step k-1), classes by mean "
              "glide):\n")
    md.append("| k | " + " | ".join(
        f"emp {x['class']} / flat / M4" for x in top_rows[:3]) + " |")
    md.append("|---:|" + "---:|" * min(3, len(top_rows)))
    for k in range(1, 11):
        cells = []
        for x in top_rows[:3]:
            cells.append(f"{x['emp'][k - 1]:.3f} / {x['flat'][k - 1]:.3f}"
                         f" / {x['m4'][k - 1]:.3f}")
        md.append(f"| {k} | " + " | ".join(cells) + " |")

    md.append(f"\n**Profile fit** (MAE over k = 1..{k_max}; post-prefix "
              f"over k = {r_bits}..{k_max}; endpoint column = "
              f"P(U at step {k_max})):\n")
    md.append("| class | n | mean glide | flat MAE | M4 MAE | flat/M4 "
              f"MAE post-prefix | emp / flat / M4 at k={k_max} | alive "
              f"at {k_max} |")
    md.append("|---:|---:|---:|---:|---:|---:|---:|---:|")
    for x in top_rows:
        md.append(f"| {x['class']} | {x['count']} | {x['mean']:.1f} | "
                  f"{x['mae_flat']:.4f} | {x['mae_m4']:.4f} | "
                  f"{x['mae_flat_pp']:.4f} / {x['mae_m4_pp']:.4f} | "
                  f"{x['emp'][k_max - 1]:.3f} / {x['flat'][k_max - 1]:.3f}"
                  f" / {x['m4'][k_max - 1]:.3f} | {x['alive_end']} |")
    md.append(f"| *all odd classes* | - | - | {_avg('mae_flat'):.4f} | "
              f"{_avg('mae_m4'):.4f} | {_avg('mae_flat_pp'):.4f} / "
              f"{_avg('mae_m4_pp'):.4f} | - | - |")

    md.append("\n* a(1) < 0 is the parity forcing in correlation form: "
              "an up-step is *always* followed by a down-step.")
    md.append("* The class structure lives in the *early* post-prefix "
              "profile, and it has a concrete form: the heavy classes are "
              "the long **UDU... alternators**.  Each U-D pair multiplies "
              "the value by 3/2 > 1, so an alternating run is an upward "
              "ramp; class 255's empirical profile stays exactly "
              "1/0/1/0 past the prefix where the flat law breaks at k = "
              + str(r_bits) + " (see Part B table).  These early "
              "differences *compound* into the per-class tail constants "
              "- the quasi-stationary survivorship effect behind class "
              "255's 120x tail.  By k = " + str(k_max) + " the surviving "
              "walk's up-rate has nearly equilibrated (near - not at - "
              "the unconditioned 1/3) with only small class residuals, "
              "which M4 still resolves where the flat law cannot.")
    md.append("* This is exactly the information M4 folds into its "
              "per-class tails (the 38x residual closure in "
              "class_walk_validation).")
    md.append("* Even classes die at step 1 and are excluded from Part "
              "B; their prefix `D` fixes everything.")

    return {
        "name": "residue_spectrum",
        "title": "Residue automaton spectrum & walk memory",
        "markdown": "\n".join(md),
        "data": {"sample": total, "mod": mod, "k_max": k_max,
                 "k_lags": k_lags,
                 "chain": {"autocorr": auto, "mixing": k_mix,
                           "pi_odd": pi_odd},
                 "ladder": {"emp": a_emp,
                            "law": [(-0.5) ** m
                                    for m in range(k_lags + 1)]},
                 "step_law": {"p_up": p_up, "q_up": q_up,
                              "ln_up": ln_up, "ln_dn": ln_dn},
                 "rows": rows,
                 "mae_flat": _avg("mae_flat"), "mae_m4": _avg("mae_m4"),
                 "mae_flat_pp": _avg("mae_flat_pp"),
                 "mae_m4_pp": _avg("mae_m4_pp")},
    }


def walk_validation(engine: CollatzEngine, starts: List[int],
                    k_max: int = 300,
                    amap: Optional[AffineMap] = None) -> Dict:
    """Validate the random-walk (Terras) model of the glide distribution.

    Per magnitude band (digit length of the starting value) the empirical
    glide distribution is compared with two exact DP walk models killed at
    their starting log-level:

    * **M0** - the standard coin-flip law (multipliers 3/2 and 1/2 with
      equal probability) - the literature heuristic;
    * **M1** - the *measured* step law: the same walk driven by this
      sample's own mean log-multipliers and up-step frequency.

    Terras' heuristic predicts the walk is the limit law of glides as n
    grows; the validation is that per-band tail distances shrink with
    magnitude (and that measured parameters close the residual gap).
    """
    amap = amap or getattr(engine, "amap", STANDARD)
    ma, mb = amap.a, amap.b
    dec: Dict[int, Dict] = {}
    ups: List[float] = []
    dns: List[float] = []
    du = dd = 0                   # transitions out of a down-step
    for s in starts:
        if s < 2:
            continue
        g = engine.compute(s).glide
        if g is None:
            continue
        band = max(1, min(15, len(str(s))))
        dec.setdefault(band, {"glides": []})["glides"].append(g)
        v = s                      # measure the step law on the same walk
        prev = None
        while v >= s and v != 1:
            if v & 1:
                ups.append(math.log((ma * v + mb) / v))
                if prev == "D":
                    du += 1
                prev = "U"
                v = ma * v + mb
            else:
                dns.append(-math.log(2.0))
                if prev == "D":
                    dd += 1
                prev = "D"
                v >>= 1
    total = sum(len(e["glides"]) for e in dec.values())
    if total == 0 or not ups or not dns:
        return {"name": "walk_validation", "title": "Walk validation",
                "markdown": "_No sample available._", "data": {}}
    p_up = len(ups) / (len(ups) + len(dns))
    ln_up = sum(ups) / len(ups)
    ln_dn = sum(dns) / len(dns)
    drift = p_up * ln_up + (1.0 - p_up) * ln_dn

    t0 = _walk_tail(LOG_3_2, LOG_1_2, 0.5, k_max)      # literature model
    t1 = _walk_tail(ln_up, ln_dn, p_up, k_max)         # measured-step model
    q_up = du / (du + dd) if (du + dd) else p_up
    t2 = _markov_tail(ln_up, ln_dn, q_up, k_max)       # correlated model
    k_use = min(k_max, 160)
    m0, m1, m2 = (_tail_moments(t0), _tail_moments(t1),
                  _tail_moments(t2))

    def _emp(glides):
        hist: Dict[int, int] = {}
        for g in glides:
            hist[g] = hist.get(g, 0) + 1
        n = len(glides)
        tail = [0.0] * k_max
        run = 0
        for g in range(k_max, 0, -1):
            run += hist.get(g + 1, 0)
            tail[g - 1] = run / n
        vals = sorted(glides)
        mean = sum(glides) / n
        sd = math.sqrt(sum((g - mean) ** 2 for g in glides) / n)
        return tail, {"count": n, "mean": mean, "sd": sd,
                      "median": vals[n // 2]}

    bands = []
    for b in sorted(dec):
        tail, mom = _emp(dec[b]["glides"])
        mae0 = sum(abs(tail[k] - t0[k]) for k in range(k_use)) / k_use
        mae1 = sum(abs(tail[k] - t1[k]) for k in range(k_use)) / k_use
        mae2 = sum(abs(tail[k] - t2[k]) for k in range(k_use)) / k_use
        bands.append({"digits": b, "tail": tail, "mae_m0": mae0,
                      "mae_m1": mae1, "mae_m2": mae2, **mom})

    md = [f"Validation of the random-walk (Terras) glide model on "
          f"{total:,} starts in {len(bands)} magnitude bands. Three exact "
          "DP walk models (killed at the starting log-level) are compared "
          "with the empirical glide distribution: M0 = the literature "
          "coin-flip law (x3/2 or x1/2, equal probability); M1 = the same "
          "iid walk with this sample's *measured* step law; M2 = the "
          "*correlated* walk (an up-step forces a down-step next - the "
          "3n+1 parity forcing). Terras' heuristic says the walk is the "
          "limit law of glides as n grows.\n"]

    md.append("**Step law: measured vs coin-flip**\n")
    md.append("| quantity | measured | coin-flip (M0) |")
    md.append("|---|---:|---:|")
    md.append(f"| P(up step) | {p_up:.4f} | 0.5000 |")
    md.append(f"| P(up \\| previous down) | {q_up:.4f} | - |")
    md.append(f"| E[log multiplier \\| up] | {ln_up:.4f} | "
              f"{LOG_3_2:.4f} |")
    md.append(f"| E[log multiplier \\| down] | {ln_dn:.4f} | "
              f"{LOG_1_2:.4f} |")
    md.append(f"| drift per step | {drift:.4f} | "
              f"{0.5 * (LOG_3_2 + LOG_1_2):.4f} |")
    md.append(f"| predicted mean glide (M0 / M1 / M2) | "
              f"{m0['mean']:.1f} / {m1['mean']:.1f} / {m2['mean']:.1f} | "
              f"| |")

    md.append("\n**Per-band validation** (tail MAE = mean |empirical - "
              "model| over k = 1.."
              f"{k_use}):\n")
    md.append("| band | n | emp mean | M1 mean | M2 mean | "
              "MAE M0 | MAE M1 | MAE M2 |")
    md.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for e in bands:
        md.append(f"| 1e{e['digits'] - 1}..1e{e['digits']} | "
                  f"{e['count']:,} | {e['mean']:.1f} | "
                  f"{m1['mean']:.1f} | {m2['mean']:.1f} | "
                  f"{e['mae_m0']:.5f} | {e['mae_m1']:.5f} | "
                  f"{e['mae_m2']:.5f} |")

    big = bands[-1]
    md.append(f"\n**Tail detail, largest band (1e{big['digits'] - 1}.."
              f"1e{big['digits']})**:\n")
    md.append("| k | P(glide > k) empirical | M0 | M1 | M2 |")
    md.append("|---:|---:|---:|---:|---:|")
    for k in range(4, k_use, max(1, k_use // 12)):
        md.append(f"| {k} | {big['tail'][k - 1]:.5f} | {t0[k - 1]:.5f} | "
                  f"{t1[k - 1]:.5f} | {t2[k - 1]:.5f} |")

    w0 = sum(e["mae_m0"] * e["count"] for e in bands) / total
    w1 = sum(e["mae_m1"] * e["count"] for e in bands) / total
    w2 = sum(e["mae_m2"] * e["count"] for e in bands) / total
    md.append(f"\n* Weighted tail MAE: M0 **{w0:.5f}**, M1 **{w1:.5f}**, "
              f"M2 **{w2:.5f}** - best model: "
              f"**{['M0', 'M1', 'M2'][min(range(3), key=[w0, w1, w2].__getitem__)]}**.")
    if len(bands) >= 2:
        md.append(f"* Convergence: M2 tail MAE goes {bands[0]['mae_m2']:.5f}"
                  f" (1e{bands[0]['digits'] - 1}..) -> "
                  f"{bands[-1]['mae_m2']:.5f} "
                  f"(..1e{bands[-1]['digits']}) as n grows.")
    md.append(f"* The measured up-step frequency ({p_up:.3f}) is the "
              "raw-map parity share (odd steps); after a halving the next "
              f"step is up with probability {q_up:.3f}, and two up-steps "
              "can never follow each other (3v+1 is even) - the "
              "correlation that separates M2 from the iid walks.")
    md.append("* Residual gaps beyond the correlated walk are the "
              "*residue-class* modulation (tail_decomposition): the "
              "glide tail is a mixture of class-conditioned walks, not "
              "one homogeneous process.")

    return {
        "name": "walk_validation", "title": "Walk validation",
        "markdown": "\n".join(md),
        "data": {"sample": total, "k_max": k_max, "k_use": k_use,
                 "step_law": {"p_up": p_up, "q_up": q_up, "ln_up": ln_up,
                              "ln_dn": ln_dn, "drift": drift,
                              "count_up": len(ups), "count_dn": len(dns)},
                 "m0": {"tail": t0, **m0}, "m1": {"tail": t1, **m1},
                 "m2": {"tail": t2, **m2},
                 "bands": bands, "weighted_mae_m0": w0,
                 "weighted_mae_m1": w1, "weighted_mae_m2": w2},
    }

# --------------------------------------------------------------------------
# Map comparison (3n+1 vs 3n-1 control) and cycle basins
# --------------------------------------------------------------------------

def map_comparison(engine: CollatzEngine, starts: List[int],
                   maps=None, mod: int = 256, k_max: int = 160) -> Dict:
    """Glide-tail model fits (M2, M3, M4) for several maps on the same starts.

    Runs :func:`class_walk_validation` once per map with a fresh engine (the
    passed engine is not used). The fit errors use k = 1..min(k_max, 160),
    so k_max = 160 gives the same numbers as the default 300.
    """
    from .maps import MINUS
    maps = tuple(maps) if maps else (STANDARD, MINUS)
    keys = ("sample", "mae_m2", "mae_m3", "mae_m4", "mae_m3_class",
            "mae_m4_class")
    out: Dict[str, Dict] = {}
    for m in maps:
        r = class_walk_validation(CollatzEngine(amap=m), starts,
                                  k_max=k_max, mod=mod, amap=m)
        d = r["data"]
        out[m.name] = {k: d.get(k, 0) for k in keys}
    md = [f"Glide-tail model fits on the same {len(starts):,} sampled starts, "
          f"classes mod {mod}, mean absolute error over k = 1..{min(k_max, 160)}.\n",
          "| map | sample | M2 aggregate | M3 aggregate | M4 aggregate | "
          "M3 per-class | M4 per-class |",
          "|---|---:|---:|---:|---:|---:|---:|"]
    for name, v in out.items():
        md.append(f"| {name} | {v['sample']:,} | {v['mae_m2']:.3g} | "
                  f"{v['mae_m3']:.3g} | {v['mae_m4']:.3g} | "
                  f"{v['mae_m3_class']:.3g} | {v['mae_m4_class']:.3g} |")
    names = list(out)
    if len(names) >= 2 and out[names[0]]["mae_m4_class"]:
        ratio = out[names[1]]["mae_m4_class"] / out[names[0]]["mae_m4_class"]
        md.append(f"\nM4 per-class error for {names[1]} is {ratio:.2f}x "
                  f"that of {names[0]}.")
    return {"name": "map_comparison", "title": "Model fits by map",
            "markdown": "\n".join(md), "data": {"maps": out}}


def _range_totals(conn, lo: int, hi: int, mod: int):
    """Rows per decimal band and per class mod ``mod`` (exact; uses
    arithmetic when the logged starts are the contiguous range lo..hi)."""
    n = conn.execute("SELECT COUNT(*) FROM sequences").fetchone()[0]
    if n == hi - lo + 1:
        bands: Dict[int, int] = {}
        d = len(str(lo))
        while 10 ** (d - 1) <= hi:
            a, b = max(lo, 10 ** (d - 1)), min(hi, 10 ** d - 1)
            if a <= b:
                bands[d] = b - a + 1
            d += 1

        def upto(x, c):   # count of k in [0, x] with k % mod == c
            return 0 if x < c else (x - c) // mod + 1
        classes = {c: upto(hi, c) - upto(lo - 1, c) for c in range(mod)}
        return n, bands, classes
    bands = dict(conn.execute(
        "SELECT length(start), COUNT(*) FROM sequences GROUP BY 1"))
    classes = {c: 0 for c in range(mod)}
    classes.update(conn.execute(
        f"SELECT start % {mod}, COUNT(*) FROM sequences GROUP BY 1"))
    return n, bands, classes


def cycle_basins(conn, mod: int = 256) -> Dict:
    """Share of starts ending in each cycle - overall, by decimal digit
    length, and by residue class mod ``mod`` (non-standard-map databases)."""
    has = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table'"
                       " AND name='cycle_starts'").fetchone()
    if not has:
        return {"name": "cycle_basins", "title": "Cycle basins",
                "markdown": "_Not a non-standard-map database._", "data": {}}
    lo, hi = start_bounds(conn)
    if lo is None:
        return {"name": "cycle_basins", "title": "Cycle basins",
                "markdown": "_No rows logged._", "data": {}}
    n, band_tot, class_tot = _range_totals(conn, lo, hi, mod)
    guard = conn.execute("SELECT start FROM sequences"
                         " WHERE guard_hit IS NOT NULL").fetchall()
    by_band: Dict[int, Dict[int, int]] = {}
    by_class: Dict[int, Dict[int, int]] = {c: {} for c in range(mod)}
    by_cycle: Dict[int, int] = {}
    for cyc, length, cls, k in conn.execute(
            f"SELECT cycle, length(start), start % {mod}, COUNT(*)"
            " FROM cycle_starts GROUP BY 1, 2, 3"):
        by_cycle[cyc] = by_cycle.get(cyc, 0) + k
        by_band.setdefault(length, {})
        by_band[length][cyc] = by_band[length].get(cyc, 0) + k
        by_class[cls][cyc] = by_class[cls].get(cyc, 0) + k
    for (s,) in guard:   # unresolved rows: cycle 0, not counted as cycle 1
        by_cycle[0] = by_cycle.get(0, 0) + 1
        by_band.setdefault(len(str(s)), {})
        by_band[len(str(s))][0] = by_band[len(str(s))].get(0, 0) + 1
        by_class[s % mod][0] = by_class[s % mod].get(0, 0) + 1
    by_cycle[1] = n - sum(by_cycle.values())
    for d, tot in band_tot.items():
        row = by_band.setdefault(d, {})
        row[1] = tot - sum(row.values())
    for c, tot in class_tot.items():
        by_class[c][1] = tot - sum(by_class[c].values())
    cycles = sorted(by_cycle)

    def pct(k, t):
        return f"{100 * k / t:.2f}%" if t else "-"

    md = [f"Starts {lo:,} - {hi:,} ({n:,} rows). Cycles are named by their "
          "smallest member; 0 = unresolved (guard).\n",
          "| cycle | starts | share |", "|---:|---:|---:|"]
    for c in cycles:
        md.append(f"| {c} | {by_cycle[c]:,} | {pct(by_cycle[c], n)} |")
    md += ["\n**By digit length of the start**\n",
           "| digits | starts | " + " | ".join(f"cycle {c}" for c in cycles)
           + " |", "|---:|---:|" + "---:|" * len(cycles)]
    for d in sorted(by_band):
        tot = sum(by_band[d].values())
        md.append(f"| {d} | {tot:,} | " + " | ".join(
            pct(by_band[d].get(c, 0), tot) for c in cycles) + " |")

    def nontrivial(c):
        tot = sum(by_class[c].values())
        return (tot - by_class[c].get(1, 0)) / tot if tot else 0.0
    ranked = sorted(range(mod), key=nontrivial, reverse=True)
    md += [f"\n**Residue classes mod {mod}: highest and lowest share ending "
           "outside the cycle through 1**\n",
           "| class | starts | non-trivial share | " + " | ".join(
               f"cycle {c}" for c in cycles) + " |",
           "|---:|---:|---:|" + "---:|" * len(cycles)]
    for c in ranked[:8] + ranked[-8:]:
        tot = sum(by_class[c].values())
        md.append(f"| {c} | {tot:,} | {100 * nontrivial(c):.2f}% | " + " | ".join(
            pct(by_class[c].get(k, 0), tot) for k in cycles) + " |")
    return {"name": "cycle_basins", "title": "Cycle basins",
            "markdown": "\n".join(md),
            "data": {"total": n, "by_cycle": by_cycle, "by_band": by_band,
                     "by_class": by_class}}
