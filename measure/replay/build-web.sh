#!/bin/bash
set -euxo pipefail
root=$PWD
export EMCC_CORES=2 BINARYEN_CORES=2
sdk="$root/driver-sf-web/boxedwine/runtime/emsdk"
export EM_CONFIG="$sdk/.emscripten"
export PATH="$sdk/upstream/emscripten:$PATH"
mkdir -p .bench/web-src .bench/web
git archive HEAD native-port | tar -x -C .bench/web-src
cd .bench/web-src/native-port
python3 "$root/measure/replay/web.py"
em++ -O3 -std=c++17 -fwasm-exceptions -msimd128 -I. renderer.cpp "$root/measure/replay/decode.cpp" \
  -sMIN_WEBGL_VERSION=2 -sMAX_WEBGL_VERSION=2 -sALLOW_MEMORY_GROWTH=1 -sINITIAL_MEMORY=128MB \
  -sENVIRONMENT=worker -sMODULARIZE=1 -sEXPORT_ES6=1 -sEXPORTED_FUNCTIONS=_malloc,_free \
  -sEXPORTED_RUNTIME_METHODS=HEAPU8,GL -sFILESYSTEM=0 --no-entry -o ../../web/host.mjs
