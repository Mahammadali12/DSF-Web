#!/bin/bash
set -euo pipefail
cd .bench/xaos
sha256sum blind/xaos.exe libwinpthread-1.dll
for f in blind/xaos.exe libwinpthread-1.dll; do
  llvm-readobj --file-headers --coff-imports "$f" | grep -E 'Machine:|SymbolCount|PointerToSymbol|Name: .*([dD][lL][lL])$|TableSize:|DebugSize:'
  llvm-objdump -d "$f" | awk '/xmm|ymm|zmm|\s(ldmxcsr|stmxcsr)\s/{s++} /\sf(add|sub|mul|div|sqrt)/{a++} /\sfldcw\s/{c++} END{print "x87 arithmetic",a+0,"SIMD/MXCSR",s+0,"fldcw",c+0;exit(s!=0)}'
done
cmp run1.bin run2.bin
cmp run1.bin run3.bin
sha256sum run?.bin
