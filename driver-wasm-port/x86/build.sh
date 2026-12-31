#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
ref=${PE_TRANSLATOR:-"$HOME/standalone-pe-wasm"}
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
PYTHONPATH="$ref/translator" "$ref/.venv/bin/python" -B x86/generate.py "$out"
emcc -O2 -pthread -msimd128 -matomics -mbulk-memory -fno-delete-null-pointer-checks \
  -fno-strict-aliasing -fwrapv -I"$ref/translator" -c "$out/regions.c" -o "$out/regions.o"
emcc -O3 -pthread -msimd128 -matomics -mbulk-memory -fno-delete-null-pointer-checks \
  -c x86/shader.c -o "$out/shader.o"
# Share the PE's existing memory and keep compiler storage above the page map.
wasm-ld --no-entry --import-memory --shared-memory -z stack-size=65536 \
    --global-base=1124597760 --initial-memory=1125122048 --max-memory=1125122048 \
    "$out/regions.o" "$out/shader.o" -o "$out/regions.wasm"
.venv/bin/python -B -c 'import wasmtime,pathlib; p=pathlib.Path("build/x86/link.wat"); p.with_suffix(".wasm").write_bytes(wasmtime.wat2wasm(p.read_text()))'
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
