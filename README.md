# Collatz Conjecture Explorer

Tools for running the Collatz (3n+1) conjecture, **logging every number run**,
and generating statistics that are relevant to the conjecture.

**Current data**: `collatz_lab.db` holds **1 .. 5,000,000,000 COMPLETE and
verified** trajectories (5 billion starts, "coverage complete: no gaps",
186 GB) as of Nov 3, 2026 - built with the GPU bulk pipeline (RX 580,
~1.08M rows/s scan). Run `python3 -m collatzlab status` to confirm.

There are two generations of tooling in this directory:

1. **`collatzlab/`** - the current application (Python package + CLI + tests).
   Start here.
2. **The original prototype scripts** - now in `prototypes/` (`collatz.py`,
   `collatz_gui.py`, `summary.py`, `peak.py`, `histogram.py`, `scatter.py`,
   `benford.py`, `oddsEvens.py`) together with their charts, state file and
   demo database. The data stays at the root (`collatz_data.csv`, 233M
   rows) next to the `collatz/` virtualenv. Kept for reference;
   `collatzlab` can import the old CSV so nothing is lost. The scripts
   anchor their paths (data at the root, outputs in `prototypes/`), so run
   them from anywhere - e.g. `python3 prototypes/summary.py`.

---

## collatzlab

Runs the Collatz map over ranges of starting numbers, stores one row per
starting number (and optionally every value visited along every trajectory),
and computes statistics of relevance to the conjecture.

### Quick start

```sh
cd ~/projects/collatz-conjecture

# run the conjecture for every start in 1 .. 1,000,000 (takes ~5s)
python3 -m collatzlab run --start 1 --end 1000000

# look at one hailstone sequence
python3 -m collatzlab trajectory 27

# compute statistics
python3 -m collatzlab stats

# write a full markdown report + PNG charts to reports/
python3 -m collatzlab report

# what is logged so far?
python3 -m collatzlab status
```

`./collatzlab.sh` is a launcher that works from any directory. Only the
Python standard library is required; charts need `matplotlib` (optional -
the report degrades gracefully to text).

### Commands

| command | purpose |
|---|---|
| `run --start N --end M` | compute + log every start in [N, M]; resumable, Ctrl+C-safe |
| `run ... --workers N` | parallel scanning: N compute workers feeding one writer (1.5-2x+ speedup) |
| `resume --end M` | continue from the saved state (`meta.next_number`) |
| `--log-trajectories` | (on `run`) also log **every value visited** in every trajectory into `visits` |
| `--max-steps G` | safety guard: a trajectory exceeding G steps is logged as `guard_exceeded` instead of hanging - a potential counterexample would be recorded, not lost |
| `status` | rows logged, range, resume point, guard hits, db size |
| `dashboard` | rolling live statistics during a scan (exact cumulative stats from cheap delta aggregates; `--once` for scripts) |
| `trajectory N [--full]` | pretty-print the hailstone sequence with a log-scale trail, cross-checked against the logged row |
| `stats [--sections a,b,...]` | print any of the analysis sections below |
| `records [--top K]` | champion (record-setting) numbers |
| `report [--output f.md]` | full markdown report + charts (`reports/`, `reports/charts/`) |
| `import-csv FILE` | import the legacy `collatz_data.csv` (preserves richer local rows) |
| `export-csv FILE` | export the sequences log |
| `export-trajectories FILE` | stream **full trajectories** (every visited value) to Parquet or gzip CSV in constant memory |
| `compact` | losslessly compact the database (smaller on disk, verified) |
| `serve` | **local web UI**: dashboard + interactive trajectory explorer (browser) |
| `bench` | engine benchmark |

### The web UI

`collatzlab serve` starts a local, dependency-free web application
(127.0.0.1:8172 by default; `--port`, `--charts-dir` to customise):

* **dashboard** (`/`) - status cards, delay records, champions, chart gallery
* **trajectory explorer** (`/trajectory?n=N`) - interactive canvas chart of
  any hailstone sequence, with a live cross-check against the logged row
* **JSON APIs** (`/api/status`, `/api/overview`, `/api/records`,
  `/api/delay-records`, `/api/trajectory`, `/api/charts`) for scripting

Expensive aggregates are computed once in the background and cached (the
API answers `202 {"status": "computing"}` until ready), so the UI stays
responsive even over billion-row databases. Everything is read-only.

### Other maps (`--map`)

Every scan and analysis command (`run`, `resume`, `status`, `trajectory`,
`stats`, `report`) takes `--map`, for maps of the form n -> an+b on odd n
(a odd, b odd). The default is `3n+1`, which behaves exactly as before.
The control map `3n-1` (= 3n+1 on the negative integers) has three known
cycles, with smallest members 1, 5 and 17.

```sh
python3 -m collatzlab run --map 3n-1 --end 100000000 --workers 2
python3 -m collatzlab status --map 3n-1
python3 -m collatzlab stats --map 3n-1 --sections cycle_basins
python3 -m collatzlab stats --map 3n-1 --sections map_comparison --sample 200000
```

* Each map has its own database. Without `--db`, non-default maps use
  `/mnt/data/collatzDatabase/collatz_<map>.db` (e.g. `collatz_3n-1.db`).
  Opening a database with the wrong `--map` is refused (exit code 2).
* An orbit ends at the smallest member of the cycle it reaches; `steps`
  counts the steps to get there (for 3n+1 this is the usual total
  stopping time). Starts that end in a cycle other than the one through 1
  get a row in the `cycle_starts` table (`start`, `cycle`).
* `glide` is NULL with no guard flag when an orbit never drops below its
  start (the cycle minima 5 and 17 under 3n-1).
* A cycle not found at start-up is detected when an orbit hits the step
  guard, recorded in `meta.cycles_discovered`, and reported by `run`.
* Sections: `cycle_basins` (share of starts per cycle, by digit length
  and residue class mod 256) and `map_comparison` (M2/M3/M4 glide-tail
  fits for 3n+1 and 3n-1 on the same sample; opt-in by name because it
  runs two full model DPs).

Results for 1 .. 100,000,000 under 3n-1 are in
`reports/cycle_basins_3n-1.md` and `reports/map_comparison.md`.

### What gets logged

SQLite database (`collatz_lab.db` by default; WAL mode):

* **`sequences`** - one row per starting number run: `start`, `steps`
  (total stopping time), `peak`, `peak_index`, `odd_steps`, `glide`
  (Terras' tau: steps to first drop below start), `guard_hit` (NULL =
  resolved; 1 = safety guard exceeded). Even steps are exactly
  `steps - odd_steps` and are not stored.
* **`visits`** - optional full trajectory log: one row per value visited per
  trajectory (`start`, `step`, `value`). This is literally "all of the numbers
  run"; it multiplies storage by the average trajectory length (~100-300x),
  so enable it per run for ranges you want to study in full.
* **`meta`** - resume point and run bookkeeping.

### Keeping the database small

`collatzlab compact` rewrites the table losslessly and VACUUMs: it drops
redundant storage (the derived even-steps column and the per-row status
text) and repacks pages - typically ~25-35% smaller - then proves nothing
was lost by comparing exact aggregate checksums before and after. Add
`--drop-steps-index` to also drop the steps index (a bit smaller still,
slower histograms). Run it any time the scan is paused; new rows written
afterwards use the compact schema automatically.

Note that `stats` and `report` aggregate over the logged rows with SQL:
instant on million-row databases, several minutes on the 233M+ row datasets.
`status` is always fast (O(log n) lookups). The trajectory-based sections
(`terras`, `syracuse`) work on a random sample and stay fast regardless of
database size.

### Operational notes (big databases)

* **Memory safety**: SQLite temporary structures (sorts, GROUP BY spools)
  are configured to spill to real disk (`temp_store=FILE`, `SQLITE_TMPDIR`
  set to the database's directory) - never to `/tmp`, which is tmpfs
  (RAM-backed) on some systems and turns big aggregations into OOM kills.
  A full report over 233M rows runs in well under 200 MB of RSS.
* **Read-only commands** (`status`, `stats`, `records`, `report`,
  `trajectory`, `export-csv`) open the database with `mode=ro` and never
  take write locks, so they are safe to run while a scan is writing.
* **Counterexample accounting**: trajectories that exceed `--max-steps` are
  logged with `status='guard_exceeded'` (and `steps=NULL`) and surfaced by
  `status`, `stats` and `report`. The partial `idx_guard` index keeps those
  lookups instant at any table size.
* The scan is the hot path: `run`/`resume` commit in batches, store the
  resume point transactionally, and are Ctrl+C-safe at any moment.

### The legacy dataset

`collatz_data.csv` (7.3 GB, 233,265,781 rows, computed with the original
scripts) has been imported into `collatz_lab.db` with
`python3 -m collatzlab import-csv collatz_data.csv`, so the analyses cover
every starting number from 1 to 233,265,781. Rows computed with the new
engine (which carry extra fields) are preserved by the import.

### Statistics (all conjecture-relevant)

* **overview** - counts, mean/median/stdev/quantiles of stopping times,
  peak excursions, odd/even mix, guard hits (possible counterexamples).
* **records** - *champion numbers*: starts that set a new record total
  stopping time (the "hardest" numbers, e.g. 27, 255, 1711...) and new peak
  records.
* **delay_records** - the hardest number for every digit-length class
  (1-digit: 9, 2-digit: 97, 3-digit: 6171...): the classic delay-records
  table, with runners-up.
* **distribution** - stopping-time histogram and peak/start ratio histogram.
* **parity** - odd (3n+1) vs even (halving) step mix; the observed odd
  fraction below 1/2 is the statistical shadow of the conjecture's downward
  drift.
* **residue** - mean stopping time by n mod 2^k: shows the well-known
  residue-class structure.
* **benford** - leading digits of peak values vs Benford's law, with
  chi-squared and Nigrini MAD conformity.
* **regression** - least-squares fit T(n) ~ a*log2(n) + b, with r^2.
* **glide_residue** - the exponent/predictor experiment: glide distribution
  per residue class (n mod 2^k) with fitted geometric tail rates and a
  predictor R^2 - how much glide variance the residue class explains.
* **terras** - Terras statistics: P(glide > k), the fraction of starts not
  yet dropped below their starting value after k steps (Terras' theorem says
  this tail vanishes for almost every n).
* **terras_decay** - Terras decay experiment: fitted decay rates per window
  for the empirical tail vs the *exact* coin-flip model curve (dynamic
  program, no simulation noise).
* **tail_decomposition** - explains the terras_decay anomaly: the glide
  tail decomposed per residue class (n mod 2^r), with the coin-flip model
  excess attributed exactly per class (contributions sum to the total
  excess). Finding: the tail is a *mixture of per-class geometrics*, and
  the "all-ones low bits" classes (n = 255 mod 256, ...) dominate the
  excess - see `reports/tail_decomposition.md`.
* **cycle_nearmiss** - the closest approaches to closing a non-trivial
  cycle: Syracuse chains walked to m odd steps, return gaps tracked while
  the chain stays above its start, compared against continued-fraction
  convergents of log2(3) (the Diophantine quantity behind all published
  cycle-length bounds). Finding: near-returns are *convergent-limited* -
  the best gap equals the (m=53, K=84) convergent gap - see
  `reports/cycle_nearmiss.md`.
* **cycle_theory** - the classical cycle-length machinery reproduced as
  tested code: Eliahou's admissible lengths (301,994a + 17,087,915b +
  85,137,581c, b > 0, ac = 0) enumerated from scratch, matching the
  published head (17,087,915 / 17,389,909 / 17,691,903), plus the
  convergent scaffolding and the Simons/de Weger + Hercher exclusions.
* **cycle_gaps** - the Simons/de Weger gap equations, reproduced as
  tested code (Acta Arith. 117 (2005), from the definitions): the chain
  equation machinery + fundamental gap inequality 0 < Lambda < sum 1/x_i
  (trivial-cycle check Lambda = log(4/3)); Crandall's Lemma 1 /
  Corollary 2 (K > 9.0241e8, n = 20 - recomputed); the full Lemma 10 /
  Corollary 11 q_n table (15/15 rows reproduced at X0 = 5*2^60); and
  the Theorem 3(c) survivor pairs for m = 76, 77 all verified to obey
  0 < Lambda < m/X0 (Lambda ~ 1e-17, the Diophantine smallness that
  drives everything) - see `reports/cycle_gaps.md`.
* **walk_validation** - validates the Terras random-walk model of glides
  across magnitudes 10^3..10^9 with three exact DP walks: the literature
  coin-flip law, an iid walk with the *measured* step law, and the
  *correlated* walk (up-steps never repeat - the 3n+1 parity forcing).
  Finding: the correlated walk reproduces the empirical tail to 4e-4
  (30x better than either iid walk) - see `reports/walk_validation.md`.
* **champion_extremes** - champions vs extreme-value theory over the full
  database: the trend constant derived from the walk drift (7.228) matches
  the population fit (7.238) to 0.14%; champion counts explained vs the
  i.i.d. record baseline (69 vs 22 = trend growth); band maxima measured
  against the parameter-free envelope (151% of the normal reference -
  first-passage tails are right-skewed) - see
  `reports/champion_extremes.md`.
* **class_walk_validation** - the combined models (M3 + M4): each residue
  class contributes its exact forced step prefix (class bits fix the first
  r-1 directions) followed by the correlated walk (M3), and the residue
  automaton walk (M4) makes the map mod 2^r a Markov chain (odd states map
  to 3v+1 - immediately even, so the parity correlation *emerges*; even
  states halve with a Bernoulli(1/2) fresh top bit) with the glide as its
  killed first-passage walk. All aggregates sit at the sampling-noise
  floor; *per-class*, M3 leaves a 38x larger residual than M4 (0.0114 ->
  0.0003), and M4 resolves exactly the spread M3 cannot (class 255: model
  0.397 vs empirical 0.384 at P(glide > 50); classes 191/127/159: 0.222
  vs ~0.217) - see `reports/class_walk_validation.md` and
  `reports/prior_art.md` for the literature context.
* **residue_spectrum** - the M4 chain's spectrum & walk memory. The
  centered parity autocorrelation is *exactly* a(k) = (-1/2)^k (one-line
  proof: E[g_{k+1} | g_k] = -g_k/2 - parity forcing + fresh-bit model),
  the stationary up-rate reproduces the Terras 1/3, unconditioned mixing
  takes 21 steps, and the surviving walk's per-step up-fraction is
  tracked by M4 to 2e-4 where the flat law errs ~0.10. The heavy classes
  turn out to be the long **UDU... alternators** (each U-D pair multiplies
  by 3/2 - an upward ramp; class 255 alternates exactly past the prefix)
  - see `reports/residue_spectrum.md`.
* **class_walk_population** - the M3/M4 validation against **population**
  aggregates over all 4.77e9 rows with recorded glide (exact empirical
  tails - no sampling noise, so the residual is *pure model error*):
  per-class M3 = 1.16e-2 vs **M4 = 8.1e-7 (14,000x better)**; aggregate
  M4 = 2.2e-7, and the heaviest-class tails match the population truth
  to 4 decimals. Full-table scan, run explicitly
  (`--sections class_walk_population`), never part of 'all' - see
  `reports/class_walk_population.md`.
* **syracuse** - odd-only (Syracuse) compression: halving-run lengths k and
  the geometric-mean multiplicative drift per odd step (heuristic value 3/4;
  drift < 1 is what makes trajectories collapse).

### Development

```sh
python3 -m unittest discover tests     # 41 tests (run again with the
                                       # collatz/ venv python to also cover
                                       # the Parquet export path)
python3 tests/spot_check_csv.py        # engine vs legacy CSV ground truth
python3 tests/spot_check_random.py --db collatz_lab.db --start A --end B
```

The engine is validated three ways: a naive reference implementation on
1..300 (all fields incl. glide and peak index), known values (27 -> 111
steps, peak 9,232), and spot-checks against the independently produced
233M-row legacy CSV.

### Performance

The engine uses a tail cache that composes statistics across shared
trajectory tails: ~195,000 starting numbers/second for sequential scans on
this machine (Python 3.14), about 150x the original prototype. Scanning
1..10^8 takes roughly 10 minutes; Ctrl+C commits and saves the resume point.

### GPU-ready bulk pipeline (prototype)

`bulk-scan` / `bulk-import` implement the pipeline a GPU run needs - the
same code path with or without one:

```sh
collatzlab bulk-scan --start 1000000001 --end 1100000000 --out scan.bin   # kernel -> packed binary
collatzlab bulk-import scan.bin --db collatz_lab.db                        # packed -> sqlite (fast)
collatzlab bulk-pipeline --db collatz_lab.db --start 1000000001 --end 1100000000  # both stages overlapped
collatzlab bulk-bench --start 1000000001 --end 1005000000                  # measure + verify
```

* The OpenCL C kernel ships ready (`collatzlab/bulk.py`); `--backend auto`
  uses the GPU when a device is present and an exact-semantics CPU fallback
  otherwise. `collatzlab bulk-scan --backend opencl` fails loudly if the
  device is missing. Note: `pyopencl` lives in the `collatz/` venv - run
  GPU work under `./collatz/bin/python`, or `auto` silently uses the CPU
  fallback.
* Packed records are 36 bytes (start, peak, steps, peak index, odd, glide,
  flags) with explicit guard/overflow flags; bulk-import streams them into
  SQLite in large single-transaction batches.
* Measured on this machine (RX 580 via rusticl):
  **kernel 1,069,264 rows/s on the GPU** (30x the CPU kernel fallback),
  bulk-import 573k rows/s, **pipeline total 373k rows/s end-to-end
  (5.1x the standard scanner)** - output verified checksum-identical to
  the standard scanner on every backend. The pipeline is now
  import-bound; a GPU makes the SQLite writer the bottleneck again.
* Enablement: `sudo pacman -S opencl-mesa` (rusticl) is all that is
  needed - stale ICD registrations (e.g. a leftover `amdocl64.icd` from a
  removed AUR driver, which aborts the loader with an LLVM error) are
  auto-filtered at probe time. If a device still does not appear, export
  `RUSTICL_ENABLE=radeonsi` to whitelist the AMD driver explicitly.

### Shipped: the former "future work" list

All four ideas previously listed here are now implemented:

* **Parallel scanning** - `run/resume --workers N` splits the range into
  chunks computed by worker processes; one writer commits each chunk with
  its resume marker in a single transaction (identical output to serial,
  verified by tests; ~1.7x at 4 workers on this machine).
* **Rolling statistics dashboard** - `collatzlab dashboard` shows exact
  cumulative statistics over a live scan using cheap delta aggregates
  (frontier, rate, ETA, mean steps, champion, highest peak, guard hits).
* **Delay records by digit length** - the `delay_records` stats section and
  chart: the hardest number per magnitude class.
* **Streaming trajectory export** - `collatzlab export-trajectories` writes
  every visited value to Parquet (zstd, via pyarrow) or gzip CSV in constant
  memory, computed live or streamed from the `visits` log.

Ideas for what could come next:

* Paper track: the gap equations are DONE (`cycle_gaps`) - the remaining
  work is writing; optional extensions: the near-miss scan of the 5e9
  database, or the 3n-1 control-map experiments.
* Cycle-side: search near-misses in the 5e9 database (now complete and
  verified).

Shipped since: the **overlapped bulk pipeline** is done (`bulk-pipeline`:
scan chunk i+1 while importing chunk i - 287k -> 346k rows/s on a
2-chunk benchmark, approaching the ~400k import bound at scale), the
**browser visualisation** is done - see "The web UI"
above (`collatzlab serve`), **distributed scanning** is done - see
below, the **exponent/predictor experiments** are done (`glide_residue`
and `terras_decay` sections; results in `reports/experiments.md`), the
**GPU-ready bulk pipeline** is done (see above), the research
follow-up **tail_decomposition** explains the terras tail anomaly
(result in `reports/tail_decomposition.md`), **cycle_nearmiss**
maps the closest approaches to non-trivial cycles, limited by the
continued-fraction convergents of log2(3) (`reports/cycle_nearmiss.md`),
**cycle_theory** reproduces Eliahou's bounds as tested code,
**walk_validation** validates the random-walk model with the parity
correlation (`reports/walk_validation.md`), and **M4** (the residue
automaton walk, in `class_walk_validation`) closes the per-class glide
residual 38x to the sampling-noise floor (`reports/class_walk_validation.md`).
The **5e9 GPU campaign** completed Nov 3, 2026: 1..5,000,000,000 verified.

### Distributed scanning

Any machine can compute a shard (an ordinary collatzlab database covering
one range), and the coordinator folds them together:

```sh
# 1. plan the campaign (prints per-machine commands)
collatzlab plan --start 1000000001 --end 1500000000 --machines 4

# 2. on each machine (resumable, parallel per machine):
collatzlab run --db collatz_shard_1.db --start 1000000001 --end 1125000000 --workers 4

# 3. gather the shards on one machine and merge (exact, idempotent):
collatzlab merge --into collatz_lab.db collatz_shard_*.db

# 4. verify nothing is missing (exit code 1 if gaps remain):
collatzlab gaps --db collatz_lab.db
```

`merge` reports per-shard accounting (new vs already-present rows), keeps
the master's rows on conflicts, and prints the master's checksum;
`--include-visits` also merges full trajectory logs. Shards must be in the
compact schema (`collatzlab compact` upgrades old ones). The merged result
is verified identical to a serial run by checksum.
