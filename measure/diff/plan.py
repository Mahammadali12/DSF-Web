"""Build the private differential loader's entry manifest from the CFG and PE."""
from pathlib import Path
import collections,csv,struct,re
from iced_x86 import Decoder,InstructionInfoFactory,OpAccess,FlowControl as F,Register as R,Mnemonic as M
import pefile
from paths import work as d, full as src
def rows(file):
    with file.open() as f:yield from csv.DictReader(f,delimiter='\t')
pe=pefile.PE('Driver.exe',fast_load=True)
base=pe.OPTIONAL_HEADER.ImageBase
data=pe.get_memory_mapped_image()
def raw(p,n):return data[p-base:p-base+n]
def decode(p,n):return list(Decoder(32,raw(p,n),ip=p))
fast={int(r['entry'],16) for r in rows(src/'fused.tsv')}
kernels={k:int(s,16) for k,s in re.findall(r'^(\w+) (0x\w+) calls',Path('.bench/stage2/gen.log').read_text(),re.M)}
rank={int(r.split()[1],16) for r in Path('.bench/stage2/rank').read_text().splitlines() if r}
specialized='#include "leaves.h"' in (src/'table.c').read_text()
if specialized:rank.add(0x40b110)
blocks=collections.defaultdict(list)
bad=set()
for r in rows(Path('.bench/4a/blocks.tsv')):
    owners=[int(s,16) for s in r['owners'].split(',') if s]
    if len(owners)!=1:bad.update(owners);continue
    if owners[0] in rank:blocks[owners[0]].append((int(r['start'],16),int(r['endExclusive'],16)))
switch={int(r['site'],16) for r in rows(Path('.bench/4a/switches.tsv'))}
factory=InstructionInfoFactory()
def safe(p):
    if p in bad or not blocks[p] or blocks[p][0][0]!=p:return
    if blocks[p][-1][1]-p>2048:return
    ins=[i for a,b in blocks[p] for i in decode(a,b-a)]
    pcs={i.ip for i in ins}
    ret=set()
    for i in ins:
        if i.flow_control in (F.CONDITIONAL_BRANCH,F.UNCONDITIONAL_BRANCH):
            if i.near_branch_target not in pcs:return
        elif i.flow_control==F.INDIRECT_BRANCH:
            if i.ip not in switch:return
        elif i.flow_control==F.RETURN:
            if i.mnemonic!=M.RET:return
            ret.add(i.immediate16 if i.op_count else 0)
        elif i.flow_control!=F.NEXT:return
        if i.flow_control in (F.CONDITIONAL_BRANCH,F.NEXT) and i.next_ip not in pcs:return
        if i.has_lock_prefix or 'fs:' in str(i) or 'gs:' in str(i):return
    if len(ret)!=1:return
    n=0
    for i in ins:
        if n>=5:break
        if i.flow_control!=F.NEXT or i.ip!=p+n:return
        n+=i.len
    if n<5 or any(a<p+5 for a,b in blocks[p][1:]):return
    return ins,n,ret.pop()
def writes(i):
    return [m for m in factory.info(i).used_memory() if m.access not in (OpAccess.READ,OpAccess.COND_READ)]
plans=[]
for pc in sorted(rank):
    cand=safe(pc)
    if not cand:continue
    ins,n,adjust=cand
    other=[i for i in ins if any(m.base!=R.ESP for m in writes(i))]
    if pc in [kernels['mask'],kernels['vector'],kernels['root']] or (
        pc not in fast and len(ins)>200 and sum('xmm' in str(i) for i in ins)>200 and
        len(other)==4 and all(str(i).startswith('mov [eax') for i in other)):
        # Confirm all external stores are exactly four dwords at arg 1.
        assert len(other)==4
        depth=0
        ptr=None
        for i in ins:
            if i.mnemonic==M.SUB and i.op0_register==R.ESP:depth+=i.immediate32
            if i.mnemonic==M.PUSH:depth+=4
            if i in other:
                mem,=writes(i)
                assert ptr and mem.base==R.EAX and not mem.index and mem.displacement in (0,4,8,12)
            if any(r.register==R.EAX and r.access not in (OpAccess.READ,OpAccess.COND_READ) for r in factory.info(i).used_registers()):
                ptr=i.mnemonic==M.MOV and i.memory_base==R.ESP and i.memory_displacement==depth+4
        batch=3 if pc==kernels['root'] else 2
    elif pc==kernels['lookup']:
        assert not other
        batch=1
    else:
        # Read-only scalar leaf bodies, including verified switch tables.
        allowed='mov movzx movsx lea cmp test add sub neg inc dec and or xor not ret jmp'.split()
        if other or any(writes(i) or i.op0_register==R.ESP or (str(i).split()[0] not in allowed and
             i.flow_control!=F.CONDITIONAL_BRANCH) for i in ins):continue
        if any(i.memory_base==R.ESP and (i.memory_index or not 4<=i.memory_displacement<=64) for i in ins):continue
        if any(str(i).startswith('lea ') and i.memory_base==R.ESP for i in ins):continue
        batch=1
    plans.append((batch,pc,n,adjust,int(pc in fast)))
assert {kernels[name] for name in ('lookup','mask','vector','root')}<=set(p for _,p,*_ in plans)
if specialized:
    # This scalar leaf mutates its one stack argument and returns ST(0).
    # Include it in a separate batch without changing the original 18 IDs.
    pc=0x40b110
    assert blocks[pc]==[(pc,pc+163)]
    ins,n,adjust=safe(pc)
    assert pc in fast and not adjust and ins[-1].ip==pc+162
    assert all(m.base==R.ESP for i in ins for m in writes(i))
    plans.append((4,pc,n,adjust,1))
plans.sort()
with (d/'sites.h').open('w') as h,(d/'hooks.S').open('w') as asm,(d/'plan.tsv').open('w') as f:
    print('#include "bridge.S"',file=asm)
    print('id\tbatch\tpc\tfast\tadjust\tspans',file=f)
    for j,(batch,p,n,adj,eligible) in enumerate(plans):
        print(f'extern void hook{j}(void);',file=h)
        print(f'HOOK {j},{adj},{p+n}',file=asm)
        print('.byte '+','.join(map(str,raw(p,n))),file=asm)
        print(f'jmp {p+n}',file=asm)
        print(j,batch,f'{p:08x}',eligible,adj,','.join(f'{a:x}-{b:x}' for a,b in blocks[p]),sep='\t',file=f)
    print('.section .note.GNU-stack,"",@progbits',file=asm)
    print('static const Site sites[]={',file=h)
    for j,(batch,p,n,adj,eligible) in enumerate(plans):
        print(f'{{{p}u,{batch},{adj},{eligible},hook{j},{{'+','.join(map(str,raw(p,5)))+'}},',file=h)
    print('};',file=h)
    print('#define LOOKUP',kernels['lookup'],file=h)
print('batch,fast',dict(collections.Counter((b,f) for b,p,n,adj,f in plans)))
