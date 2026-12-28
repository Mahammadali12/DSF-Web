#!/bin/bash
# Preserve every observed regression outcome, even if a gate fails.
set -euo pipefail
run=.bench/lights2-xaos-$1
out=measure/xaos/regression$1
mkdir "$out"
cp .bench/xaos/regress$1.log "$out/log.txt"
for f in native-fast.csv browser-fast.csv timings.csv visibility.csv; do
    if test -f "$run/$f"; then cp "$run/$f" "$out/"; fi
done
grep -E '^trial [0-9]|identical vertices|^invalid attempts|^.*INVALID' "$out/log.txt"
