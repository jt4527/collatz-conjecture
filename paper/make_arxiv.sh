#!/bin/sh
# Package the arXiv source bundle (arXiv compiles TeX themselves).
set -e
cd "$(dirname "$0")"
rm -rf dist
mkdir -p dist/turley-glide-times
cp main.tex sec_intro.tex sec_related.tex sec_methods.tex \
   sec_results_glide.tex sec_results_extremes.tex sec_discussion.tex \
   dist/turley-glide-times/
(cd dist && tar czf turley-glide-times.tar.gz turley-glide-times)
rm -rf dist/turley-glide-times
echo "wrote $(pwd)/dist/turley-glide-times.tar.gz"