"""Link the full Wasm translation to the browser scheduler, without the probes."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

d=Path('.bench/4b')/sys.argv[1]
out=Path('driver-wasm-port/build/x86')
sdk=Path('driver-sf-web/boxedwine/runtime/emsdk/upstream')
sysroot=sdk/'emscripten/cache/sysroot'
layout=json.loads((out/'layout.json').read_text())
layout.pop('cold',None)
base=1132462080
assert layout['pageMap']+(layout['limit']>>12)<=base
assert hashlib.sha256(Path('Driver.exe').read_bytes()).hexdigest()==layout['hash']
objects=[]
for unit in sorted(d.glob('*.c')):
    obj=d/'wasm'/(unit.stem+'.o')
    if obj.stat().st_mtime<unit.stat().st_mtime:raise ValueError('Rebuild '+str(obj))
    objects.append(obj)
if not objects:raise ValueError('Missing translation')
runtime=d/'browser.o'
subprocess.run([sdk/'bin/clang','--target=wasm32-unknown-emscripten','--sysroot='+str(sysroot),
    '-pthread','-matomics','-mbulk-memory','-msimd128','-ffp-contract=off','-fno-strict-aliasing',
    '-fno-delete-null-pointer-checks','-fno-math-errno','-fwrapv','-I.bench/mit/runtime',
    '-Imeasure/full','-I'+str(d),'-O2','-c','measure/full/browser.c','-o',runtime],check=True)
dest=out/'full.wasm'
subprocess.run([sdk/'bin/wasm-ld','--no-entry','--shared-memory','--initial-memory=1207959552',
    '--max-memory=1207959552','--global-base='+str(base),'-z','stack-size=8388608','--strip-debug',
    '--threads=2',runtime,*objects,'-L'+str(sysroot/'lib/wasm32-emscripten'),'-lc-mt',
    '-lclang_rt.builtins-mt','-o',dest],check=True)
layout['whole']=hashlib.sha256(dest.read_bytes()).hexdigest()
(out/'full.json').write_text(json.dumps(layout))
print(len(objects),'guest objects',dest.stat().st_size,'bytes',layout['whole'])
