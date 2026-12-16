#!/bin/sh
# Build the native 32-bit PE32 loader/bridge for Driver.exe.
#
# No multilib, no libc, no Wine: a freestanding i386 ELF that maps Driver.exe at
# its fixed image base, binds all 385 imports to in-process native shims, sets
# up a TEB/PEB + static TLS, and jumps to the PE entry point.
set -e
cd "$(dirname "$0")"
python3 gen_imports.py            # emits imports_gen.h from Driver.exe's imports
gcc -m32 -static -nostdlib -ffreestanding -fno-stack-protector \
    -fno-pic -no-pie -fno-builtin -O2 -o peloader peloader.c
ls -l peloader
g++ -std=c++17 -Wall -O2 renderer.cpp -o renderer -lSDL2 -lGL
