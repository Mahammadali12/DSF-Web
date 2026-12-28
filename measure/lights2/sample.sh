#!/bin/bash
set -euo pipefail
d=.bench/${BUILD:-lights2-prof}
gcc -O2 -fPIC -shared "-I$(dirname "$(command -v node)")/../include/node" measure/pe/samples.c -lrt -o "$d/sample.node"
node --no-liftoff --print-wasm-code measure/lights2/sample.js > "$d/jit" 2>"$d/sample.log"
cat "$d/sample.log"
