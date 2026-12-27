#!/bin/bash
# Standalone x87 status regression, incremental costs and PE gate.
set -euo pipefail
d=.bench/x87
mkdir -p "$d"
build() {
    setsid --fork --wait prlimit --as=3221225472 driver-wasm-port/.venv/bin/python measure/x87/build.py "$@"
}
setsid --fork --wait prlimit --as=3221225472 python3 measure/x87/cost.py build
python3 measure/x87/cost.py | tee "$d/cost.log"
for mode in hardware after; do
    build "$mode"
    python3 measure/x87/test.py "$mode" --verify-only
    build "$mode" --extra
done
cmp "$d/hardware/oracle.txt" "$d/after/native.txt"
cmp "$d/hardware/oracle.txt" "$d/after/wasm.txt"
sha256sum "$d/hardware/oracle.txt" "$d/after/native.txt" "$d/after/wasm.txt"
python3 measure/x87/extra.py
python3 measure/x87/gate.py | tee "$d/gate.log"
