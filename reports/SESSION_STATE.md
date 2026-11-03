# Session state - Nov 3

## Where things stand
* Master database `collatz_lab.db`: **1 .. 2,000,000,000 COMPLETE and
  verified** ("coverage complete: 1 - 2,000,000,000 (no gaps)"; compact
  finished with "all aggregates identical - no data lost"). 76 GB.
  **GPU campaign running** (Nov 3 afternoon): extending to
  **5,000,000,000** via chunked bulk-scan (GPU) + bulk-import, 250M-row
  chunks, one packed file at a time (`/tmp/gpu_campaign.sh`, log
  `/tmp/campaign.log`, ~2h). Post-checks (gaps) run automatically.
* **GPU IS LIVE** (Nov 3): `opencl-mesa` (rusticl) + `RUSTICL_ENABLE=radeonsi`
  exposes the RX 580. Measured (bulk-bench 5M, checksums identical):
  kernel **1,069,264 rows/s** (30x CPU kernel), pipeline total
  **373,421 rows/s** (5.1x the standard scanner). The pipeline is now
  import-bound (bulk-import 573k rows/s is the limiter).
  NOTE: a stale `amdocl64.icd` in /etc/OpenCL/vendors crashes platform
  enumeration (LLVM abort); collatzlab now auto-filters stale ICDs at
  probe time (`_sanitize_icd_vendors`), so no env workaround is needed -
  but `sudo rm /etc/OpenCL/vendors/amdocl64.icd` is still the clean fix.
  `bulk-bench` gained `--backend auto|cpu|opencl` (default auto).
* Research (both user topics advanced):
  - `tail_decomposition` (reports/tail_decomposition.md): terras anomaly
    is a mixture of per-class geometrics; "all-ones low bits" classes
    dominate (n = 255 mod 256 is 120x the model at k=50; R2 0.69 @ 256).
  - `cycle_nearmiss` (reports/cycle_nearmiss.md): near-returns are
    convergent-limited - best gap 2.09e-3 = the (53,84) convergent gap of
    log2(3); 0 exact returns in 2M odd starts to depth 64.
  - `cycle_theory`: Eliahou's admissible lengths reproduced as tested code
    (head 17,087,915 / 17,389,909 / 17,691,903 verified).
* Tests: 92 passing (1 skipped) in both system python and `collatz/` venv.
* Git: pushed through the OpenCL/GPU enablement commit (Nov 3).

## Research program (user's chosen topics)
1. **Statistical heuristics / random walk models** - first priority -
   **COMPLETE** (all four experiments shipped):
   - terras_decay: anomaly found (heavier-than-model glide tail)
   - tail_decomposition: explained (mixture of per-class geometrics;
     "all-ones low bits" classes dominate)
   - walk_validation: validated (correlated walk - up-steps never repeat -
     reproduces the tail to 4e-4, 30x better than iid)
   - champion_extremes: extremes checked (trend constant derived from
     drift matches population to 0.14%; champion counts explained vs
     i.i.d. baseline; far tail = first-passage, 151% of normal envelope).
   - class_walk_validation (M3+M4): the combined models. M3 (class prefix +
     correlated walk) reaches the sampling-noise floor in aggregate; M4
     (residue automaton mod 2^r - odd states map to 3v+1 = immediately
     even, so the parity forcing *emerges*; even states halve with a
     Bernoulli(1/2) fresh top bit; glide = killed first-passage walk)
     closes the per-class residual 38x (0.0114 -> 0.0003, at noise floor)
     and resolves exactly the spread M3 cannot: class 255 predicted 0.397
     vs empirical 0.384 at P(glide>50); 191/127/159 predicted 0.222 vs
     ~0.217 (M3 had all of them at 0.1135).
   Full story in reports/{tail_decomposition,walk_validation,
   champion_extremes,class_walk_validation}.md.

## Paper track (agreed with user 2026-11-03)
* Target: "A quantitative decomposition of Collatz glide times: correlated
  walks, residue classes, and extremes at 5x10^9 scale" - experimental
  mathematics (Experimental Mathematics / JIS / Math. Comp. note).
* M4 (residue automaton + per-class closure) is DONE - see above; the
  theory piece now exists in tested code. Spectrum/mixing analysis and
  the full-DB 5x10^9 rerun are the remaining technical pieces.
* reports/prior_art.md holds the verified literature reading list
  (Terras 1976, Krasikov-Lagarias, Tao 2022, Eliahou, Simons/de Weger,
  Hercher 2023, Tremblay generalized-mappings series - the closest prior
  art to M4 - plus the novelty map the review must check).
* Human-led next: literature review to pin the novelty boundary.
2. **Lower bounds on non-trivial cycles** - second priority.
   Verified context: Eliahou 1993 (lengths >= 17,087,915 for Min > 2^40),
   Simons/de Weger (m >= 76..83), Hercher 2023 (m >= 92; 3*2^69 suffices
   for m >= 1.375e11). Done: `cycle_nearmiss` (reports/cycle_nearmiss.md)
   - near-returns are convergent-limited: best gap 2.09e-3 = the (53,84)
   convergent gap of log2(3), 0 exact returns in 2M odd starts to depth 64.
   Done: `cycle_theory` - Eliahou's admissible lengths reproduced as tested
   code (published head 17,087,915 / 17,389,909 / 17,691,903 verified).

## To resume
* GPU scanning: `collatzlab bulk-scan --start ... --end ... --out scan.bin`
  (backend auto picks the RX 580) then `collatzlab bulk-import scan.bin`.
  The device appears without env vars here (ICD filter handles the stale
  registration); if a fresh machine hides it, export
  `RUSTICL_ENABLE=radeonsi` to whitelist radeonsi explicitly.
* Scan: after `compact` finishes, `collatzlab gaps --db collatz_lab.db`
  for the formal hole check at 2e9.
* Web UI: `python3 -m collatzlab serve --db collatz_lab.db --port 8172 --charts-dir reports/charts`
* Housekeeping (optional): `rm collatz_shard_*.db*` (~19.5 GB, merged+verified);
  regenerate the full 2e9 report in background when the scan completes.
