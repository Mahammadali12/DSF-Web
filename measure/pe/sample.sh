#!/bin/bash
set -euo pipefail
d=.bench/pe/prof
for cw in 127 639; do
    reps=110
    if [ "$cw" = 639 ]; then reps=60; fi
    for ((i=0;i<reps;i++)); do printf '%x 128 1234\n' "$cw"; done |
        taskset -c 2 "$d/debug" >"$d/native.$cw"
    taskset -c 2 node --no-liftoff --print-wasm-code measure/pe/sample.js "$cw" "$reps" >"$d/wasm.$cw"
done
