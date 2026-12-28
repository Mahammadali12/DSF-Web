#!/bin/bash
set -euo pipefail
src="$PWD/measure/lights"
lld="$PWD/driver-sf-web/boxedwine/runtime/emsdk/upstream/bin/lld"
cc=(clang --target=i686-pc-windows-msvc -march=i686 -msse2 -mfpmath=sse -O2 -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -fno-stack-protector -ffreestanding -Dfabs=__builtin_fabs -DSTATIC_RAYLIB -DGL_APIENTRY= -I. -Isys -I"$PWD/measure/lights2" "-I$src" "-I$src/win" -I"$PWD/.bench/mit/runtime" -I"$PWD/measure/full" -include "$src/trace.h" -c)
cd ".bench/${BUILD:-lights2}"
echo "int _fltused;" >flt.c
clang --target=i686-pc-windows-msvc -c flt.c
for m in ${MODES:-strict fast}; do
    obj=()
    for f in "$src/../lights2/div.c" "$src/runtime.c" "$m"/*.c; do
        o="$m/$(basename "$f" .c).o"
        "${cc[@]}" ${TRACE_EDGES:+-DTRACE_EDGES} "$f" -o "$o"
        obj+=("$o")
    done
    "$lld" -flavor link /machine:x86 /timestamp:0 /nodefaultlib /subsystem:console /entry:entry /safeseh:no "${obj[@]}" flt.o kernel.lib window.lib /out:"$m${TRACE_EDGES:+-edges}.exe"
done
