# arXiv submission sheet

Fill the arXiv web form from this sheet. Every field below is finalised
except where marked.

## Metadata

- **Title**: A quantitative decomposition of Collatz glide times:
  correlated walks, residue classes, and extremes at 5x10^9 scale
- **Authors**: James Turley (The Open University, Milton Keynes, UK)
- **Abstract** (paste as plain text):

  The glide (dropping time) of the 3n+1 map — the first iterate below
  the starting value — is one of the most studied statistics of the
  Collatz problem. We decompose its distribution into three computable
  effects: the parity correlation of the raw map (an up-step is always
  followed by a down-step), residue-class structure modulo 2^r, and
  their interplay under first-passage killing. The decomposition yields
  exact dynamic programmes: the correlated walk (M2), the class mixture
  (M3), and the residue-automaton walk (M4), a killed Markov chain on
  Z/2^r Z. Validated against a verified database of 1-5x10^9
  trajectories (4,767,734,219 with recorded glide; population
  aggregates, no sampling noise), M4 reproduces the per-class glide
  tails to a mean absolute error of 8.1x10^-7 versus 1.16x10^-2 for the
  class mixture (14,370x), and matches the heaviest-class tail
  probabilities to four decimal places. We prove that the centred
  parity autocorrelation of the residue chain is exactly
  a(k)=(-1/2)^k — a quantitative mixing law for the chain of Matthews —
  and identify the mechanism behind the heavy tail: the longest glide
  classes are exactly the long UDU... alternators, each up-down pair
  multiplying the value by 3/2. Extremal statistics (champions, band
  maxima) and the cycle side (near-returns limited by convergent gaps of
  log2 3; the Simons-de Weger gap equations reproduced as tested code)
  complete the picture. All results are reproducible from a tested
  open-source pipeline over a 5x10^9-row verified dataset.

- **Primary category**: math.NT
- **Cross-lists** (in this order): math.PR, math.DS
- **MSC classes** (optional field): Primary: 11B37, 60J10;
  Secondary: 11B50, 60G70  (matches the paper's front matter)
- **Comments**: 8 pages. Source code, test suites, and the reproducible
  pipeline for the 5x10^9-row trajectory database:
  https://github.com/jt4527/collatz-conjecture
- **Journal reference / DOI**: leave empty for now; add after the
  journal accepts (arXiv lets you update these later).
- **License**: choose either
  (a) arXiv's non-exclusive license to distribute (default, least
      fuss), or
  (b) CC BY 4.0 (maximal reuse; fine for a preprint that a journal will
      later publish).
  Recommendation: (b) CC BY 4.0 — the paper is meant to be read and the
  pipeline reused; Experimental Mathematics accommodates preprints.
  (This also MATCHES the journal version: Gold OA under the OU
  open access agreement is CC BY, so preprint and journal licenses
  stay consistent.)

## Endorsement — read before anything else

arXiv updated its endorsement policy on **January 21, 2026**. For a
new submitter to a category you now need EITHER:

1. **Path 1** — an institutional email address AND previous authorship
   on a paper already accepted to arXiv in the same endorsement domain;
   or
2. **Path 2** — personal endorsement from an established arXiv author
   in that endorsement domain.

math.NT, math.PR and math.DS all sit in the single **math** endorsement
domain, so one endorsement covers all our categories and cross-lists.

As a first-time author, Path 1 is closed (no prior arXiv papers), so
plan for **Path 2**. Two realistic routes:

- **OU route**: a mathematics tutor or staff member at The Open
  University who knows you or your work. Endorsers "should know the
  person that you endorse".
- **Field route** (explicitly sanctioned): the policy says the endorser
  "should know the person ... **or should see the paper** that the
  person intends to submit". Emailing an author of work we cite with
  the paper and a short polite request is a legitimate, common way to
  obtain endorsement. Natural candidates from our bibliography:
  M. Hercher (J. Integer Seq.; exactly our niche), J. C. Lagarias
  (Univ. of Michigan), K. R. Matthews (ANU, emeritus), D. Eliahou.

Draft request (adapt, keep short):

  Subject: arXiv endorsement request (math.NT) — Collatz glide-time
  decomposition

  Dear Dr <name>,

  I am preparing an arXiv submission in math.NT and would be grateful
  if you would consider endorsing me (arXiv's updated policy requires
  personal endorsement for first-time submitters; you are a natural
  reader as my paper builds directly on your work on <...>).

  The paper, "A quantitative decomposition of Collatz glide times:
  correlated walks, residue classes, and extremes at 5x10^9 scale",
  decomposes the glide distribution into parity correlation, residue
  classes and first-passage killing; validates a killed Markov-chain
  model (residue automaton mod 2^r) against 4.8 billion verified
  trajectories (per-class tail error 8.1e-7 vs 1.16e-2 for the
  independent mixture); and proves the exact mixing law a(k)=(-1/2)^k
  for the centred parity autocorrelation. PDF attached; I would of
  course be happy to send anything else you need.

  Many thanks for your time,
  James Turley
  The Open University, Milton Keynes, UK

### Hercher-specific briefing (read before drafting YOUR version)

- He is **Christian** Hercher (our draft bib said "M." — corrected
  Nov 7 after reading the source paper), Europa-Universität Flensburg;
  christian.hercher@uni-flensburg.de (from the paper's title page).
- [delivery - ROOT CAUSE 24 Nov] Outlook resolved the Hercher address to
  an INTERNAL X.500/IMCEAMAILTO form
  (IMCEAMAILTO-christian+2Ehercher+40uni-flensburg+2Ede@GBRP265.PROD.
  OUTLOOK.COM), not plain SMTP, so OU Exchange failed with
  550 5.4.103 ROUTING.NoConnectorForAddressType - the mail never left
  the OU tenant. The address itself is correct (re-verified on
  uni-flensburg.de team page). FIX when resending: (1) type
  christian.hercher@uni-flensburg.de BY HAND - do NOT accept an
  autocomplete suggestion; (2) delete the corrupt autocomplete entry
  (hover the suggestion and click the X) and any Hercher Contact with an
  IMCEA/X.400 field, then recreate as plain SMTP; (3) before Send,
  verify the resolved recipient shows SMTP not "IMCEAMAILTO..."; (4)
  send as HTML or plain text, NOT Rich Text (the follow-up shipped as
  application/ms-tnef winmail.dat). (5) Easiest: use OWA/webmail and
  type the address fresh to bypass the desktop cache. ALSO send UTF-8
  plain text: the 9 Nov draft declared charset=gb2312 and mangled
  en-dashes ("Simons�Cde Weger"); use ASCII "Simons-de Weger", "m >= 92".
- His results to reference accurately: every nontrivial cycle has
  **m ≥ 92 local minima** (JIS 26, Paper 23.3.5; the odd-member count K
  is a *separate* quantity — m counts o-run starts, K counts all odd
  members); and X0 ≥ 3·2^69 would force K ≥ 1.375·10^11 (Corollary 29),
  a ~60% range reduction. Bonus detail for a genuine compliment: S&dW
  once estimated m ≥ 77 unlikely before the year **2419** — he beat
  that schedule by centuries.
- He releases code with his papers (collatz_m-cycle.cpp +
  Collatz-m-Cycle-Paper.ipynb sit in the JIS directory) — a natural
  authenticity hook, since our pipeline is open too.
- July 2026 corrigendum (Theorem 21 proof fix, credit to Xinjun Wang).
  Optional: praise how it was handled. Never frame it as a flaw.
- Reading copies on the pile: reports/Reference_Hercher2023_JIS.pdf +
  reports/Reference_Hercher2023_corrigendum.pdf (both gitignored).

## Submission mechanics

1. Register at arxiv.org with the **OU (institutional) email** and
   ORCID (see below) — even under Path 2, institutional affiliation
   helps moderators.
2. Obtain the endorsement code from your endorser (arXiv emails a
   six-character code both ways).
3. Build the source bundle: `sh paper/make_arxiv.sh` →
   `paper/dist/turley-glide-times.tar.gz` (main.tex + sec_*.tex; the
   bibliography is inline `\bibitem`, no bibtex run needed — arXiv
   compiles the source itself).
4. Fill the web form from the Metadata section above, upload the
   tarball, preview the generated PDF, submit.
5. After acceptance at the journal: add journal-ref + DOI via the
   arXiv metadata-update form.

## ORCID (needed for arXiv and the journal)

Register at https://orcid.org (free, 2 minutes) and put the iD on both
the arXiv account and the journal submission. If you already have one,
add it to the arXiv profile before submitting.