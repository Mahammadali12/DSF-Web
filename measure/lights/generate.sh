#!/bin/bash
set -euo pipefail
root=$PWD
export X87PC=1 PYTHONPATH="$root/.bench/deps:$root/.bench/mit/tools"
cd .bench/lights/blind
py="$root/driver-wasm-port/.venv/bin/python"
for mode in strict fast; do
    "$py" "$root/measure/full/emit.py" ../$mode --pe lights.exe
    cat ../$mode/traps.tsv
    test "$(wc -l <../$mode/traps.tsv)" -eq 1
    args=()
    if [[ $mode = fast ]]; then args=(fast); fi
    "$py" "$root/measure/full/fuse.py" ../$mode --pe lights.exe "${args[@]}"
done
