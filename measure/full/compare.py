"""Verify provenance, then identify each selected arm in the old Wasm run switch."""
from select_hot import L
from pathlib import Path
import collections, re, json, hashlib, subprocess as sp

old=Path('.bench/stage2')
d=Path('.bench/4b2')
scores=json.loads((old/'scores.json').read_text())
for name,score in scores.items():
    code,_=L.lift(int(score['ip'],16))
    shard=(old/(name+'.c')).read_bytes()
    assert shard==('#include "entries.h"\n'+code).encode()
    print(name, score['ip'],'regenerated identical C',hashlib.sha256(shard).hexdigest())
asm=sp.check_output(['llvm-objdump','-d','--no-show-raw-insn',old/'bench.wasm'],text=True)
(d/'stage2.asm').write_text(asm)
ops=re.findall(r'^\s*([0-9a-f]+):\s+([\w.]+)[ \t]*([^\n]*)',asm.split('<run>:',1)[1].split('<>:',1)[0],re.M)
start=next(n for n,(_,op,arg) in enumerate(ops) if op=='br_table')
cases=[int(s) for s in re.search(r'\{(.*?)\}',ops[start][2])[1].split(',')]
# Match structured ends at the branch table's nesting depth.
ends=[]
level=0
for i,(_,op,arg) in enumerate(ops[start+1:],start+1):
    if op in ('block','loop','if'):level+=1
    if op=='end':
        if level==0:ends.append(i)
        else:level-=1
for name,idx in json.loads((d/'diag.json').read_text()).items():
    dest=cases[idx]
    part=ops[ends[dest]+1:ends[dest+1]]
    assert part and any(op=='loop' for _,op,arg in part)
    (d/(name+'.stage2.asm')).write_text(''.join(f'{p} {op} {arg}\n' for p,op,arg in part))
    counts=collections.Counter(op for _,op,_ in part)
    print(name,'Stage 2 Wasm run arm',part[0][0],part[-1][0],
          {k:counts[k] for k in ['call','call_indirect','br_table','local.set','local.tee','i32.load','i32.store']})
    before=(old/(name+'.c')).read_text()
    after=(d/(name+'.expanded')).read_text()
    def masks(text):return re.findall(r'(?:FLAGS_\w+_M|SETZSP_M)\([^;]*?,(0x\w+)\)',text)
    print('C flag masks',name,masks(before),'identical to full',masks(before)==masks(after))
    assert masks(before)==masks(after)
    pagecalls=collections.Counter()
    for f in d.glob('page*.asm'):
        pagecalls.update(re.findall(r'R_WASM_FUNCTION_INDEX_LEB\s+(op\d+)\+',f.read_text()))
    expected=collections.Counter(re.findall(r'\b(op\d+)\(', (d/(name+'.cases')).read_text()))
    assert not expected-pagecalls
    print(name,'full Wasm page object helper relocations cover',expected.total(),'C operation sites')
