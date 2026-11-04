# Residue automaton spectrum & walk memory

The residue automaton mod 2^8 as a Markov chain (odd states map to 3v+1 - immediately even; even states halve with a Bernoulli(1/2) fresh top bit). Part A measures the chain's direction-process memory; Part B checks the *surviving* walk's per-step up-fraction against the 2,000,000-start sample.

**Part A - chain memory** (centered parity autocorrelation; the chain law is exactly a(k) = (-1/2)^k):

| k | chain a(k) | (-1/2)^k | empirical |
|---:|---:|---:|---:|
| 0 | +1.0000 | +1.0000 | +1.0000 |
| 1 | -0.5000 | -0.5000 | -0.5941 |
| 2 | +0.2500 | +0.2500 | +0.2490 |
| 3 | -0.1250 | -0.1250 | -0.3124 |
| 4 | +0.0625 | +0.0625 | +0.0340 |
| 5 | -0.0312 | -0.0312 | -0.1374 |
| 6 | +0.0156 | +0.0156 | -0.0811 |
| 7 | -0.0078 | -0.0078 | -0.0820 |
| 8 | +0.0039 | +0.0039 | -0.0966 |
| 9 | -0.0020 | -0.0020 | -0.0844 |
| 10 | +0.0010 | +0.0010 | -0.0788 |
| 11 | -0.0005 | -0.0005 | -0.1016 |
| 12 | +0.0002 | +0.0002 | -0.0746 |

* The closed form holds *exactly* in the automaton: E[g_{k+1} | g_k] = -g_k/2 because P(U|U)=0 (exact parity forcing) and P(U|D)=1/2 (the fresh-bit model) - the whole correlation ladder is fixed by the lag-1 coefficient.  The empirical column pools pairs from surviving trajectory segments (non-stationary, survivorship-conditioned): the least-conditioned lags land near the law (a(2) = +0.25), odd lags run more negative, and deep lags plateau near -0.08 - that plateau is the trajectory *boundary constraint* (a survivor must net-drift upward), not chain memory.
* Stationary up-rate (mass on odd states): **0.333333** vs measured p_up 0.333186 - the chain reproduces the Terras 1/3 up-rate.
* Unconditioned mixing: every starting residue reaches TV < 0.01 of stationarity within **k = 21** steps - direction memory is short-ranged without the killing barrier.

**Part B - surviving walk's up-fraction** (P(U at step k | alive at step k-1), classes by mean glide):

| k | emp 255 / flat / M4 | emp 191 / flat / M4 | emp 127 / flat / M4 |
|---:|---:|---:|---:|
| 1 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| 2 | 0.000 / 0.000 / 0.000 | 0.000 / 0.000 / 0.000 | 0.000 / 0.000 / 0.000 |
| 3 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| 4 | 0.000 / 0.000 / 0.000 | 0.000 / 0.000 / 0.000 | 0.000 / 0.000 / 0.000 |
| 5 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| 6 | 0.000 / 0.000 / 0.000 | 0.000 / 0.000 / 0.000 | 0.000 / 0.000 / 0.000 |
| 7 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| 8 | 0.000 / 0.333 / 0.000 | 0.000 / 0.333 / 0.000 | 0.000 / 0.333 / 0.000 |
| 9 | 1.000 / 0.333 / 1.000 | 1.000 / 0.333 / 1.000 | 1.000 / 0.333 / 1.000 |
| 10 | 0.000 / 0.333 / 0.000 | 0.000 / 0.333 / 0.000 | 0.000 / 0.333 / 0.000 |

**Profile fit** (MAE over k = 1..40; post-prefix over k = 8..40; endpoint column = P(U at step 40)):

| class | n | mean glide | flat MAE | M4 MAE | flat/M4 MAE post-prefix | emp / flat / M4 at k=40 | alive at 40 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 255 | 7812 | 52.7 | 0.1203 | 0.0005 | 0.1459 / 0.0006 | 0.315 / 0.333 / 0.309 | 4427 |
| 191 | 7812 | 40.8 | 0.1057 | 0.0013 | 0.1281 / 0.0016 | 0.326 / 0.333 / 0.301 | 2649 |
| 127 | 7813 | 40.7 | 0.1064 | 0.0006 | 0.1290 / 0.0008 | 0.301 / 0.333 / 0.301 | 2668 |
| 27 | 7813 | 40.6 | 0.1147 | 0.0010 | 0.1390 / 0.0012 | 0.318 / 0.333 / 0.301 | 2660 |
| 159 | 7812 | 40.4 | 0.1066 | 0.0011 | 0.1292 / 0.0013 | 0.287 / 0.333 / 0.301 | 2632 |
| *all odd classes* | - | - | 0.0376 | 0.0002 | 0.1013 / 0.0002 | - | - |

* a(1) < 0 is the parity forcing in correlation form: an up-step is *always* followed by a down-step.
* The class structure lives in the *early* post-prefix profile, and it has a concrete form: the heavy classes are the long **UDU... alternators**.  Each U-D pair multiplies the value by 3/2 > 1, so an alternating run is an upward ramp; class 255's empirical profile stays exactly 1/0/1/0 past the prefix where the flat law breaks at k = 8 (see Part B table).  These early differences *compound* into the per-class tail constants - the quasi-stationary survivorship effect behind class 255's 120x tail.  By k = 40 the surviving walk's up-rate has nearly equilibrated (near - not at - the unconditioned 1/3) with only small class residuals, which M4 still resolves where the flat law cannot.
* This is exactly the information M4 folds into its per-class tails (the 38x residual closure in class_walk_validation).
* Even classes die at step 1 and are excluded from Part B; their prefix `D` fixes everything.
