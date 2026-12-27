#!/bin/bash
set -euo pipefail
export PYTHONPATH=.bench/deps:.bench/mit/tools X87PC=1
d=.bench/pe
for tool in emit fuse; do
    driver-wasm-port/.venv/bin/python measure/full/"$tool".py "$d/lift" --pe "$d/scene.exe"
done
cat "$d/lift/traps.tsv"
test "$(wc -l <"$d/lift/traps.tsv")" -eq 1
cat "$d/lift/fused.tsv"
