"""Bounded parallel compilation, stopping immediately on any failed unit."""
import os,subprocess as sp,sys,time,concurrent.futures as cf,resource
from pathlib import Path
d=Path('.bench/4b')/sys.argv[1]
src=Path('measure/full')
sdk=Path('driver-sf-web/boxedwine/runtime/emsdk/upstream')
lib=Path('.bench/4b/sys/usr/lib')
sysroot=sdk/'emscripten/cache/sysroot'
clang=str(sdk/'bin/clang')
native=['clang','-m32','-march=i686','-msse2','-mfpmath=sse','-fno-pie','-isystem','.bench/4b/sys/usr/include']
wasm=[clang,'--target=wasm32-unknown-emscripten','--sysroot='+str(sysroot),'-pthread','-matomics','-mbulk-memory','-msimd128']
common=['-ffp-contract=off','-fno-strict-aliasing','-fno-delete-null-pointer-checks','-fno-math-errno','-fwrapv','-I.bench/mit/runtime','-I'+str(src),'-I'+str(d)]
def run(cmd,log):
    with log.open('w') as f:
        print(*cmd,file=f,flush=True)
        if sp.call(cmd,stdout=f,stderr=f):
            print(log,log.read_text()[-1100:],flush=True)
            raise RuntimeError(log)
headers=max((src/h).stat().st_mtime for h in ('runtime.h','scope.h','x87.h','soft87.h','controls.inc'))
for arch,cc in [('native',native),('wasm',wasm)]:
    if 'wasm-only' in sys.argv and arch!='wasm':continue
    path=d/arch
    path.mkdir(exist_ok=True)
    units=sorted(d.glob('*.c'))
    if 'units' not in sys.argv:units.extend([src/'runtime.c',src/'unwind.c'])
    def build(f):
        obj=path/(f.stem+'.o')
        changed=max(f.stat().st_mtime,headers)
        if f.name=='table.c' and '#include "leaves.h"' in f.read_text():
            changed=max(changed,(src/'leaves.h').stat().st_mtime)
        if not obj.exists() or obj.stat().st_mtime<changed:
            opt='-O2'
            run(cc+common+[opt,'-c',str(f),'-o',str(obj)],obj.with_suffix('.log'))
        return str(obj)
    start=time.monotonic()
    with cf.ThreadPoolExecutor(max_workers=4) as pool:
        objects=list(pool.map(build,units))
    print(arch,'compile units',len(units),'seconds',time.monotonic()-start,flush=True)
    if 'units' in sys.argv:continue
    start=time.monotonic()
    if arch=='native':
        dest=d/'probe32'
        args=['gcc','-m32','-static','-no-pie','-B'+str(lib)+'/', '-L'+str(lib),*objects,'-lm']
    else:
        dest=d/'probe.wasm'
        args=[str(sdk/'bin/wasm-ld'),'--no-entry','--shared-memory','--initial-memory=134217728','--max-memory=134217728',
              '--global-base=67108864','--export=probe','--export=negative','--export=unwind_test','--strip-all',
              '--threads=2',*objects,'-L'+str(sysroot/'lib/wasm32-emscripten'),'-lc-mt','-lclang_rt.builtins-mt']
    run([*args,'-o',str(dest)],path/'link.log')
    print(arch,'link seconds',time.monotonic()-start,'bytes',dest.stat().st_size,flush=True)
