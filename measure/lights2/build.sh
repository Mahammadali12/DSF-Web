#!/bin/bash
set -euo pipefail
root=$PWD
src=$PWD/measure/lights2
old=$PWD/measure/lights
lld=$PWD/driver-sf-web/boxedwine/runtime/emsdk/upstream/bin/lld
cd .bench/lights2
mkdir -p upstream/external sys/{GLES2,KHR} blind oracle
while read -r sha file; do
    if [[ ! -e upstream/$file ]]; then
        curl -fsSL --retry 2 "https://raw.githubusercontent.com/raysan5/raylib/5.5/src/$file" -o "upstream/$file"
    fi
done < "$src/raylib.sha256"
(cd upstream && sha256sum -c "$src/raylib.sha256")
cp /usr/include/GLES2/{gl2,gl2ext,gl2platform}.h sys/GLES2/
cp /usr/include/KHR/khrplatform.h sys/KHR/
python3 "$old/prepare.py"
python3 "$src/prepare.py"
cc=(clang --target=i686-pc-windows-msvc -march=i686 -mno-sse -mno-sse2 -mno-mmx -mfpmath=387 -fno-vectorize -fno-slp-vectorize -O2 -ffp-contract=off -fno-math-errno -fno-stack-protector -ffreestanding -ffunction-sections -I. -Iupstream -Isys "-I$src/include" "-I$src" "-I$old" -DGL_APIENTRY= -c)
link=("$lld" -flavor link /machine:x86 /timestamp:0 /nodefaultlib /subsystem:console /opt:noicf /opt:ref /safeseh:no)
flags=(-DRAYMATH_STATIC_INLINE -DEXTERNAL_CONFIG_FLAGS -DSUPPORT_MODULE_RSHAPES -DSUPPORT_QUADS_DRAW_MODE -DSUPPORT_DEFAULT_FONT -DSUPPORT_RPRAND_GENERATOR -DGRAPHICS_API_OPENGL_ES2)
printf '%s\n' "${flags[@]}" >flags
"${cc[@]}" "${flags[@]}" '-DGL_APICALL=__declspec(dllimport)' -include platform.h -x c "$old/win/entry.c" lights.c "$src/core.c" "$src/batch.c" "$src/support.c" "$src/trig.c" upstream/rshapes.c rtext.inc rtextures.inc
llvm-dlltool -m i386 -k -d "$old/win/kernel.def" -l kernel.lib
{ echo LIBRARY window.dll; echo EXPORTS; llvm-nm --undefined-only batch.o | sed -n 's/.*__imp__\(gl.*\)/\1/p'; printf '%s\n' PlatformOpen PlatformClose PlatformSwap BenchInspect BenchConfig BenchLoop BenchFinish; } >window.def
llvm-dlltool -m i386 -d window.def -l window.lib
"${link[@]}" /base:0x1000000 /fixed /entry:entry entry.o lights.o core.o batch.o support.o trig.o rshapes.o rtext.o rtextures.o kernel.lib window.lib /map:oracle/lights.map /out:blind/lights.exe
py="$root/driver-wasm-port/.venv/bin/python"
"$py" "$src/window.py"
for dll in kernel32 opengl32 gdi32 user32; do
    llvm-dlltool -m i386 -k -d "$dll.def" -l "$dll.lib"
done
"${cc[@]}" -DGL_APICALL= -DGL_GLES_PROTOTYPES=0 "$src/win.c"
"${link[@]}" /dll /noentry win.o support.o kernel32.lib opengl32.lib user32.lib gdi32.lib /out:window.dll /implib:host.lib
llvm-objdump -d blind/lights.exe >disasm
llvm-readobj --file-headers --coff-imports --coff-exports blind/lights.exe >headers
grep -E 'Machine:|SymbolCount:|Name: .*dll' headers
awk '/xmm|ymm|zmm/{s++} /\sf(add|sub|mul|div|sqrt)/{a++}END{print "x87 arithmetic",a,"SIMD",s+0;exit(!a || s)}' disasm
sha256sum blind/* window.dll
cp blind/lights.exe original.exe
