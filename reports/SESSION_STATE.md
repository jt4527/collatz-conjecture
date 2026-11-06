# Session state - Nov 3 (end of day)

## Nov 5 update (user reading; agent continued solo)
* Charts for the new experiments shipped (`charts.py`): the M3/M4
  aggregate+class tail figures (sample & population), the (-1/2)^k
  autocorrelation ladder, and the per-class up-profile panels - the
  latter three are paper-figure candidates (real PNGs in
  reports/charts/ from the 2M runs).  tests/test_charts.py added.
* `bulk-pipeline` command: scan chunk i+1 while importing chunk i
  (two-process producer/consumer, bounded queue = at most one packed
  file waiting; scanner in a child process so OpenCL never shares the
  parent).  Verified identical to the serial path via schema_checksum
  (tests/test_bulk.py::TestPipeline).  Measured (2x15M chunks, RX 580):
  serial 287k rows/s (the harmonic bound of scan 1.08M + import ~400k)
  -> overlapped 346k (1.20x; steady-state with many chunks approaches
  the import stage rate ~400k instead of the harmonic).  The old ~570k
  estimate was optimistic - the import stage is the bound.  Traps
  found: (1) run GPU work under the venv (below); (2) under Python 3.14
  forkserver, scripts calling bulk_pipeline need the
  `if __name__ == "__main__"` guard (the CLI entry point has one).
* CLI: `--sections all,extra_name` now expands "all" in place, so the
  full report can include opt-in full-scan sections in one run.
* **Trap**: pyopencl is only installed in the `collatz/` venv - GPU work
  (bulk-scan/bulk-pipeline with backend auto/opencl) MUST run under
  `./collatz/bin/python`, else `auto` silently falls back to the CPU
  kernel (52k rows/s vs 1.07M - first spotted via a too-slow bench).
* Full 5e9 report + population figure: STOPPED before shutdown (was
  running 5.5h Nov 5 11:45-17:13, still in "computing statistics";
  killed - it is 100% regenerable and the DB was read-only).
  Rerun when wanted (venv/system either fine - no GPU involved):
  `collatzlab report --db collatz_lab.db --sections all,class_walk_population`
  - outputs reports/collatz_report.md + reports/charts/ incl. the
  population figure.  Tip: for JUST the population figure+report, a
  /tmp-style script calling class_walk_population(conn) + charts
  (~90 min) is the focused path; several of the "all" sections are
  slow full passes over 5e9 rows, which made this run balloon.


## Where things stand
* Master database `collatz_lab.db`: **1 .. 5,000,000,000 COMPLETE and
  verified** (`collatzlab status`: 5,000,000,000 sequences, range
  1 - 5,000,000,000, guard-exceeded 0; `start_bounds` = 1..5e9; campaign
  post-check printed "coverage complete: 1 - 5,000,000,000 (no gaps)").
  186 GB on disk (199.5 GB with WAL). The earlier 1..2e9 leg was
  compact-verified ("all aggregates identical - no data lost") at 76 GB.
* **GPU campaign COMPLETE** (Nov 3, 16:22 GMT): 12 x 250M chunks from
  2e9 to 5e9 via bulk-scan (GPU) + bulk-import, one packed file at a
  time (all scan_chunks/ files deleted after import; dir removed).
  Throughput: scan ~1.08M rows/s avg (RX 580), bulk-import ~420k rows/s
  avg (~595-603s per 250M chunk). Log: /tmp/campaign.log (note: /tmp
  is wiped on reboot; the numbers are preserved here).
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
  walks, residue classes, and extremes at 5x10^9 scale" - venue DECIDED
  (Nov 6): Experimental Mathematics primary, arXiv:math.NT first; JIS
  fallback (see paper/README.md TODO for the full rationale).
* M4 (residue automaton + per-class closure) is DONE - see above; the
  theory piece now exists in tested code.  The spectrum/mixing analysis
  (the (-1/2)^k law), the full-DB 5x10^9 population rerun (8e-7), and
  the Simons/de Weger gap equations (`cycle_gaps`: chain machinery,
  Crandall Lemma 1/Corollary 2 recomputed, Corollary 11 table 15/15,
  Theorem 3(c) candidates verified) are ALL DONE - every technical
  piece of the paper now exists in tested code.
* reports/prior_art.md holds the verified literature reading list
  (Terras 1976, Krasikov-Lagarias, Tao 2022, Eliahou, Simons/de Weger,
  Hercher 2023, Matthews "Markov chains and ergodic theory" 2011 +
  the Matthews/Watts/Leigh lineage - the closest prior art to M4 - plus the novelty map the review must check).
* Human-led next: literature review to pin the novelty boundary.
2. **Lower bounds on non-trivial cycles** - second priority.
   Verified context: Eliahou 1993 (lengths >= 17,087,915 for Min > 2^40),
   Simons/de Weger (m >= 76..83), Hercher 2023 (m >= 92; 3*2^69 suffices
   for m >= 1.375e11). Done: `cycle_nearmiss` (reports/cycle_nearmiss.md)
   - near-returns are convergent-limited: best gap 2.09e-3 = the (53,84)
   convergent gap of log2(3), 0 exact returns in 2M odd starts to depth 64.
   Done: `cycle_theory` - Eliahou's admissible lengths reproduced as tested
   code (published head 17,087,915 / 17,389,909 / 17,691,903 verified).

## To resume (Nov 7: submission day - work through the human checklist)
* STATE AT NOV 6 EOD: paper COMPLETE + reviewed 3 rounds (all findings
  fixed; bib errors corrected: Eliahou -> Discrete Math. 118 (1993)
  45-56, Hercher -> published JIS title). Submission kit DONE and
  pushed (0e0f30a): paper/arxiv_metadata.md (arXiv form sheet +
  endorsement plan), paper/cover_letter.md (3 fill-ins),
  paper/make_arxiv.sh (tested). Venue: Experimental Mathematics via
  arXiv:math.NT (cross-list math.PR, math.DS).
* TOMORROW'S WORK (user's checklist, paper/README.md tracks it):
  1. ORCID (orcid.org)
  2. arXiv account w/ OU email + ENDORSEMENT - the one real gate;
     arXiv policy (Jan 21, 2026) requires personal endorsement in the
     math domain for first-time authors. Routes + draft request email:
     paper/arxiv_metadata.md. (OU tutor route OR email a cited author -
     Hercher is the natural first ask.)
  3. Choose arXiv license (recommend CC BY 4.0)
  4. Fill [date]/[email]/optional reviewers in paper/cover_letter.md
  5. Verify T&F fee policy at Exp Math portal
  6. Submit arXiv (make_arxiv.sh bundle) -> submit Exp Math
  7. After acceptance: journal-ref/DOI on arXiv
* **Paper track** (see "Paper track" above + reports/prior_art.md):
  1. Simons/de Weger gap equations -> DONE (`cycle_gaps`, Nov 6):
     chain equation + fundamental gap inequality (trivial-cycle check),
     high-precision delta = log2(3) convergents (q_19/20/21 and the
     q_22-q_34 range reproduced from the definitions), Crandall
     Corollary 2 (K > 9.0241e8 at n=20, recomputed), Lemma 10 /
     Corollary 11 table 15/15 rows reproduced at X0 = 5*2^60, and all
     7 Theorem 3(c) survivor pairs (m=76,77) verified to obey
     0 < Lambda < m/X0 (Lambda ~ 1e-17).  Report reports/cycle_gaps.md.
     Not reproduced (referenced): Rhin/Matveev transcendence bound and
     the section-6 lattice reductions.
  2. Full-DB 5e9 rerun of the M3/M4 validation - DONE
     (`class_walk_population`, opt-in full-scan section; report
     reports/class_walk_population.md).  Headline: over the 4.77e9 rows
     with recorded glide (the 232M legacy CSV rows lack glide), the
     empirical tails are EXACT, so the fit is pure model error:
     per-class M3 = 1.16e-2 vs M4 = 8.1e-7 (14,000x), aggregate M4 =
     2.15e-7; heaviest-class tails match population truth to 4 decimals
     (255: 0.3965 vs 0.3965).  Note: population odd/steps ratio
     0.33236 covers full trajectories vs the pre-glide step law's
     0.33335 - a scope difference, not a discrepancy.
  3. Spectrum/mixing analysis of the residue automaton - DONE
     (`residue_spectrum`): a(k) = (-1/2)^k exactly (provable in one
     line), Terras 1/3 stationary rate, mixing in 21 steps, M4 tracks
     the surviving walk's up-profile to 2e-4 vs flat ~0.10, and the
     mechanism is concrete: heavy classes = long UDU alternators (each
     U-D pair is a x3/2 upward ramp). Report reports/residue_spectrum.md.
  4. Literature review (human-led) - Matthews 2011 REVIEWED IN FULL by
     the user (Nov 5): all four checklist points CONFIRMED NOT COVERED
     (un-killed chains only; qualitative strong mixing Thm 6.2 with no
     rates; finite-trajectory transients explicitly dismissed - our
     glide work is exactly what he skips; invariant p_i / weighted
     product = our pi / drift, with a step-convention trap on 1/d vs
     1/3).  See prior_art.md "Novelty map" for the full findings +
     the d-adic/Haar bridge (our fresh-bit model is exact in his own
     setting).  LK arXiv:0910.1944 ALSO REVIEWED (user notes, Nov 6,
     reports/Notes_on_Stochastic_Models_...pdf): forward models are
     strictly i.i.d. (parity forcing eliminated via the shortcut map) -
     their MRP/BRW step law IS our M0, so our 30x misfit is a direct
     verdict on LK's forward model; backward B[3^j] models ARE
     correlated (residue-type branching walks - M4's backward cousin)
     with the duality claim that correlations leave the extremal
     constant unchanged (discussion-section contrast).  Full findings
     in prior_art.md.  S&dW REVIEWED TOO (user notes, Nov 6,
     Notes_on_Simons_and_de_Weger.pdf): chain equation, Lambda gap
     inequality, convergent criterion (Crandall-style), K1/K2 +
     lattices -> m >= 76 with (K,L) candidates for m=76,77 needing
     X0 > 5.76e18.  THE READING PROGRAM IS COMPLETE (Matthews, LK,
     S&dW all reviewed).  NEXT: the joint build - gap equations ->
     cycle_theory (last piece before writing).
* Optional pipeline work: overlap import+scan in the bulk pipeline
  (import ~420k rows/s is the bound; overlap could reach ~570k rows/s);
  regenerate the full 5e9 report in background
  (`python3 -m collatzlab report --db collatz_lab.db`).
* GPU scanning: `collatzlab bulk-scan --start ... --end ... --out scan.bin`
  (backend auto picks the RX 580) then `collatzlab bulk-import scan.bin`.
  The device appears without env vars here (ICD filter handles the stale
  registration); if a fresh machine hides it, export
  `RUSTICL_ENABLE=radeonsi` to whitelist radeonsi explicitly.
* Web UI: `python3 -m collatzlab serve --db collatz_lab.db --port 8172 --charts-dir reports/charts`
* Housekeeping: none pending - scan_chunks/ removed, old shards already
  deleted, 277 GB free.
