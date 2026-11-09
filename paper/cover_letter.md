# Cover letter — Experimental Mathematics (draft)

Fill the three [bracketed] spots, paste into the submission portal's
cover-letter field (or attach as PDF).

---

[date]

Dear Professor Kasprzyk,

Please consider the enclosed manuscript, "A quantitative
decomposition of Collatz glide times: correlated walks, residue
classes, and extremes at 5x10^9 scale", for publication in
Experimental Mathematics.

The glide (dropping time) of the 3n+1 map is one of the most studied
statistics of the Collatz problem, but its distribution has resisted
clean explanation. The manuscript supplies one: a decomposition into
three computable effects — the parity correlation of the raw map,
residue-class structure modulo 2^r, and their interplay under
first-passage killing — each closed by a corresponding model. The
residue-automaton walk (a killed Markov chain on Z/2^r Z) reproduces
the per-class glide tails over 4.8 billion verified trajectories to a
mean absolute error of 8.1x10^-7, versus 1.16x10^-2 for the
independent class mixture, and matches the heaviest-class tail
probabilities to four decimal places. The analysis yields two formal
results: an exact mixing law, a(k) = (-1/2)^k, for the centred parity
autocorrelation of the residue chain (a quantitative sharpening of
Matthews' qualitative mixing theorem), and an identification of the
heavy-tail mechanism (the longest-glide classes are the long UDU...
alternators). The cycle side completes the paper: near-returns are
limited by convergent gaps of log2 3, and the Simons-de Weger gap
equations are reproduced as tested code.

Experimental Mathematics publishes "formal results inspired by
experimentation, conjectures suggested by experiments, and data
supporting significant hypotheses" — this manuscript is exactly that
programme: every claim above is a population statistic of a verified
5x10^9-row trajectory database, generated and analysed by an open,
tested pipeline that accompanies the paper.

A word on reproducibility: the engine, storage schema, distributed
runner and analysis suite (104+ tests) are open source at
https://github.com/jt4527/collatz-conjecture; every figure in the
manuscript is reproducible from a single command per experiment.

I am a part-time postgraduate researcher at The Open University,
Milton Keynes, UK. The manuscript is not under consideration
elsewhere. I intend to publish Gold Open Access under The Open
University's Taylor & Francis open access agreement.

[I suggest the following as potential reviewers: — optional;
list 2-3 names, or delete this sentence.]

Thank you for your consideration. Correspondence:
[email].

Yours sincerely,
James Turley
The Open University, Milton Keynes, UK