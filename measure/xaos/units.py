"""Compile standalone translation units and verify the linked runtime contract."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import subprocess as sp
import sys

d=Path('.bench/xaos/round2')
sdk=Path('driver-sf-web/boxedwine/runtime/emsdk/upstream')
common='-O2 -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -I.bench/mit/runtime -Imeasure/full'.split()
native='clang -m32 -march=i686 -msse2 -mfpmath=sse -fno-pie -isystem .bench/4b/sys/usr/include'.split()
wasm=[str(sdk/'bin/clang'),'--target=wasm32-unknown-emscripten','--sysroot='+str(sdk/'emscripten/cache/sysroot'),'-pthread','-matomics','-mbulk-memory','-msimd128']
units=sorted(d.glob('*.c'))
assert units and (d/'fused.tsv').exists()
failed=False
for arch,cc in [('native',native),('wasm',wasm)]:
    path=d/arch
    path.mkdir()
    def compile_one(unit):
        dest=path/unit.with_suffix('.o').name
        cmd=cc+common+['-c',str(unit),'-o',str(dest)]
        with dest.with_suffix('.log').open('w') as log:
            print(*cmd,file=log,flush=True)
            return sp.call(cmd,stderr=log,stdout=log)==0
    with ThreadPoolExecutor(max_workers=2) as pool:
        bad=[u.name for u,ok in zip(units,pool.map(compile_one,units)) if not ok]
    print(arch,'compiled',len(units)-len(bad),'of',len(units),'failed',bad,flush=True)
    if bad:
        failed=True
        for f in bad[:3]:
            print((path/Path(f).with_suffix('.log')).read_text()[:1000])
        continue
    names=set()
    refs=set()
    for row in sp.check_output(['llvm-nm',*path.glob('*.o')],text=True).splitlines():
        fields=row.split()
        if len(fields)>=2 and fields[-2]=='U':refs.add(fields[-1])
        elif len(fields)>=3 and fields[-2].isupper():names.add(fields[-1])
    missing=sorted(refs-names)
    print(arch,'requires',*missing,flush=True)
    if 'require_pe_tls' in missing:
        print(arch,'BLOCKED: no PE TLS loader binding for this host')
        failed=True
sys.exit(int(failed))
