#!/bin/bash
set -euo pipefail
old=$PWD/measure/lights
src=$PWD/measure/lights2
emcc=$PWD/driver-sf-web/boxedwine/runtime/emsdk/upstream/emscripten/emcc
export EMCC_CORES=2 BINARYEN_CORES=2
cc=("$emcc" -O2 -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -msimd128 -I. -Iupstream "-I$src" "-I$old" -I"$PWD/.bench/mit/runtime" -I"$PWD/measure/full" -DSTATIC_RAYLIB)
cd ".bench/${BUILD:-lights2}"
mkdir -p web
mapfile -t flags <flags
for mode in ${MODES:-strict fast direct}; do
    if [ "$mode" = direct ]; then
        sources=(lights.c "$src/core.c" "$src/batch.c" "$src/support.c" "$src/trig.c" upstream/rshapes.c rtext.inc rtextures.inc)
        inputs=(-DDIRECT)
        for f in "${sources[@]}";do
            o="web/$(basename "$f").o"
            "${cc[@]}" "${flags[@]}" -fno-builtin -include platform.h -Dmain=lights_main -x c -c "$f" -o "$o"
            inputs+=("$o")
        done
    else
        inputs=(${PE_SAMPLE:+-g3 -DPE_SAMPLE} ${PE_COUNT:+-DPE_COUNT} -include "$old/trace.h" "$old/runtime.c" "$mode"/*.c)
    fi
    "${cc[@]}" "${inputs[@]}" "$old/browser.c" "$src/web.c" -o "web/$mode.js" \
        -sGLOBAL_BASE=33554432 -sINITIAL_MEMORY=100663296 -sSTACK_SIZE=2097152 \
        -sENVIRONMENT=web -sMIN_WEBGL_VERSION=2 -sMAX_WEBGL_VERSION=2 -sJSPI -sEXIT_RUNTIME=1
    sha256sum web/"$mode".wasm
done
