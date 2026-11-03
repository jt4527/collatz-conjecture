# Class-conditioned walk (M3) + residue automaton (M4)

The class-conditioned correlated walk (M3) and the residue automaton walk (M4): every residue class c = n mod 256 contributes its *exact* forced step prefix (the class bits determine the first 7 directions) followed by the correlated walk (up-steps never repeat). M4 goes one step further: the map mod 2^8 is a Markov chain (odd states map to 3v+1 - immediately even, so the parity correlation *emerges* from the chain; even states halve with the unknown top bit drawn Bernoulli(1/2)), and the glide is the chain's killed first-passage walk. Together these combine walk_validation's correlation with tail_decomposition's residue structure.

**Aggregate fit** (tail MAE vs empirical, k = 1..160):

| model | weighted tail MAE |
|---|---:|
| M2 correlated (flat) | 0.00023 |
| M3 class mixture | 0.00025 |
| M4 residue automaton | 0.00030 |

**Per-class fit** (mean tail MAE across the 256 classes):

| model | per-class tail MAE |
|---|---:|
| M3 class mixture | 0.01141 |
| M4 residue automaton | 0.00030 |

* M4 improves the per-class fit by **38.0x**

**Heaviest classes** (top 5 by mean glide, n mod 256; P(glide > 50)):

| class | forced prefix | count | mean | empirical | M2 flat | M3 class | M4 auto |
|---:|---|---:|---:|---:|---:|---:|---:|
| 255 | `UDUDUDU` | 7812 | 52.7 | 0.3839 | 0.0109 | 0.1135 | 0.3965 |
| 191 | `UDUDUDU` | 7812 | 40.8 | 0.2166 | 0.0109 | 0.1135 | 0.2222 |
| 127 | `UDUDUDU` | 7813 | 40.7 | 0.2187 | 0.0109 | 0.1135 | 0.2222 |
| 27 | `UDUDDUD` | 7813 | 40.6 | 0.2157 | 0.0109 | 0.0306 | 0.2222 |
| 159 | `UDUDUDU` | 7812 | 40.4 | 0.2174 | 0.0109 | 0.1135 | 0.2222 |

* Class weights are empirical (count/n); the M3/M4 mixtures reconstruct the aggregate by construction.
* Even classes die at step 1 (forced prefix `D` -> glide = 1): half the classes are deterministic, which is most of why the flat iid walks misfit.
* M4 carries the *residual* position-level residue information that M3 cannot: after the forced prefix the state is still a known residue, and its future transitions stay class-dependent (e.g. class 255's prefix ends in a state whose next halving lands on another odd residue more often).
* If M4's residual is at sampling noise (~1/sqrt(n)), the correlation + residue effects fully explain the glide distribution - closing the arc of terras_decay -> tail_decomposition -> walk_validation -> M3/M4.
