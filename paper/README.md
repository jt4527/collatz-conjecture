# Paper: basin densities and log-periodic oscillation for 3n-1 and 3n+5

`main.tex` (with `sec_*.tex`) is the draft paper. It replaces the earlier
glide-time draft, which stays in git history.

- `build.sh` builds `main.pdf` (pdflatex or latexmk; needs amsmath,
  booktabs, graphicx, hyperref).
- `make_tables_figures.py` rebuilds every file in `tables/` and `figures/`
  from the block counts in `data/` (numpy, pandas, scipy, matplotlib).
- `data/blocks_3n-1.csv.gz`, `data/blocks_3n+5.csv.gz`: per block of
  10,000 starts (block k = n in 10000k+1 .. 10000(k+1)), how many starts
  reach each cycle, for all n <= 10^9. Made from the `cycle_starts`
  tables of `collatz_3n-1.db` and `collatz_3n+5.db`.
- `make_arxiv.sh` packages the arXiv source bundle into `dist/`.
