#!/bin/bash
set -euxo pipefail
sdk="$PWD/driver-sf-web/boxedwine/runtime/emsdk"
export EMCC_CORES=2 BINARYEN_CORES=2 EM_CONFIG="$sdk/.emscripten"
d=.bench/stage3
mkdir -p "$d"
cmp .bench/mit/LICENSE measure/replay/LICENSE.nfsu2-web
driver-wasm-port/.venv/bin/python measure/threads/generate.py
"$sdk/upstream/emscripten/emcc" -O3 -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks \
  -pthread -msimd128 -I"$d" -I.bench/mit/runtime -Imeasure/threads \
  measure/threads/{main,stress,frames}.c "$d"/{matrix,indirect,nested,vector}.c \
  -sINITIAL_MEMORY=192MB -sSTACK_SIZE=1MB -sDEFAULT_PTHREAD_STACK_SIZE=1MB \
  -sPTHREAD_POOL_SIZE=6 -sPROXY_TO_PTHREAD=1 -sALLOW_BLOCKING_ON_MAIN_THREAD=0 \
  -sEXIT_RUNTIME=0 -sFILESYSTEM=0 -sENVIRONMENT=web,worker --profiling-funcs -o "$d/thread.js"
"$sdk/upstream/bin/wasm-dis" "$d/thread.wasm" -o "$d/thread.wat"
