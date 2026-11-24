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

## Submission prep (Nov 6)

Bibliography verified against authoritative sources during prep:
- Eliahou 1993: journal corrected to Discrete Math. 118 (1993) 45-56
  (draft said Math. Comp. 61 (1993) 723-747; the lone dissenting source
  was a self-quotation inside the Eliahou arXiv abstract).
- Hercher 2023: title corrected to the published JIS title "There are
  no Collatz m-cycles with m <= 91" (Paper No. 23.3.5).
- Matthews 2011: added "unpublished note (6 May 2011), zbMATH DE 851470".
- Tao 2022: added volume/paper no. (Forum Math. Pi 10 (2022), e12).
- Hercher 2023 (Nov 7, caught by READING the source paper): author is
  Christian Hercher (bib said "M."), m >= 92 counts LOCAL MINIMA (odd
  members K is a separate quantity), corrigendum (2026) exists. The
  JIS link is hercher5.html (hercher.html 404s).

Status accuracy (Nov 7, IMPORTANT): the author is a part-time
UNDERGRADUATE student at The Open University - never describe as
"postgraduate", "researcher", or imply employment (a draft said "part-
time postgraduate researcher"; corrected). The main.tex affiliation
line ("The Open University, Milton Keynes, UK") is CORRECT as-is:
affiliation = academic location, not rank; students list their
institution on papers as standard.
- Front matter now carries Key words + MSC 2020 (Primary: 11B37, 60J10;
  Secondary: 11B50, 60G70). MSC is author-chosen and editors adjust.

Artefacts: arxiv_metadata.md (form sheet + ENDORSEMENT plan: arXiv's
Jan 21 2026 policy means first-time authors need PERSONAL endorsement
in the math domain - see the file), cover_letter.md (3 fill-ins),
make_arxiv.sh (source bundle -> paper/dist/).

Human checklist:
- [x] ORCID (orcid.org) - REGISTERED (Nov 7)
- [x] arXiv account - REGISTERED (Nov 7); endorsement still to obtain
      (arxiv_metadata.md has the routes + draft request email)
- [x] endorsement REQUEST SENT to C. Hercher on **Mon 9 Nov** (outbox-
      verified; 7 Nov was prep-day only). Follow-up sent Mon 23 Nov.
- [!] DELIVERY CAUSE FOUND (24 Nov): Outlook stored the recipient as an
      internal IMCEAMAILTO/X.500 address (not plain SMTP), so OU Exchange
      returned 550 5.4.103 NoConnectorForAddressType and the mail never
      left the OU tenant. The address itself is CORRECT (re-verified on
      uni-flensburg.de). FIX = type christian.hercher@uni-flensburg.de
      BY HAND (purge the autocomplete/contact entry), verify it resolves
      to SMTP not IMCEAMAILTO, send HTML/plain text (not Rich Text ->
      winmail.dat). Full steps in arxiv_metadata.md [delivery].
- [x] clean RESEND sent 24 Nov - address hand-typed as plain SMTP, no
      autocomplete. Awaiting delivery/reply.
      If no reply after follow-up: move to next candidate (OU tutor
      route / Lagarias / Matthews / Eliahou - see arxiv_metadata.md
      briefing). No reply != rejection; academics are slow, not hostile.
- [ ] choose arXiv license (recommend CC BY 4.0)
- [ ] fill [date]/[email]/optional reviewers in cover_letter.md
- [x] fees: RESOLVED (Nov 7) - OU covered by T&F open access agreement.
      Submit as GOLD OA (CC BY); at the portal include OU affiliation +
      OU institutional email so the agreement is detected ("we will do
      the rest" per T&F). Final coverage confirmation happens there;
      check the OU Library agreement page for caps if curious.
- [ ] submit arXiv -> submit Experimental Mathematics
- [ ] after acceptance: journal-ref/DOI on arXiv

User verdict: "reads like a real research paper!"
