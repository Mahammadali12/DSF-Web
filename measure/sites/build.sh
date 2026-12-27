#!/bin/bash
set -euo pipefail
d=.bench/sites
mkdir -p "$d"
driver-wasm-port/.venv/bin/python measure/sites/match.py
git archive HEAD native-port |tar -x -C "$d"
cp "$d/points.h" measure/sites/watch.inc "$d/native-port"
cp .bench/src/native-port/renderer "$d/native-port"
sed 's@\.bench/src/native-port@.bench/sites/native-port@g' measure/run.py > "$d/run.py"
cd "$d/native-port"
sed -i '/^static int load_and_run/i#include "watch.inc"
  /    setup_tls();/a\    watch_points();
' peloader.c
python3 gen_imports.py
gcc -m32 -static -nostdlib -ffreestanding -fno-stack-protector -fno-pic -no-pie -fno-builtin -O2 -o peloader peloader.c
