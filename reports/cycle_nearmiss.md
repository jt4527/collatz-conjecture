# Cycle near-miss search — the closest approaches to closure below 4×10⁶

**Status:** result (experiment `cycle_nearmiss`, 2M odd starts, max_odd = 64
Syracuse steps; convergents computed in-module, no literature constants)

The experiment walks each start's odd-only chain up to m odd steps and
tracks two things:

* **near-returns** — while the chain stays at/above its start x0 (exactly
  where a cycle through x0 would live), the gap |ln(x_m/x0)| at each depth;
  gap = 0 would close a non-trivial cycle;
* **valency balance** — |m·ln3 − K·ln2| for each (m odd steps, K total
  halvings) prefix: the Diophantine quantity behind every published
  cycle-length bound (Eliahou 1993; Simons/de Weger 2005; Hercher 2023).

Honest scope note: Hercher (2023) proves every nontrivial cycle has at
least 92 local minima (hence at least 92 odd elements), so at
max_odd = 64 no genuine cycle can appear — this maps the
*approach* to closure.

## The result

**Closest approaches (all 10 at m = 53, K = 84):**

| start x0 | m | K | return ratio | \|ln ratio\| |
|---:|---:|---:|---:|---:|
| 3636223 | 53 | 84 | 1.002090631 | 2.09e-03 |
| 3317503 | 53 | 84 | 1.002090729 | 2.09e-03 |
| … (8 more, identical to 3 digits) | | | | |

**Convergent structure** (computed via continued fractions of log₂3):

| m (odd elements) | K (halvings) | \|m ln3 − K ln2\| | chains in sample hitting (m,K) |
|---:|---:|---:|---:|
| 1 | 1 | 4.05e-01 | 1,000,000 |
| 1 | 2 | 2.88e-01 | 500,000 |
| 2 | 3 | 1.18e-01 | 500,000 |
| 5 | 8 | 5.21e-02 | 273,435 |
| 12 | 19 | 1.36e-02 | 121,379 |
| 41 | 65 | 1.15e-02 | 12,847 |
| 53 | 84 | **2.09e-03** | 5,481 |

Exact returns (gap = 0): **0**.

## Interpretation

1. **Near-misses are Diophantine-limited.** The best return gap (2.09e-3)
   equals the (53,84) convergent gap to three digits: for a chain whose
   (m, K) prefix balances 3^m/2^K = 1 + ε, the return ratio is
   ≈ 1 + ε up to O(1/x0) corrections. The closest approach to a cycle is
   therefore bounded below by the continued-fraction gaps of log₂3 —
   exactly the quantity analytic bounds must grind down to exclude cycles.
2. **Real chains occupy the sweet spots.** 5,481 of 2M chains reached the
   (53,84) prefix; the convergent hierarchy (12/19, 41/65, 53/84, …) is
   populated exactly where the balance is tightest — the configurations
   Eliahou/Hercher-style arguments must exclude one by one.
3. **Consistency with theory.** The first *unexcluded* cycle size is
   m ≥ 92 local minima (Hercher 2023), far beyond this walk. Our 0.2%
   near-returns at m = 53 are the closest possible approaches at that
   depth: closing the remaining 2.09e-3 would require the +1 corrections
   to cancel the convergent gap exactly — the divisibility condition
   behind Eliahou's admissible-length formula.

## Reproduce

```sh
collatzlab stats --sections cycle_nearmiss --sample 2000000
```

Source: `collatzlab/experiments.py:cycle_nearmiss` (+ `_cf_convergents`);
tests reproduce the classical convergents (1,1), (2,1), (3,2), (8,5),
(19,12), (65,41) from first principles.
