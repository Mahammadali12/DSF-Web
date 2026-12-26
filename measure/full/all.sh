#!/bin/bash
set -euo pipefail
dir=.bench/4b/$1
mkdir -p "$dir"
test ! -f "$dir/probe.wasm"
bash measure/full/gen.sh "$1"
python3 measure/full/memory.py "$dir/memory" bash measure/full/build.sh "$1"
cat "$dir/memory"
