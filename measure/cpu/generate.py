"""Select sampled entries by instruction shape, check direct call closure and generate local shards."""
from select_hot import *
import pefile
out=Path('.bench/stage2')
ranked=rank()
def pick(test):
    for score,a,n,fp,sse,nc,_ in ranked:
        b=list(body(a).values())
        if test(collections.Counter(i.mnemonic for i in b),b,nc):
            return a
    raise ValueError('no match')
root=pick(lambda m,b,c:not c and m['fsqrt']==4 and m['fstp']==4)
vector=pick(lambda m,b,c:not c and m['mulss']==16 and m['addss']==12 and b[-1].op_str=='8')
matrix=pick(lambda m,b,c:c==4 and all(i.op_str==hex(vector) for i in b if i.mnemonic=='call'))
mask=pick(lambda m,b,c:not c and m['not']==4 and m['and']==8 and m['or']==4 and len(b)<60)
lookup=pick(lambda m,b,c:not c and len(b)<40 and m['ret']==2 and any(i.op_str.endswith(', 0x7fff') for i in b))
scatter=pick(lambda m,b,c:not c and m['movdqu']==3 and m['movzx']==3 and b[-1].op_str=='4')
entries=dict(root=root,vector=vector,matrix=matrix,mask=mask,lookup=lookup,scatter=scatter)
pe=pefile.PE('Driver.exe',fast_load=True)
sec,=[s for s in pe.sections if s.Name.rstrip(b'\0')==b'.text']
assert L.TVA==base+sec.VirtualAddress
fixture=(base+size+65535)&~65535
(out/'link').write_text(f'CODE={L.TVA}\nDATA={fixture}\nGLOBAL={fixture+2**20}\n')
(out/'machine.S').write_text(f'.section .guest,"ax",@progbits\n.incbin "Driver.exe",{sec.PointerToRawData},{sec.SizeOfRawData}\n.section .note.GNU-stack,"",@progbits\n')
header=['#include "cpu.h"',f'#define DATA {fixture}u',f'#define CASES {len(entries)}']
report={}
for k,(name,a) in enumerate(entries.items()):
    b=body(a)
    # Require a real preceding direct call instruction and closed CFG.
    assert any(next(L.md.disasm(L.TDATA[p-L.TVA:p-L.TVA+5],p)).op_str==hex(a) for p in calls[a])
    code,targets=L.lift(a)
    assert set(targets)<=set(entries.values())
    assert all(bb and bb[-1].mnemonic.startswith(('j','ret')) for bb in L.last_blocks.values())
    assert 'dispatch_indirect' not in code and 'UNIMPL' not in code
    print(name,hex(a),'calls',list(map(hex,targets)))
    dump(a)
    header.extend([f'#define ID_{name} {k}',f'#define PC_{name} {a}u',f'#define FN_{name} sub_{a:08x}',f'void sub_{a:08x}(CPU*);'])
    (out/(name+'.c')).write_text('#include "entries.h"\n'+code)
    report[name]=dict(ip=f'{a:08x}',samples=sum(hits[x] for x in b),
        present=sum(samples[next(e.tid for e in events if e.op==2)][x] for x in b))
# Derive scatter object member offsets from decoded indexed loads.
fields=[i.operands[1].mem.disp for i in body(scatter).values() if i.mnemonic=='mov' and
        i.operands[1].type==lift.X86_OP_MEM and i.operands[1].mem.scale==4]
assert len(fields)==5 and len(set(fields[1:]))==1
header.extend([f'#define BUCKETS {fields[0]}',f'#define DEST {fields[1]}'])
(out/'entries.h').write_text('\n'.join(header)+'\n')
(out/'scores.json').write_text(json.dumps(report))
print(report)
