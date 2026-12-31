#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
sdk="$PWD/../driver-sf-web/boxedwine/runtime/emsdk"
if ! command -v emcc >/dev/null; then
    export EM_CONFIG="$sdk/.emscripten"
    export PATH="$sdk/upstream/emscripten:$sdk/upstream/bin:$PATH"
fi
export EMCC_CORES=2 BINARYEN_CORES=2
out=build/x86
mkdir -p "$out"
if [[ ! -f build/driver.wasm || ! -f build/cold.bin ]]; then
    make build
elif [[ tools/lift.py -nt build/cold.bin || tools/cold.py -nt build/cold.bin ]]; then
    .venv/bin/python -B tools/cold.py
fi
emcc -O3 -pthread -msimd128 -matomics -mbulk-memory -fno-delete-null-pointer-checks \
  -c x86/shader.c -o "$out/shader.o"
# Share the PE's existing memory and keep compiler storage above the page map.
wasm-ld --no-entry --import-memory --shared-memory -z stack-size=65536 \
    --global-base=1124597760 --initial-memory=1125122048 --max-memory=1125122048 \
    "$out/shader.o" -o "$out/shader.wasm"
.venv/bin/python -B x86/shader-link.py
.venv/bin/python -B x86/extend.py
.venv/bin/python -B x86/tune.py
.venv/bin/python -B tests/access.py
node tests/access.mjs
node tests/tuned.mjs
node tests/shader.mjs
node tests/audio.mjs
if [[ -f build/cases.json ]]; then
    DSF_TUNED=1 node tests/diff.mjs
    DSF_LINKED=1 node tests/diff.mjs
fi
DSF_EXTENDED=1 node tests/cold.mjs
ls -lh "$out"/*.wasm
