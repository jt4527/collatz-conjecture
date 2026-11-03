# Walk validation — the glide distribution is a *correlated* random walk

**Status:** result (experiment `walk_validation`, 309k starts evenly
sampled across 10³–10⁹, exact DP models — no simulation noise)

The Terras heuristic models the glide (first drop below the start) as a
random walk in log space killed at its starting level. Three exact DP
models are compared with the empirical glide distribution:

* **M0** — the literature coin-flip law (×3/2 or ×1/2, equal probability)
* **M1** — the same iid walk with this sample's *measured* step law
* **M2** — the *correlated* walk: an up-step forces a down-step next
  (3v+1 is even), and after a down-step the next is up with probability q

## Measured step law (exact, to 4 digits)

| quantity | measured | theory |
|---|---:|---:|
| P(up step) | 0.3333 | 1/3 |
| P(up \| previous down) | 0.5003 | 1/2 |
| E[log mult \| up] | 1.0986 | ln 3 |
| E[log mult \| down] | −0.6931 | −ln 2 |
| drift per step | −0.0960 | (1/3)ln3 − (2/3)ln2 |

## The result

Weighted tail MAE over k = 1..160 (all bands, sample-weighted):

| model | MAE |
|---|---:|
| M0 coin-flip | 0.01091 |
| M1 iid measured | 0.01111 |
| **M2 correlated** | **0.00036** |

Tail detail (10⁸–10⁹ band): M2 predicts 0.00890 vs 0.00895 empirical at
k = 56, and 0.00042 vs 0.00043 at k = 147 — tracking the data across four
orders of magnitude. Mean glide: M2 predicts 5.2, measured 5.2–5.3.

## Interpretation

1. **The random-walk description of glides is valid** — Terras' heuristic
   holds at scale, with one structural correction.
2. **The correction is the parity correlation.** The iid walks fail in
   opposite directions (M0 too light, M1 too heavy in the far tail)
   because only the correlated walk knows that two up-steps can never
   follow each other. That single constraint cuts the tail MAE ~30×.
3. **The glide distribution is scale-free** from 3 digits up: per-band
   MAEs are flat across 10³–10⁹ — the limit law is reached early, and
   the residual 4×10⁻⁴ is the residue-class modulation quantified in
   `tail_decomposition.md` (the glide tail is a mixture of
   class-conditioned walks).
4. Together the two experiments explain the full picture: correlation
   structure first (this note), residue-class mixture second
   (tail_decomposition) — what remains is a class-conditioned correlated
   walk, which should fit to sampling noise.

## Reproduce

```sh
collatzlab stats --sections walk_validation --sample 300000
```

Source: `collatzlab/experiments.py:walk_validation` (+ `_walk_tail`,
`_markov_tail`, `_tail_moments`); chart `walk_validation.png`; tests
anchor the DPs at exact small-k values and reproduce `_coin_flip_tail`
bit-for-bit through the generalized walk DP.
