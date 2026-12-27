#!/bin/bash
set -euo pipefail
src="$PWD/measure/lights"
lld="$PWD/driver-sf-web/boxedwine/runtime/emsdk/upstream/bin/lld"
cd .bench/lights
# Redirect only the named IAT references in a copy of the original COFF object.
# The original test machine code and the original uninstrumented PE stay intact.
flags=()
: >proxy.inc
: >aliases.inc
for name in $(sed -nE 's/^(int|void) Replay([A-Za-z]+)\(.*/\2/p' "$src/replay.h"); do
    flags+=(--redefine-sym "__imp__${name}=__imp__Replay${name}")
    echo "__typeof__(Replay$name) *__imp_Replay$name=Replay$name;" >>proxy.inc
    echo "#define $name Replay$name" >>aliases.inc
done
llvm-objcopy "${flags[@]}" lights.o calls.o
printf 'LIBRARY opengl32.dll\nEXPORTS\nglReadPixels@28\nglGetIntegerv@8\nglGetTexParameteriv@12\nglGetError@0\n' >gl.def
llvm-dlltool -m i386 -k -d gl.def -l gl.lib
clang --target=i686-pc-windows-msvc -march=i686 -msse2 -mfpmath=sse -O2 -ffreestanding -DUSE_LIBTYPE_SHARED -I. -I"$src" -include "$src/replay.h" -include proxy.inc -c "$src/replay.c" -o replay.o
"$lld" -flavor link /machine:x86 /timestamp:0 /nodefaultlib /subsystem:console /entry:entry /safeseh:no entry.o kernel.lib calls.o replay.o gl.lib flt.o bench.lib raylibdll.lib /out:replay.exe
