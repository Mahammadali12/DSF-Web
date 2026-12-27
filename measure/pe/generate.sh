#!/bin/bash
set -euo pipefail
export PYTHONPATH=.bench/deps:.bench/mit/tools X87PC=1
d=.bench/pe
mode=${1:-strict}
case "$mode" in
    strict) out=$d/lift; args=() ;;
    plain|context|slots|fast) out=$d/$mode; args=("$mode") ;;
    *) exit 2 ;;
esac
for tool in emit fuse; do
    driver-wasm-port/.venv/bin/python measure/full/"$tool".py "$out" --pe "$d/scene.exe" "${args[@]}"
done
cat "$out/traps.tsv"
test "$(wc -l <"$out/traps.tsv")" -eq 1
cat "$out/fused.tsv"
