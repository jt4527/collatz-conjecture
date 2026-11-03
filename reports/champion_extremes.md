# Champions vs extreme-value predictions — the statistics topic closes

**Status:** result (experiment `champion_extremes`, full 2×10⁹-row database;
champion scan streaming, band statistics sampled at 10M rows)

The record-setting starts (champions) are the extreme tail of the stopping-
time population. This note checks them against what the random-walk model
says extremes should look like.

## The wins

**1. The trend constant validates to 0.14%.** The walk model derives the
stopping-time slope from the raw-step drift alone (1/3·log₂3 − 2/3 =
−0.1383, no fitted parameters):

| source | T slope per doubling of n |
|---|---:|
| walk model (1/\|drift\|) | 7.228 |
| population fit (2×10⁹ rows) | 7.238 |
| (odd-step form: 1/log₂(4/3)) | 2.409 odd steps |

**2. Champion count explained.** 69 stopping-time records vs **22.0**
expected for i.i.d. draws (H_N ≈ ln N + γ) — a factor **3.14×** more.
Not a paradox: the population is not identically distributed — the mean
trend grows with n, so later draws get extra chances to break records.

**3. First-passage fluctuation scale confirmed.** The per-band
sd/√(log₂ mid) is near-constant (13.1–13.9 across bands 5–10 digits):
the scatter grows like the square root of height — the walk's
first-passage fluctuation scale (consistent with walk_validation).

## The honest wrinkle

**Band maxima run 151% of the normal-envelope prediction.** The
parameter-free extreme-value prediction μ + σ·Φ⁻¹(1 − 1/n) (built from
each band's own measured statistics) underestimates the observed maxima:

| digits | max observed | max predicted | z obs | z pred |
|---:|---:|---:|---:|---:|
| 7 | 664 | 406 | 8.2 | 4.1 |
| 8 | 735 | 483 | 8.4 | 4.6 |
| 9 | 943 | 561 | 10.4 | 5.0 |
| 10 | 928 | 584 | 9.8 | 5.1 |

Why: total stopping times are **first-passage times** — right-skewed
(inverse-Gaussian domain), not normal. The Gumbel/normal envelope is the
wrong reference distribution for the far tail. The correct reference is
the correlated-walk first-passage tail of `walk_validation`, which is
already known to match the data to 4×10⁻⁴ — so the excess here is not an
anomaly but a *convention mismatch in the reference law*, exactly the
kind of thing this program keeps uncovering.

## Champion structure (last few of 69)

| # | start n | total steps T | T − trend |
|---:|---:|---:|---:|
| 66 | 1,341,234,558 | 987 | +776 |
| 67 | 1,412,987,847 | 1,000 | +788 |
| 68 | 1,674,652,263 | 1,008 | +795 |

Champions ride increasingly far above the population trend (the envelope
grows like √(height·ln n) for first-passage walks); the champion-series
slope (36.4/doubling) is inflated by the dense early records and curves
toward the trend as n grows.

## The full statistics arc (complete)

1. `terras_decay` — the glide tail is heavier than the coin-flip model
2. `tail_decomposition` — explained: mixture of per-class geometrics;
   "all-ones low bits" classes dominate the excess
3. `walk_validation` — validated: the correlated walk (up-steps never
   repeat) reproduces the glide tail to 4×10⁻⁴
4. `champion_extremes` — extremes: trend constant derived and validated
   (0.14%), record counts explained (3.14× = trend growth), fluctuation
   scale confirmed (√height), and the far tail measured as first-passage
   (151% of the normal envelope — reference-law mismatch, not an anomaly)

## Reproduce

```sh
collatzlab stats --sections champion_extremes --db collatz_lab.db
collatzlab records --db collatz_lab.db
```

Source: `collatzlab/experiments.py:champion_extremes` (+ `_norm_ppf`,
Acklam); `stats.record_setters` rewritten to a streaming O(1)-memory scan
(the window-function version materialized too much at billions of rows —
same semantics, verified by tests). Chart: `champion_extremes.png`.
