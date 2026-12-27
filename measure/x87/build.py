"""Build from a raw, relocation-free x87 text section. No application inputs."""
from pathlib import Path
import sys,subprocess as sp,hashlib,re,os
d=Path('.bench/x87')
d.mkdir(exist_ok=True,parents=True)
src=Path('measure/x87')
mode=sys.argv[1]
modes='--modes' in sys.argv
extra=modes or '--extra' in sys.argv
if extra:
    d=d/('modes' if modes else 'extended')
    d.mkdir(exist_ok=True)
out=d/mode
out.mkdir(exist_ok=True)
obj=d/'probes.o'
raw=d/'probes.bin'
def call(*args):
    sp.run(args,check=True)
def get(*args):return sp.check_output(args,text=True)
call('as','--32',src/'probes.S',*([src/'extra.S'] if extra else []),
     *([src/'modes.S'] if modes else []),'-o',obj)
call('objcopy','-O','binary','-j','.text',obj,raw)
code=raw.read_bytes()
assert 'R_386' not in get('readelf','-r',obj)
asm=get('objdump','-dr','-Mintel',obj)
assert 'xmm' not in asm and 'ymm' not in asm
(d/'probes.asm').write_text(asm)
sym=[(int(p,16),name) for p,name in re.findall(r'^(\w+) <(\w+)>:',asm,re.M)]
base=0x10000
with (d/'entries.h').open('w') as f:
    print('#define STATUS_AFTER',[name for _,name in sym].index('status_after'),file=f)
    print('#define FAST_END',[name for _,name in sym].index('fast_rev'),file=f)
    print('#define PROBES(X)',*(f'X({name},{base+off}u)' for off,name in sym),file=f)
(d/'ids').write_text('\n'.join(name for p,name in sym))
print('text bytes',len(code),'functions',len(sym),'SHA256',hashlib.sha256(code).hexdigest())
from toolchain import common,native,link,wasm,ws,sdk
if extra:common[:0]=['-DEXTRA','-I'+str(d)]
if mode=='hardware':
    call(*native,*common,'-DHARDWARE','-c',src/'harness.c','-o',out/'harness.o')
    call(*link,out/'harness.o',obj,'-o',out/'test')
    dis=get('objdump','-d','-Mintel',out/'test')
    begin=int(re.search(r'^(\w+) <reset87>:',dis,re.M)[1],16)
    part=get('objdump','-d','-Mintel','--start-address='+str(begin),'--stop-address='+str(begin+len(code)),out/'test')
    (out/'linked.asm').write_text(part)
    parsed=bytes.fromhex(''.join(re.findall(r'^\s*[\da-f]+:\s+((?:[a-f0-9]{2}\s)+)',part,re.M)))
    assert code==parsed and 'xmm' not in part
    print('linked ELF32 bytes identical, no SSE in probes')
    sys.exit()
os.environ.update(PYTHONPATH='.bench/deps:.bench/mit/tools',X87PC='1')
assert mode in ('before','after','reference')
generator=Path('measure/full')
if mode=='reference':
    assert not extra
    generator=out/'generator'
    generator.mkdir(exist_ok=True)
    for name in ['emit.py','liveness.py','raw.py','fuse.py','runtime.h','x87.h','x87.py']:
        (generator/name).write_text(get('git','show','5ac70aa:measure/full/'+name))
    common.insert(0,'-I'+str(generator))
options=[]
if mode=='before':
    # The original runtime plus the upstream emitter, with identical raw routing.
    (out/'runtime.h').write_text(get('git','show','50cc9fc:measure/full/runtime.h'))
    common.insert(0,'-I'+str(out))
    options.append('--mit-x87')
call(sys.executable,generator/'emit.py',out,'--raw',raw,*options)
call(sys.executable,generator/'fuse.py',out,'--raw',raw)
assert len((out/'traps.tsv').read_text().splitlines())==1
fast={int(row.split()[0],16) for row in (out/'fused.tsv').read_text().splitlines()[1:]}
required={base+p for p,name in sym if name.startswith('fast_')}
assert required<=fast if extra else required==fast
for name,cc in [('native',native),('wasm',wasm)]:
    objects=[]
    for unit in [src/'harness.c',*sorted(out.glob('*.c'))]:
        o=out/(name+unit.stem+'.o')
        call(*cc,*common,'-c',unit,'-o',o)
        objects.append(o)
    if name=='native':call(*link,*objects,'-lm','-o',out/'test')
    else:call(sdk/'bin/wasm-ld','--no-entry','--export=run','--strip-all','--threads=2',
              *objects,'-L'+str(ws/'lib/wasm32-emscripten'),'-lc-mt','-lclang_rt.builtins-mt','-o',out/'test.wasm')
