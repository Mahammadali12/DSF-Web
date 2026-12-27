#!/bin/bash
# Standalone only. Use the original probe bytes for the timing comparison.
set -euo pipefail
d=.bench/x87
build() {
    setsid --fork --wait prlimit --as=3221225472 driver-wasm-port/.venv/bin/python measure/x87/build.py "$@"
}
for mode in hardware after; do
    build "$mode"
    python3 measure/x87/test.py "$mode" --verify-only
    build "$mode" --extra
    build "$mode" --modes
done
cmp "$d/hardware/oracle.txt" "$d/after/native.txt"
cmp "$d/hardware/oracle.txt" "$d/after/wasm.txt"
python3 measure/x87/extra.py
python3 measure/x87/modes.py oracle native wasm
python3 measure/x87/traps.py
build reference
sha256sum "$d"/{reference,after}/test{,.wasm}
python3 -u measure/x87/mode_time.py
