#!/bin/bash
set -euo pipefail
root=$PWD
export X87PC=1 PYTHONPATH="$root/.bench/deps:$root/.bench/mit/tools"
cd ".bench/${BUILD:-lights2}"/blind
py="$root/driver-wasm-port/.venv/bin/python"
for mode in ${MODES:-strict fast}; do
    "$py" "$root/measure/full/emit.py" ../$mode --pe lights.exe
    cat ../$mode/traps.tsv
    awk -F"\t" 'NR>1 && $2!="0f0b" {exit 1}' ../$mode/traps.tsv
    args=()
    if [[ $mode = fast ]]; then args=(fast); fi
    "$py" "$root/measure/full/fuse.py" ../$mode --pe lights.exe "${args[@]}"
done
cd ..
"$py" "$root/measure/lights2/bind.py"
