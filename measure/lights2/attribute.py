"""Classify exclusive PC samples including optimized inline sites."""
from bisect import bisect_left
from collections import Counter
from pathlib import Path
import json,re,subprocess as sp

def dump(*args):
    return sp.check_output(['llvm-objdump',*args],text=True)
def jit(text,binary):
    # DWARF uses CODE-relative addresses. V8 offsets start after body size.
    section=int(re.search(r'CODE\s+\w+\s+(\w+)',dump('-h',binary))[1],16)
    buf=binary.read_bytes()
    starts={}
    for addr,name in re.findall(r'^([0-9a-f]+) <(\w+)>:',dump('-d',binary),re.M):
        i=int(addr,16)
        while buf[i]&128:i+=1
        starts[name]=i+1-section
    result={}
    for body in text.split('--- WebAssembly code ---')[1:]:
        name=re.search(r'name: (\w+)',body)
        if not name or name[1] not in starts or 'Source positions:' not in body:continue
        rows=body.split('Source positions:')[1].split('\n\n')[0]
        positions={int(k,16):int(v) for k,v in re.findall(r'^\s*([\da-f]+) +(\d+)\s*$',rows,re.M)}
        keys=sorted(positions)
        if not keys:continue
        for pc,off,op in re.findall(r'^0x(\w+)\s+(\w+)\s+[0-9a-f]+\s+(.+)$',body.split('Source positions:')[0],re.M):
            k=int(off,16)
            j=bisect_left(keys,k)
            near=min(keys[max(0,j-1):j+1],key=lambda v:abs(k-v))
            result[int(pc,16)]=(starts[name[1]]+positions[near],op,k==near,name[1])
    return result

import os
p=Path('.bench')/os.getenv('BUILD','lights2-prof')
binary=p/'web/fast.wasm'
text=(p/'jit').read_text()
pcs=Counter(int(k,16) for k in re.findall(r'^pc (\w+)$',text,re.M))
elapsed=float(re.search('mean ([0-9.]+)',(p/'sample.log').read_text())[1])
sites=jit(text,binary)
offsets=sorted({sites[a][0] for a in pcs if a in sites})
data=sp.check_output(['llvm-symbolizer','--output-style=JSON','--obj='+str(binary)],
                    input=''.join(hex(a)+'\n' for a in offsets),text=True)
dbg={int(row['Address'],16):row['Symbol'] for row in map(json.loads,data.splitlines())}
src={q.name:q.read_text().splitlines() for q in (p/'fast').glob('*.c')}
def category(file,num,line,name,op):
    # Exclusive categories. Prologue/epilogue and out-of-line helper
    # transitions are charged to calls, not to the arithmetic they wrap.
    if re.search(r'\b(callq?|ret[lq]?|push|pop)\b',op):return 'calls'
    if file=='x87.h':
        if 19<=num<=37:return 'x87-conversion'
        if 51<=num<=54 or num==57 or 79<=num<=138:return 'x87-flags'
        if 38<=num<=68:return 'x87-stack'
        return 'x87-arithmetic'
    if name=='fx_real_store':return 'x87-conversion'
    if file=='soft87.h' or name.endswith('87') or name.startswith(('fx_','__multi3','__lshrti3','__ashlti3')):return 'x87-arithmetic'
    if name in ('tail','invoke','popret','frame','replay','host'):return 'dispatch'
    if file.startswith(('ops','code')):
        if 'switch(' in line or line.startswith('int page'):return 'dispatch'
        if re.search(r'^case \d+:op\d+\(',line):return 'router-helper-setup'
        if 'FX_' in line or 'FPOP' in line or 'FPUSH' in line:
            if 'FX_OP' in line or 'FX_DIV' in line or 'FX_ROOT' in line:return 'x87-arithmetic'
            if 'FX_STORE' in line or 'fx_unpack' in line:return 'x87-conversion'
            return 'x87-stack'
        if 'PE_X87' in line:return 'relaxed-fp'
        if re.search(r'\b(MR[F]?\d+|PUSH32|POP32)\(',line):return 'guest-memory'
        if 'CC_' in line or ('FLAGS_' in line and '0x00u' not in line):return 'integer-flags'
        if 'LR_ENTER' in line or '_r_' in line or 'c->' in line and not 'eip' in line:return 'registers'
        if 'invoke(' in line or 'tail(' in line or 'popret(' in line or 'switch(' in line:return 'dispatch'
    if name.startswith(('slow','page')):return 'router-other'
    return 'unknown'
counts=Counter()
functions=Counter()
exact=0
with (p/'sites.tsv').open('w') as output:
    for pc,n in pcs.most_common():
        off,op,hit,name=sites.get(pc,(-1,'',False,''))
        frames=dbg.get(off,[])
        f=frames[0] if frames else {}
        file=Path(f.get('FileName','')).name
        num=f.get('Line',0)
        line=src[file][num-1] if file in src and num and num<=len(src[file]) else ''
        group=category(file,num,line,name,op)
        counts[group]+=n
        functions[name]+=n
        exact+=n*hit
        print(n,group,name,hex(pc),hex(off),int(hit),file,num,op,line[:125],sep='\t',file=output)
print('samples',pcs.total(),'JIT source position exact',exact,'mapped',pcs.total()-functions[''])
for key,n in counts.most_common():print(key,n,'%.3f%% %.4f ms/frame'%(n*100/pcs.total(),elapsed*n/pcs.total()))
print('functions',functions.most_common(22))
