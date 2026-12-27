#!/bin/bash
set -euo pipefail
d=.bench/pe
mkdir -p "$d"
clang --target=i686-pc-windows-msvc -march=i686 -mno-sse -mno-sse2 -mno-mmx \
    -O2 -ffreestanding -fno-builtin -fno-stack-protector -ffp-contract=off \
    -fno-math-errno -fno-strict-aliasing -c measure/pe/scene.c -o "$d/scene.obj"
driver-sf-web/boxedwine/runtime/emsdk/upstream/bin/lld -flavor link /machine:x86 \
    /timestamp:0 /fixed /nodefaultlib /entry:scene /subsystem:console /base:0x1000000 \
    /opt:noicf /map:"$d/scene.map" /out:"$d/scene.exe" "$d/scene.obj"
llvm-objdump -d --x86-asm-syntax=intel "$d/scene.exe" > "$d/scene.asm"
llvm-readobj --coff-imports --coff-exports "$d/scene.exe" > "$d/symbols"
sha256sum "$d/scene.exe"
driver-wasm-port/.venv/bin/python measure/pe/image.py
sys=.bench/4b/sys/usr
clang -m32 -O2 -fno-pie -isystem "$sys/include" -I"$d" -c measure/pe/host.c -o "$d/host.o"
gcc -m32 -static -no-pie -B"$sys/lib/" -L"$sys/lib" "$d/host.o" -pthread -o "$d/original"
