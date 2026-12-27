#!/bin/bash
set -euo pipefail
src="$PWD/measure/lights"
emcc="$PWD/driver-sf-web/boxedwine/runtime/emsdk/upstream/emscripten/emcc"
export EMCC_CORES=2 BINARYEN_CORES=2
cc=("$emcc" -O2 -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -msimd128 -I. "-I$src" -I"$PWD/.bench/mit/runtime" -I"$PWD/measure/full" -DRAYMATH_STATIC_INLINE)
cd .bench/lights
mkdir -p web
for mode in ${MODES:-strict fast direct}; do
    if [ "$mode" = direct ]; then
        "${cc[@]}" -include "$src/desktop.h" -Dmain=lights_main -c lights.c -o direct.o
        inputs=(-DDIRECT direct.o)
    elif [[ "$mode" = replay || "$mode" = repaired ]]; then
        inputs=(-DREPLAY -include "$src/trace.h" "$src/runtime.c" "$src/replay.c" strict/*.c)
        if [[ "$mode" = repaired ]]; then inputs+=(-DREPAIRED); fi
    else
        inputs=(-include "$src/trace.h" "$src/runtime.c" "$mode"/*.c)
    fi
    "${cc[@]}" "${inputs[@]}" "$src/browser.c" libraylib.a -o "web/$mode.js" \
        -sGLOBAL_BASE=33554432 -sINITIAL_MEMORY=100663296 -sSTACK_SIZE=2097152 \
        -sENVIRONMENT=web -sUSE_GLFW=3 -sMIN_WEBGL_VERSION=2 -sMAX_WEBGL_VERSION=2 \
        -sJSPI -sEXIT_RUNTIME=1
done
