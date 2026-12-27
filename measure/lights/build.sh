#!/bin/bash
set -euo pipefail
src="$PWD/measure/lights"
lld="$PWD/driver-sf-web/boxedwine/runtime/emsdk/upstream/bin/lld"
cd .bench/lights
python3 "$src/prepare.py"
cc=(clang --target=i686-pc-windows-msvc -march=i686 -mno-sse -mno-sse2 -mno-mmx -mfpmath=387 -fno-vectorize -fno-slp-vectorize -O2 -ffp-contract=off -fno-math-errno -fno-stack-protector -ffreestanding -DRAYMATH_STATIC_INLINE -DUSE_LIBTYPE_SHARED -I. "-I$src" "-I$src/win" -c)
link=("$lld" -flavor link /machine:x86 /timestamp:0 /nodefaultlib /subsystem:console /opt:noicf /opt:ref /safeseh:no)
llvm-dlltool -m i386 -k -d "$src/win/kernel.def" -l kernel.lib
echo 'int _fltused;' >flt.c
"${cc[@]}" flt.c "$src/win/host.c"
"${link[@]}" /dll /noentry host.o flt.o kernel.lib raylibdll.lib /out:bench.dll /implib:bench.lib
"${cc[@]}" lights.c "$src/win/entry.c"
mkdir -p blind oracle
"${link[@]}" /base:0x1000000 /fixed /entry:entry entry.o kernel.lib lights.o flt.o bench.lib raylibdll.lib /map:oracle/lights.map /out:blind/lights.exe
llvm-readobj --file-headers --coff-imports --coff-exports blind/lights.exe >headers
llvm-objdump -d blind/lights.exe >disasm
sha256sum blind/lights.exe
grep -E 'Machine:|SymbolCount:|Name: .*dll' headers
awk '/xmm|ymm|zmm/{s++} /\sf(add|sub|mul|div|sqrt)/{a++}END{print "x87 arithmetic",a,"SIMD",s+0;exit(!a || s)}' disasm
