# Population walk validation (M3+M4 vs every logged row)

The class-conditioned correlated walk (M3) and the residue automaton walk (M4), validated against **population** aggregates: the empirical columns below come from all 4,767,734,219 logged trajectories with recorded glide (exact - no sampling noise; the 232,265,781-row legacy CSV import has no glide column and is excluded), and the models are driven by the step law measured from a 2,000,000-trajectory sample.  The population odd/steps ratio 0.332359 covers *full* trajectories while the model's step law covers the pre-glide walk (p_up = 0.333351) - the small systematic gap between them is that scope difference.

**Aggregate fit** (tail MAE vs empirical, k = 1..160):

| model | weighted tail MAE |
|---|---:|
| M2 correlated (flat) | 3.45e-05 |
| M3 class mixture | 1.61e-05 |
| M4 residue automaton | 2.15e-07 |

**Per-class fit** (mean tail MAE across the 256 classes):

| model | per-class tail MAE |
|---|---:|
| M3 class mixture | 0.01161 |
| M4 residue automaton | 8.08e-07 |

* M4 improves the per-class fit by **14370.5x**

**Heaviest classes** (top 5 by mean glide, n mod 256; P(glide > 50)):

| class | forced prefix | count | mean | empirical | M2 flat | M3 class | M4 auto |
|---:|---|---:|---:|---:|---:|---:|---:|
| 255 | `UDUDUDU` | 18623962 | 53.0 | 0.3965 | 0.0110 | 0.1146 | 0.3965 |
| 159 | `UDUDUDU` | 18623962 | 40.8 | 0.2222 | 0.0110 | 0.1146 | 0.2222 |
| 103 | `UDUDUDD` | 18623961 | 40.8 | 0.2222 | 0.0110 | 0.0310 | 0.2222 |
| 127 | `UDUDUDU` | 18623962 | 40.8 | 0.2222 | 0.0110 | 0.1146 | 0.2222 |
| 191 | `UDUDUDU` | 18623962 | 40.8 | 0.2222 | 0.0110 | 0.1146 | 0.2222 |

* Class weights are empirical (count/n); the M3/M4 mixtures reconstruct the aggregate by construction.
* Even classes die at step 1 (forced prefix `D` -> glide = 1): half the classes are deterministic, which is most of why the flat iid walks misfit.
* M4 carries the *residual* position-level residue information that M3 cannot: after the forced prefix the state is still a known residue, and its future transitions stay class-dependent (e.g. class 255's prefix ends in a state whose next halving lands on another odd residue more often).
* At population scale there is no sampling noise to hide in: the residual is *pure model error* - chiefly the Bernoulli(1/2) fresh-top-bit approximation in M4.
