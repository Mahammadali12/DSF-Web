#!/bin/bash
set -euo pipefail
src=$PWD/measure/lights2
old=$PWD/measure/lights
py="$PWD/driver-wasm-port/.venv/bin/python"
lld="$PWD/driver-sf-web/boxedwine/runtime/emsdk/upstream/bin/lld"
cd ".bench/${BUILD:-lights2}"
cc -Wall -O2 "$src/watch.c" -lX11 -o watch
"$py" "$src/window.py"
python3 "$src/clock.py"
llvm-dlltool -m i386 -k -d kernel32.def -l clock.lib
clang --target=i686-pc-windows-msvc -march=i686 -mno-sse -mno-sse2 -mno-mmx -mfpmath=387 -fno-vectorize -fno-slp-vectorize -O2 -ffp-contract=off -fno-math-errno -fno-stack-protector -ffreestanding -ffunction-sections -I. -Iupstream -Isys "-I$src/include" "-I$src" "-I$old" -DGL_APIENTRY= -DGL_APICALL= -DGL_GLES_PROTOTYPES=0 -c "$src/win.c" -o timed.o
mkdir -p timed
"$lld" -flavor link /machine:x86 /timestamp:0 /nodefaultlib /subsystem:console /opt:noicf /opt:ref /safeseh:no /dll /noentry timed.o support.o clock.lib opengl32.lib user32.lib gdi32.lib /out:timed/window.dll /implib:timed/host.lib
cp original.exe fast.exe timed/
cmp timed/original.exe blind/lights.exe
sha256sum timed/{*.exe,window.dll} web/{fast,direct}.wasm
