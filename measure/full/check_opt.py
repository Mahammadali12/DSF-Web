"""Check the masks in the emitted C, build options and optimized polling IR."""
from collections import Counter
from pathlib import Path
import re, shlex, subprocess, sys

d = Path('.bench/4b') / sys.argv[1]
live = (d/'live.bin').read_bytes()
old=(d.parent/'full/traps.tsv').read_text().splitlines()
current=(d/'traps.tsv').read_text().splitlines()
supported={'cpuid','fnclex','wait','stmxcsr','ldmxcsr','psubq','unpcklpd','repz ret','int3'}
assert current==[r for r in old if r.split('\t')[-1] not in supported]
print('unsupported sites remaining',len(current)-1,'removed',len(old)-len(current))
masks = {}
poll = None
for f in sorted(d.glob('ops*.c')):
    for line in f.open():
        m = re.match(r'void op(\d+)\(',line)
        if not m:
            continue
        mask = re.search(r'FLAGS_\w+_M\([^;]*?,0x([0-9a-f]{2})u',line)
        if mask:
            masks[int(m[1])] = int(mask[1],16)
        if '{c->eax = (uint32_t)(MR32(c->ecx));}' in line:
            poll = (f,line,m[1])
assert poll is not None
counts = Counter()
calls = 0
site = re.compile(r'case (\d+):(.*)')
op = re.compile(r'op(\d+)\(c')
for f in d.glob('code*.c'):
    for line in f.open():
        if line.startswith('int page'):
            base = int(line[8:line.index('(')])*256
        match = site.match(line)
        if not match:
            continue
        p = base + int(match[1])
        if 'invoke(t,' in line:
            assert live[p] == 63
            calls += 1
        m = op.match(match[2])
        if m and int(m[1]) in masks:
            assert masks[int(m[1])] == live[p]
            counts[live[p]] += 1
assert counts[0] and counts[63] and calls
print('emitted masks checked',counts.total(),'zero',counts[0],'partial',counts.total()-counts[0]-counts[63],
      'all',counts[63],'call barriers',calls)
# Let the optimizer see the entire polling loop, including a real generated
# MOV helper. Verify the volatile scalar read remains on the back edge.
src,body,number = poll
loop = d/'poll-test.h'
loop.write_text('#include "runtime.h"\n'+body+'unsigned polling(CPU*c){do { op'+number+'(c); } while(!c->eax);return c->eax;}\n')
for arch in ('native','wasm'):
    path = d/arch
    objects = list(path.glob('*.o'))
    for obj in objects:
        cmd = shlex.split(obj.with_suffix('.log').read_text().splitlines()[0])
        flags = cmd[:cmd.index('-c')]
        assert [x for x in flags if x.startswith('-O')]==['-O2']
        assert obj.stat().st_mtime_ns >= Path(cmd[cmd.index('-c')+1]).stat().st_mtime_ns
        if obj.stem == src.stem:
            cc = flags
    print(arch,len(objects),'objects -O2 checked, poll helper',src.name,'op'+number)
    ir = subprocess.check_output(cc+['-S','-emit-llvm','-x','c',str(loop),'-o','-'],text=True)
    block = re.search(r'define [^\n]*@polling\(.*?\n}',ir,re.S)[0]
    print(block)
    label = re.search(r'^(\w+):[^\n]*\n(?:(?!^\w+:).)*load volatile i32',block,re.M|re.S)
    assert label and re.search(r'br i1 .*label %'+label[1]+r'\b',block)
