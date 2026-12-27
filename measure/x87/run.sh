#!/bin/bash
# Standalone only. Reuse the pinned MIT tools, headers and multilib sysroot.
set -euo pipefail
d=.bench/x87
mkdir -p "$d"
cmp .bench/mit/LICENSE measure/replay/LICENSE.nfsu2-web
for mode in hardware before after; do
    setsid --fork --wait prlimit --as=3221225472 driver-wasm-port/.venv/bin/python measure/x87/build.py "$mode" | tee "$d/build-$mode.log"
    python3 measure/x87/test.py "$mode" | tee "$d/$mode.log"
done
cmp "$d/hardware/oracle.txt" "$d/after/native.txt"
cmp "$d/hardware/oracle.txt" "$d/after/wasm.txt"
sha256sum "$d/hardware/oracle.txt" "$d/after/native.txt" "$d/after/wasm.txt"
