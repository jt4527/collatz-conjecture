# Paper draft

LaTeX source for the paper. Compile via Overleaf (upload `paper/`) or any
TeX Live (`pdflatex main.tex`, run twice for references). No exotic
packages: article + amsmath/amssymb/amsthm/booktabs/geometry.

## Number provenance (every figure traces to a machine-checked report)

| paper claim | source report / run |
|---|---|
| 1..5e9 verified, no gaps | campaign post-check + `collatzlab status` (SESSION_STATE) |
| 4,767,734,219 population rows | `reports/class_walk_population.md` |
| M0/M1/M2 30x, tail to 4e-4 | `reports/walk_validation.md` |
| terras anomaly; class 255 = 120x at k=50 | `reports/terras_decay.md`, `reports/tail_decomposition.md` |
| M3->M4 per-class 38x (2M) | `reports/class_walk_validation.md` |
| population closure 1.16e-2 -> 8.1e-7 (14,370x) | `reports/class_walk_population.md` |
| a(k) = (-1/2)^k; mixing 21; profiles 500x | `reports/residue_spectrum.md` |
| champions 69 vs 22; slope 7.228/7.238; 151% envelope | `reports/champion_extremes.md` |
| near-return 2.09e-3 = (53,84) convergent | `reports/cycle_nearmiss.md` |
| Eliahou heads; S&dW gap machinery 15/15 | `reports/cycle_theory.md`, `reports/cycle_gaps.md` |
| GPU throughput 1.07M/420k/346k rows/s | SESSION_STATE + `bulk-bench`/`bulk-pipeline` |

## TODO (human)

- [x] Author affiliation block - DONE (Nov 6): The Open University,
      Milton Keynes, UK.
- [x] Venue choice - DECIDED (Nov 6, after research): primary target
      Experimental Mathematics (T&F; mission = "formal results inspired
      by experimentation... data supporting significant hypotheses" =
      exact fit). Process: polish -> arXiv:math.NT preprint -> submit.
      Fallback: JIS ONLY with integer-sequences reframing + OEIS cites
      (scope is strictly enforced; 197d median decision). Math. Comp.
      rejected as premature (wants deeper theorems). Verify T&F fee
      policy at submission (standard route normally fee-free).
- [x] Read the Introduction prose - DONE (Nov 6): user approved the
      Introduction and Discussion as written, no objections.
- [x] Confirm the S&dW Theorem 3(b) attribution wording - DONE (Nov 6,
      user caught it): published 2005 says m <= 68 (candidates 69-72 at
      3.3889e17); preprint v1.44 (2010) says m <= 75 (candidates 76-77
      at 5.7646e18). The paper cites both, each its own numbers.
- [x] LK duality paragraph - RESOLVED (Nov 6): kept. It is the first
      Discussion paragraph "Why the i.i.d. models fail, and where they
      suffice." ("LK duality" was internal shorthand from prior_art.md;
      those words appear nowhere in the paper). User approved the whole
      Discussion, which includes it.

Review round 1: COMPLETE. All user findings addressed (T(n) notation,
S&dW attribution, affiliation, venue decision, prose approval).

Review round 2 (main_review_v2.pdf, 2 annotations, both fixed):
- p.1 "i.i.d." -> spelled out "independent and identically distributed
  (i.i.d.)" at first usage (intro contribution 1).
- p.6 "centring gives the claim; iterate." -> not stray, but terse
  proof shorthand; expanded into the explicit iteration argument
  (E[g_k|g_0] = (-1/2)^k g_0 -> a(k) = (-1/2)^k).
Review round 3 (main_review_v3.pdf, 2 notes on the proof):
- "whence" flagged as archaic/out of place -> removed.
- proof felt rambling/wordy after round 2 -> rewritten tight:
  3 sentences (~55 words), all steps explicit, modern register.
Lesson for future edits: target "clear but clipped" - fix clarity
without inflating word count.

User verdict: "reads like a real research paper!"
