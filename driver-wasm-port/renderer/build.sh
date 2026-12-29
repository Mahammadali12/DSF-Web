#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root="$PWD"
sdk="$root/driver-sf-web/boxedwine/runtime/emsdk"
if ! command -v em++ >/dev/null; then
    export EM_CONFIG="$sdk/.emscripten"
    export PATH="$sdk/upstream/emscripten:$PATH"
fi
export EMCC_CORES=2 BINARYEN_CORES=2
out="$root/driver-wasm-port/build/renderer"
mkdir -p "$out"
cp native-port/{renderer.cpp,bridge.h,sm3.hpp,pipeline.hpp,tone.hpp} "$out/"
cd "$out"
python3 "$root/measure/replay/web.py" --live
mv renderer.cpp adapted.cpp
em++ -O3 -msimd128 --profiling-funcs -std=c++17 -fwasm-exceptions -DLIVE_REPLAY -I. -I"$root/measure/replay" \
    "$root/driver-wasm-port/renderer/renderer.cpp" "$root/measure/replay/decode.cpp" \
    -sMIN_WEBGL_VERSION=2 -sMAX_WEBGL_VERSION=2 -sALLOW_MEMORY_GROWTH=1 \
    -sINITIAL_MEMORY=128MB -sMAXIMUM_MEMORY=2GB -sENVIRONMENT=worker \
    -sMODULARIZE=1 -sEXPORT_ES6=1 -sEXPORT_NAME=RendererModule \
    -sEXPORTED_FUNCTIONS=_malloc,_free -sEXPORTED_RUNTIME_METHODS=HEAPU8,GL \
    -sFILESYSTEM=0 --no-entry -o host.mjs
