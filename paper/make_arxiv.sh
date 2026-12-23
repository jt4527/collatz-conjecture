#!/bin/sh
# Package the arXiv source bundle (arXiv compiles TeX themselves).
set -e
cd "$(dirname "$0")"
rm -rf dist
D=dist/turley-basins
mkdir -p "$D/tables" "$D/figures"
cp main.tex sec_*.tex "$D/"
cp tables/*.tex "$D/tables/"
cp figures/*.pdf "$D/figures/"
(cd dist && tar czf turley-basins.tar.gz turley-basins)
rm -rf "$D"
echo "wrote $(pwd)/dist/turley-basins.tar.gz"
