"""Relink the complete optimized image with only the Stage 2 harness added."""
from pathlib import Path
import hashlib, json, pefile, re, shlex, shutil, subprocess as sp, sys

stage=Path('.bench/stage2')
full=Path('.bench/4b')/sys.argv[1]
out=full/'bench'
out.mkdir(exist_ok=True)
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
for name in ('entries.h','scores.json','original'):
    shutil.copy2(stage/name,out/name)
    print(name,digest(out/name))
# Recheck the actual PE text in the reused original baseline.
sp.run(['objcopy','-O','binary','--only-section=.guest',out/'original',out/'text.bin'],check=True)
pe=pefile.PE('Driver.exe',fast_load=True)
section,=[s for s in pe.sections if s.Name.rstrip(b'\0')==b'.text']
assert (out/'text.bin').read_bytes()==section.get_data()
print('original .guest matches PE .text',digest(out/'text.bin'))
entries=(out/'entries.h').read_text()
scores=json.loads((out/'scores.json').read_text())
def value(key):
    return int(re.search(r'^#define '+key+r' (\d+)',entries,re.M)[1])
assert value('CASES')==len(scores)
for i,(name,score) in enumerate(scores.items()):
    assert value('ID_'+name)==i and value('PC_'+name)==int(score['ip'],16)
for arch in ('native','wasm'):
    path=full/arch
    def command(unit):
        return shlex.split((path/(unit+'.log')).read_text().splitlines()[0])
    link=command('link')
    objects=[Path(x) for x in link if x.endswith('.o')]
    assert sorted(objects)==sorted(path.glob('*.o')) and len(objects)==len(list(full.glob('*.c')))+2
    flags=command('runtime')
    flags=flags[:flags.index('-c')]
    assert '-O2' in flags
    for obj in objects:
        line=command(obj.stem)
        assert line[:line.index('-c')]==flags
    def manifest():
        return ''.join(f'{digest(p)}  {p}\n' for p in objects)
    evidence=manifest()
    (out/(arch+'.sha256')).write_text(evidence)
    print(arch,'image objects reused',len(objects),'manifest',digest(out/(arch+'.sha256')))
    obj=out/(arch+'.o')
    # Only the benchmark wrapper is compiled. Preserve the original full link
    # command, including every object, and route the CRT entry to the wrapper.
    cc=flags+['-DFULL_IMAGE','-I'+str(out),'-c','measure/cpu/bench.c','-o',str(obj)]
    print(shlex.join(cc),flush=True)
    sp.run(cc,check=True)
    assert link[-2]=='-o'
    if arch=='native':
        extra=['-Wl,--wrap=main',f'-Wl,--section-start=.fixture={value("DATA"):#x}']
        binary=out/'native'
    else:
        extra=['--export='+k for k in ('prepare','footprint','run')]
        binary=out/'bench.wasm'
    cmd=link[:-2]+[str(obj),*extra,'-o',str(binary)]
    (out/(arch+'.link')).write_text(shlex.join(cmd)+'\n')
    sp.run(cmd,check=True)
    assert manifest()==evidence
    print(binary,'bytes',binary.stat().st_size,'sha256',digest(binary))
