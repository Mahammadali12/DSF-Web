#!/bin/bash
set -eu
d=.bench/4b/$1
/usr/bin/time -f 'elapsed=%e peak_KiB=%M' -o "$d/compiletime" python3 measure/full/compile.py "$@" >"$d/build.log" 2>&1 || { tail -c 1600 "$d/build.log"; exit 1; }
cat "$d/build.log" "$d/compiletime"
