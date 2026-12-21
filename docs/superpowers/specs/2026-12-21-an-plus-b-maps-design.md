# Generalised an+b maps: 3n-1 control - design

Date: 2026-12-21 · Status: approved by James (chat, 2026-12-21)

## Intent
Run the existing pipeline on maps other than 3n+1, starting with 3n-1,
where non-trivial cycles exist. Compare (1) how well the glide models
M0-M4 fit each map's glide tails and (2) which cycle each 3n-1 orbit
ends in. Purpose: a genuinely new question - do the models still hold
where the conjecture's analogue is false, and what does the cycle
structure look like?

Expected (stated up front): 3n-1 on positives = 3n+1 on negatives, and
the Terras residue argument ignores cycles, so M4 should fit 3n-1 glide
tails as well as 3n+1. The new information is the cycle-basin side.

## Goals
- `--map` option (e.g. `--map 3n-1`) on run/resume/status/stats/report
  and the experiment sections; default `3n+1` behaves exactly as today.
- Engine stops when an orbit enters a known cycle and logs a `cycle`
  column = the cycle's smallest member (1, 5, 17 for 3n-1). A cycle not
  seen before is detected and recorded, never lost. Guard unchanged.
- a, b threaded through M0-M4 and the residue chain ((3v+1) -> (av+b)).
- New report section `map_comparison`: glide-tail fits for 3n+1 vs
  3n-1 side by side; cycle table = share of starts per cycle, by size
  band and by residue class mod 256.
- Each map gets its own database; non-default maps default to
  /mnt/data/collatzDatabase/collatz_<map>.db (overridable with --db).

## Non-goals
- No GPU kernel changes (CPU only; 1e8 starts is enough for tail fits).
- No divergence/overflow handling for maps like 5n+1 (a, b are general
  in code, but only 3n+1 and 3n-1 are validated). Such maps hit the
  guard as today.
- No changes to the paper in this step.

## Anti-goals
- Any change to 3n+1 results or to the existing 186 GB database.
- Slowing the 3n+1 hot path noticeably.

## Approaches considered
1. Parameterise the existing engine and models with (a, b) and add cycle
   detection (chosen): one code path, existing tests guard 3n+1.
2. Separate fork of engine/experiments for 3n-1: faster to write, but
   duplicates ~2000 lines and lets the two drift.
3. Negate-and-reuse (compute 3n+1 on negative n): elegant, but the
   engine assumes positive values and termination at 1 throughout.

## Tests
- All existing tests pass unchanged (3n+1 identical).
- Small 3n-1 starts land in their known cycles (1, 5, 17); cycle members
  listed correctly; an unknown-cycle path is recorded.
- Model code with (a, b) = (3, 1) reproduces current outputs exactly.

## Left to the builder
Schema details for the `cycle` column, how cycles are discovered
(brute-force over small n at startup is fine), report layout.
