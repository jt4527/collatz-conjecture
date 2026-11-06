# Simons-de Weger gap equations (reproduced)

The Simons-de Weger gap equations for m-cycles, reproduced as tested code from "Theoretical and computational bounds for m-cycles of the 3n+1 problem" (Acta Arith. 117 (2005) 51-70; author preprint v1.44).  Every constant below is computed here from the definitions; published values are quoted only for comparison.

**Chain machinery.** Minima x_i = 2^k_i a_i - 1, maxima y_i = 3^k_i a_i - 1 = 2^l_i x_{i+1}; closure is the chain equation 3^k_i a_i - 1 = 2^(k_{i+1}+l_i) a_{i+1} - 2^l_i, with det M = (-1)^(m-1) Delta, Delta = 2^(K+L) - 3^K.  The fundamental gap inequality is 0 < Lambda = (K+L)log2 - K log3 < sum 1/x_i.  Trivial cycle check (k=l=a=1): Lambda = log(4/3) = 0.287682 < 1 = sum 1/x_i ✓.

**Convergents of delta = log2(3)** (high-precision Decimal; partial quotients [1, 1, 1, 2, 2, 3, 1, 5, 2, 23, 2, 2, 1, 1, 55, ...]):

| n | q_n |
|---:|---:|
| 19 | 397,573,379 |
| 20 | 6,189,245,291 |
| 21 | 6,586,818,670 |
| 30 | 483,615,324,366,283 |
| 31 | 5,750,934,602,875,680 |
| 32 | 6,234,549,927,241,963 |
| 33 | 130,441,933,147,714,940 |
| 34 | 267,118,416,222,671,843 |

**Crandall Lemma 1 / Corollary 2.** K > min(q_n, 2 x_min/(q_n + q_(n+1))) for any convergent n >= 4; maximising over n at X0 = 5*2^60 gives K > 902,407,430.1179 at n = 20 (published: 9.0240e8 at n = 20) - **reproduced**.


**Lemma 10 / Corollary 11** (q_n + q_{n+1} <= (log 2) X0/m  =>  K > q_n, at X0 = 5*2^60):

| m range | n | K > q_n | reproduced n |
|---|---:|---:|:---:|
| 1-6 | 34 | 267,118,416,222,671,843 | ✓ |
| 7-10 | 33 | 130,441,933,147,714,940 | ✓ |
| 11-29 | 32 | 6,234,549,927,241,963 | ✓ |
| 30-333 | 31 | 5,750,934,602,875,680 | ✓ |
| 334-640 | 30 | 483,615,324,366,283 | ✓ |
| 641-4,367 | 29 | 431,166,034,846,567 | ✓ |
| 4,368-8,262 | 28 | 52,449,289,519,716 | ✓ |
| 8,263-62,412 | 27 | 11,571,718,688,839 | ✓ |
| 62,413-225,312 | 26 | 6,162,414,764,360 | ✓ |
| 225,313-345,300 | 25 | 5,409,303,924,479 | ✓ |
| 345,301-648,401 | 24 | 753,110,839,881 | ✓ |
| 648,402-4,486,354 | 23 | 137,528,045,312 | ✓ |
| 4,486,355-19,683,486 | 22 | 65,470,613,321 | ✓ |
| 19,683,487-55,451,899 | 21 | 6,586,818,670 | ✓ |
| 55,451,900-312,750,582 | 20 | 6,189,245,291 | ✓ |

* The m = 312,750,583-527,875,034 row is Crandall Corollary 2 (K > 9.0240e8); m >= 527,875,035 gives K > 1.7095m via L >= m - both quoted, not recomputed.

**Theorem 3(c) candidates** (m = 76, 77): Lambda computed exactly per published (K, L) pair; the fundamental inequality 0 < Lambda < m/X0 must hold:

| m | K | L | Lambda | 0 < L < m/X0 |
|---:|---:|---:|---:|:---:|
| 76 | 117,972,833,293,231,014 | 69,009,683,580,368,485 | 1.225e-17 | ✓ |
| 76 | 124,207,383,220,472,977 | 72,656,661,496,678,846 | 7.021e-18 | ✓ |
| 76 | 130,441,933,147,714,940 | 76,303,639,412,989,207 | 1.793e-18 | ✓ |
| 77 | 117,972,833,293,231,014 | 69,009,683,580,368,485 | 1.225e-17 | ✓ |
| 77 | 124,207,383,220,472,977 | 72,656,661,496,678,846 | 7.021e-18 | ✓ |
| 77 | 130,441,933,147,714,940 | 76,303,639,412,989,207 | 1.793e-18 | ✓ |
| 77 | 254,649,316,368,187,917 | 148,960,300,909,668,053 | 8.815e-18 | ✓ |

* Version note: the constants above follow the updated author preprint v1.44 (2010) - Theorem 3 gives no nontrivial m-cycles for m <= 75 with candidates for m = 76, 77 at xmin > 5.7646e18.  The published Acta Arith. 117 (2005) version states m <= 68 (Theorem 3(b)) with candidates for 69 <= m <= 72 at xmin > 3.3889e17.
* All candidate Lambdas are positive and below m/X0: every published survivor pair satisfies the fundamental gap constraints, exactly as required.
* The Lambda magnitudes (~1e-17) are the Diophantine smallness that forces (K+L)/K toward convergents of log2(3) - the same effect our cycle_nearmiss measured empirically (best near-return gap = the (53,84) convergent gap).
* Referenced, not reproduced: the transcendence lower bound (Rhin/Matveev linear forms in logarithms, Lemma 12) and the section-6 lattice reductions that eliminate m <= 75; the X0 = 5*2^60 search bound is Oliveira e Silva's (our own scan reaches 5e9 - nine orders of magnitude short of the 5.76e18 needed to close m = 76, 77).
