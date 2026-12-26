#!/bin/bash
set -euo pipefail
d=.bench/4a
mkdir -p "$d" .bench/mit
git -C .bench/nfsu2-web archive 9e0230212776f6c9a4d0db30c1963e9730138553 tools/lift.py tools/split_reloc.py LICENSE | tar xf - -C .bench/mit
cmp .bench/mit/LICENSE measure/replay/LICENSE.nfsu2-web
: >.bench/mit/tools/retpast.txt
export PYTHONPATH=.bench/deps:.bench/mit/tools
/usr/bin/time -f 'elapsed=%e seconds peak=%M KiB' driver-wasm-port/.venv/bin/python measure/discovery/scan.py "$d"
driver-wasm-port/.venv/bin/python measure/discovery/check.py "$d"
