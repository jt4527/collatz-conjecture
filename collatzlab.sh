#!/bin/sh
# collatzlab launcher - works from any directory.
here="$(cd "$(dirname "$0")" && pwd)"
PYTHONPATH="$here${PYTHONPATH:+:$PYTHONPATH}" exec python3 -m collatzlab "$@"
