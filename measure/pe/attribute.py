"""Classify exclusive PC samples including optimized inline sites."""
from bisect import bisect_left
from collections import Counter
from pathlib import Path
import json,re,subprocess as sp

p=Path('.bench/pe/prof')
code=(p.parent/'lift/code0000.c').read_text().splitlines()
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

def category(frames,op,name):
    if not frames:return 'unknown'
    f=frames[0]
    file=Path(f['FileName']).name
    n=f['Line']
    funcs={row['FunctionName'] for row in frames}
    if re.search(r'\b(callq?|ret[lq]?)\b',op):return 'calls'
    # llvm-symbolizer can name the previous function on Wasm (code
    # section offset). Use DWARF line rows and the actual JIT symbol.
    if name:
        funcs=set()
        if name=='__multi3':return 'math'
        if file=='x87.h':
            if 19<=n<=37:return 'memory'
            if 51<=n<=54 or 79<=n<=138:return 'flags'
            if 38<=n<=68:return 'stack'
    if funcs.intersection('fx_defer fx_precision fx_record fx_cancel fx_product fx_shift'.split()):return 'flags'
    if file=='soft87.h' and n in (55,59,70,134,140,145,146,209,251,254):return 'flags'
    if file=='x87.h' and n in (53,57):return 'flags'
    if funcs.intersection('fx_reg fx_write fx_push fx_swap fx_exponents'.split()):return 'stack'
    if 'fx_unpack' in funcs:return 'memory'
    if file in ('soft87.h','x87.h') or name=='fx_soft':return 'math'
    if file=='code0000.c' and n:
        line=code[n-1]
        if 'FX_' in line and 'vmovdqu' in op and '],xmm' in op and 'FX_OP' in line:
            return 'calls' # outgoing 16-byte by-value FX argument
        if 'MR' in line or 'PUSH32' in line or 'POP32' in line:return 'memory'
        if 'FX_' in line or 'FPOP' in line:
            if 'FX_OP' in line or 'FX_DIV' in line or 'FX_ROOT' in line:return 'calls'
            return 'stack'
        if 'CC_' in line or 'FLAGS_' in line and '0x00u' not in line:return 'flags'
        if '_r_' in line or 'LR_' in line:return 'registers'
    return 'unknown'

def profile(arch,cw):
    text=(p/f'{arch}.{cw}').read_text()
    counts=Counter(int(a,16) for a in re.findall(r'^pc (\w+)$',text,re.M))
    if arch=='wasm':
        binary=p/'debug.wasm'
        sites=jit(text,binary)
    else:
        binary=p/'debug'
        sites={int(a,16):(int(a,16),op,True,'') for a,op in re.findall(
            r'^ *([0-9a-f]+):\s+(.+)$',dump('-d','--no-show-raw-insn',binary),re.M)}
    offsets={sites[a][0] for a in counts if a in sites}
    data=sp.check_output(['llvm-symbolizer','--output-style=JSON','--obj='+str(binary)],
                         input=''.join(hex(a)+'\n' for a in offsets),text=True)
    dbg={int(row['Address'],16):row['Symbol'] for row in map(json.loads,data.splitlines())}
    total=Counter()
    exact=0
    with (p/f'{arch}.{cw}.tsv').open('w') as file:
        for pc,n in counts.most_common():
            off,op,match,name=sites.get(pc,(-1,'',False,''))
            frames=dbg.get(off,[])
            group=category(frames,op,name)
            total[group]+=n
            exact+=n*match
            inline='/'.join(x['FunctionName']+':'+str(x['Line']) for x in frames)
            print(n,group,hex(pc),hex(off),int(match),inline,op,sep='\t',file=file)
    print(arch,cw,total.total(),'exact',exact,dict(total))
    print(' '.join('%s %.2f'%(k,total[k]*100/total.total()) for k in
                   'math stack memory registers calls flags unknown'.split()))
for cw in (127,639):
    for arch in ('native','wasm'):profile(arch,cw)
