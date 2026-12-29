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
if [[ ! -f build/driver.wasm || ! -f build/cold.bin ]]; then make build; fi
PYTHONPATH="$ref/translator" "$ref/.venv/bin/python" -B x86/generate.py "$out"
emcc -O2 -pthread -msimd128 -matomics -mbulk-memory -fno-delete-null-pointer-checks \
  -fno-strict-aliasing -fwrapv -I"$ref/translator" -c "$out/regions.c" -o "$out/regions.o"
# Share the PE's existing memory and keep compiler storage above the page map.
wasm-ld --no-entry --import-memory --shared-memory -z stack-size=65536 \
    --global-base=1124597760 --initial-memory=1125122048 --max-memory=1125122048 \
    "$out/regions.o" -o "$out/regions.wasm"
.venv/bin/python -B -c 'import wasmtime,pathlib; p=pathlib.Path("build/x86/link.wat"); p.with_suffix(".wasm").write_bytes(wasmtime.wat2wasm(p.read_text()))'
ls -lh "$out"/*.wasm
