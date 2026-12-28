#!/bin/bash
set -euo pipefail
ulimit -v 2400000
root=$PWD
py=$root/driver-wasm-port/.venv/bin/python
export PYTHONPATH="$root/.bench/deps:$root/.bench/mit/tools" X87PC=1
sha=$(awk 'NR==1 {print $1}' measure/xaos/audit.txt)
case $1 in
 first)
    "$py" measure/standalone/inventory.py
    mkdir .bench/xaos/frozen
    git archive 24f3eda measure/full | tar xf - -C .bench/xaos/frozen
    full=$root/.bench/xaos/frozen/measure/full;;
 round1|round2) full=$root/measure/full;;
 *) exit 2;;
esac
cd .bench/xaos/blind
echo "$sha  xaos.exe" | sha256sum -c -
test "$(ls -A)" = xaos.exe
out=../$1
mkdir "$out"
echo "Generating $1"
set -x
"$py" "$full/emit.py" "$out" --pe xaos.exe
"$py" "$full/fuse.py" "$out" --pe xaos.exe fast
