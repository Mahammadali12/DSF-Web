#!/bin/bash
set -euxo pipefail
sdk="$PWD/driver-sf-web/boxedwine/runtime/emsdk"
export EMCC_CORES=2 BINARYEN_CORES=2 EM_CONFIG="$sdk/.emscripten"
python3 measure/replay/wgsl.py
"$sdk/upstream/emscripten/em++" -O3 -std=c++17 -msimd128 -I.bench/web-src/native-port \
  measure/replay/{commands,decode}.cpp -sALLOW_MEMORY_GROWTH=1 -sINITIAL_MEMORY=256MB \
  -sENVIRONMENT=worker -sMODULARIZE=1 -sEXPORT_ES6=1 -sEXPORTED_FUNCTIONS=_malloc,_free \
  -sEXPORTED_RUNTIME_METHODS=HEAPU8 -sFILESYSTEM=0 --no-entry -o .bench/web/commands.mjs
