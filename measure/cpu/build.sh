#!/bin/bash
set -euxo pipefail
d=.bench/stage2
mkdir -p "$d" .bench/mit
git -C .bench/nfsu2-web archive 9e0230212776f6c9a4d0db30c1963e9730138553 tools/lift.py tools/split_reloc.py runtime/cpu.h LICENSE | tar xf - -C .bench/mit
cmp .bench/mit/LICENSE measure/replay/LICENSE.nfsu2-web
: >.bench/mit/tools/retpast.txt
: >.bench/mit/runtime/splitscreen_mem.h
export PYTHONPATH=.bench/deps:.bench/mit/tools:measure/path:measure/cpu
py=driver-wasm-port/.venv/bin/python
"$py" measure/cpu/select_hot.py all2 > "$d/rank"
X87PC=1 "$py" measure/cpu/generate.py all2 > "$d/gen.log"
source "$d/link"
printf -v DATA "0x%x" "$DATA"
printf -v CODE "0x%x" "$CODE"
printf '#define %s __builtin_%s\n' memcpy memcpy memset memset memmove memmove > "$d/string.h"
for fn in nearbyint floor ceil trunc sqrt; do echo "#define $fn __builtin_$fn"; done > "$d/math.h"
common=(-I"$d" -I.bench/mit/runtime -ffreestanding -fno-stack-protector -nostdlib -O3 -fno-math-errno -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks)
native=(-m32 -fno-pie -static -msse2 -mfpmath=sse -Wl,--section-start=.fixture="$DATA")
src=measure/cpu/bench.c
clang "${common[@]}" "${native[@]}" -DORIGINAL "$src" "$d/machine.S" -Wl,--section-start=.guest="$CODE" -o "$d/original"
shards=("$d"/{root,vector,matrix,mask,lookup,scatter}.c)
clang "${common[@]}" "${native[@]}" "$src" "${shards[@]}" -o "$d/native"
sdk=driver-sf-web/boxedwine/runtime/emsdk/upstream/bin
"$sdk/clang" --target=wasm32 -msimd128 -mbulk-memory "${common[@]}" -Wl,--global-base="$GLOBAL",--no-entry,--export=prepare,--export=footprint,--export=run "$src" "${shards[@]}" -o "$d/bench.wasm"
objcopy -O binary --only-section=.guest "$d/original" "$d/text.bin"
"$py" - <<'PY'
import pefile, pathlib, hashlib
pe=pefile.PE('Driver.exe',fast_load=True)
s,=[s for s in pe.sections if s.Name.rstrip(b'\0')==b'.text']
data=pathlib.Path('.bench/stage2/text.bin').read_bytes()
assert data==s.get_data()
print('PE .text byte match',len(data),hashlib.sha256(data).hexdigest())
PY
readelf -S "$d/original" | grep -E 'guest|fixture'
