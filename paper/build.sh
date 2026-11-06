#!/bin/sh
# Build the paper PDF (run from paper/ or anywhere).
# Needs: texlive-core + texlive-latexrecommended (amsmath, amsthm,
# geometry, booktabs) - or any full TeX Live / Overleaf.
set -e
cd "$(dirname "$0")"
if command -v latexmk >/dev/null 2>&1; then
    latexmk -pdf -interaction=nonstopmode main.tex
else
    pdflatex -interaction=nonstopmode main.tex
    pdflatex -interaction=nonstopmode main.tex   # second pass for refs
fi
echo "built: $(pwd)/main.pdf"
