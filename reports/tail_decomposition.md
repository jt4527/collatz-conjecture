# Tail decomposition — explaining the heavier-than-model glide tail

**Status:** result (experiment `tail_decomposition`, 2M consecutive starts,
n mod {4, 16, 256}, coin-flip model via exact dynamic program)

This note closes the loop opened by `terras_decay`: the empirical glide tail
P(glide > k) is *uniformly heavier* than the exact coin-flip model
(p ≈ 1e-4). The decomposition attributes that excess exactly per residue
class as w_c (P(glide > k | c) − P_model(k)) — contributions sum to the
aggregate excess by construction (verified to 1e-9 in tests).

## Results

**Heterogeneity** (share of glide variance explained by the residue class):

| modulus | classes | sd of class means | heterogeneity R² |
|---:|---:|---:|---:|
| 4 | 4 | 6.22 | 0.350 |
| 16 | 16 | 7.34 | 0.488 |
| 256 | 256 | 8.73 | **0.691** |

**Top contributors to the tail excess at k = 50** (n mod 256):

| class | count | mean glide | P(glide > 50 \| class) | contribution |
|---:|---:|---:|---:|---:|
| 255 | 7812 | 52.7 | 0.3957 | 0.00153 |
| 127 | 7813 | 40.7 | 0.2233 | 0.00086 |
| 191 | 7812 | 40.8 | 0.2217 | 0.00085 |
| 27 | 7813 | 40.6 | 0.2213 | 0.00085 |
| 159 | 7812 | 40.4 | 0.2211 | 0.00085 |

**Excess attribution** (empirical vs model; contributions sum exactly):

| k | P(glide > k) empirical | model | excess | Σ contributions |
|---:|---:|---:|---:|---:|
| 25 | 0.03952 | 0.01708 | +0.02244 | +0.02244 |
| 50 | 0.01093 | 0.00332 | +0.00762 | +0.00762 |
| 100 | 0.00170 | 0.00024 | +0.00146 | +0.00146 |

Per-class fitted decay rates ρ (mod 256) span 0.9443 – 1.0000 (median 0.9579).

## Interpretation

1. **The model deviation is a mixture effect.** Each residue class decays
   close to geometrically at its own rate; the aggregate is a *mixture of
   geometrics*, which necessarily has a heavier tail than any single-rate
   model. The coin-flip model isn't wrong per-class — it misses the
   class-conditioned rates.
2. **The dominant mechanism is "all-ones low bits".** Class 255 = 2⁸−1
   supplies 14.3% of the positive excess alone (120× the model survival at
   k = 50); the runner-ups (127 = 2⁷−1, 191 = 2⁷+2⁶−1, …) are the same
   family: n ≡ 2ᵏ−1 patterned starts force long chains of odd steps before
   enough halvings accumulate.
3. **Predictive value.** Residue class at mod 256 explains 69% of glide
   variance (R² = 0.691) — consistent with the `glide_residue` finding and
   extending it: the tail, not just the mean, is class-driven.

## Reproduce

```sh
collatzlab stats --sections tail_decomposition --sample 2000000
```

Source: `collatzlab/experiments.py:tail_decomposition`; chart
`tail_decomposition.png` (per-class survival curves around the model).
