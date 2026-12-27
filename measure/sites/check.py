"""Reconcile the original site list with the new image and exercise the emitted arms."""
from pathlib import Path
import collections,csv,struct,re,sys,subprocess as sp,shlex
import pefile
from iced_x86 import Decoder,Register
d=Path('.bench/4b/sites')
work=Path('.bench/sites')
def rows(path):return {int(row['pc'],16):row for row in csv.DictReader(path.open(),delimiter='\t')}
sites=rows(work/'sites.tsv')
before=rows(d.parent/'r2/traps.tsv')
after=rows(d/'traps.tsv')
assert set(before)==set(sites) and set(after)<set(before)
pe=pefile.PE('Driver.exe',fast_load=True)
sec,=[s for s in pe.sections if s.Characteristics&0x20000000]
base=pe.OPTIONAL_HEADER.ImageBase+sec.VirtualAddress
code={}
for unit in {((pc-base)//25600) for pc in sites}:
    for line in (d/f'code{unit:04}.c').open():
        if line.startswith('int page'):page=base+int(line[8:line.index('(')])*256
        if not line.startswith('case '):continue
        q,stmt=line.strip()[5:].split(':',1)
        pc=page+int(q)
        if pc in sites:code[pc]=stmt
assert set(code)==set(sites)
counts=collections.Counter()
functions=set()
test=[]
negative=[]
for pc,row in sites.items():
    kind=before[pc]['reason']
    stmt=code[pc]
    if pc in after:
        assert row['observed']=='no' and stmt==f'fault({pc}u,{pc}u,UNSUPPORTED);'
        status='unsupported'
    elif kind=='int3':
        assert stmt==f'fault({pc}u,{pc}u,GUEST_BREAKPOINT);'
        negative.append((pc,stmt,6))
        status='guest-breakpoint'
    else:
        status='lowered'
        assert 'UNSUPPORTED' not in stmt
        raw=bytes.fromhex(before[pc]['bytes'])
        ins=Decoder(32,raw,ip=pc).decode()
        if kind=='cpuid':
            assert 'query_cpu' in stmt
            test.append('for(U j=0;j<sizeof(expected)/sizeof(*expected);j++){const U*v=expected[j];c->eax=v[0];'+stmt+
                        'CHECK(c->eax==v[1]&&c->ebx==v[2]&&c->ecx==v[3]&&c->edx==v[4]);}')
        elif kind=='repz ret':
            assert stmt==f'return popret(t,{pc}u,0);'
            test.append('c->esp=sp;MR32(sp)=123;CHECK('+stmt[7:-1]+'==RETURNED&&c->esp==sp+4&&c->eip==123);')
        elif kind=='fnclex':
            test.append('c->fsw=65535;'+stmt+'CHECK(c->fsw==0x7f00);')
        elif kind=='wait':
            test.append('c->fsw=1;c->fcw=0x37f;'+stmt+'CHECK(c->fsw==1);')
            if not any(x[2]==8 for x in negative):negative.append((pc,'c->fsw=1;c->fcw=0;'+stmt,8))
        elif kind in ('ldmxcsr','stmxcsr'):
            assert ins.memory_base in (Register.ESP,Register.EBP) and not ins.memory_index
            addr=f"(sp+{ins.memory_displacement&0xffffffff}u)"
            init='c->esp=c->ebp=sp;'
            if kind=='stmxcsr':
                test.append(init+'t->mxcsr_delta=0;'+stmt+f'CHECK(MR32({addr})==0x1f80u);')
            else:
                test.append(init+f'MR32({addr})=0x9fa0u;'+stmt+'CHECK(t->mxcsr_delta==(0x9fa0u^0x1f80u));')
                if not any(x[2]==7 for x in negative):negative.append((pc,init+f'MR32({addr})=0xffffffffu;'+stmt,7))
        elif kind in ('psubq','unpcklpd'):
            m=re.fullmatch(r'(op\d+)\(c\);',stmt)
            assert m
            functions.add(m[1])
            x,y=[f'c->xmm[{r-Register.XMM0}].u64' for r in (ins.op0_register,ins.op1_register)]
            init=f'{x}[0]=1;{x}[1]=9;{y}[0]=3;{y}[1]=4;'
            result=f'{x}[0]==(uint64_t)-2&&{x}[1]==5' if kind=='psubq' else f'{x}[0]=={3 if x==y else 1}&&{x}[1]==3'
            test.append(init+stmt+f'CHECK({result});')
        else:raise AssertionError(kind)
    row['lowering']=status
    counts[row['status'],status]+=1
with (work/'inventory.tsv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=list(next(iter(sites.values()))),delimiter='\t',lineterminator='\n')
    w.writeheader()
    w.writerows(sites.values())
print('evidence and disposition',dict(counts))
print('instruction checks',len(test),'negative checks',[(hex(pc),why) for pc,stmt,why in negative])
# The copied statements below come directly from generated page cases.
# The binaries retain the full set of helpers, with no hand-coded lifting.
h=work/'verify.c'
with h.open('w') as f:
    print('#include "runtime.h"\nstatic const U expected[][5]={\n#include "cpu_profile.h"\n};',file=f)
    for name in sorted(functions):print(f'void {name}(CPU*);',file=f)
    print('int verify(int n){Thread th={0},*t=&th;CPU*c=&t->cpu;U stack[64],sp=(U)(stack+32);',file=f)
    print('#define CHECK(ok) do{if(!(ok))fault(__LINE__,0,TEST_FAILURE);}while(0)',file=f)
    for i,(_,stmt,_) in enumerate(negative,1):print(f'if(n=={i}){{{stmt}return 0;}}',file=f)
    print(*test,sep='\n',file=f)
    print(f'return {len(test)};}}',file=f)
    print('#ifndef __wasm__\nint __wrap_main(int argc,char**argv){return verify(argc==1?0:argv[1][0]-48)!='+str(len(test))+';}\n#endif',file=f)
(work/'expected.txt').write_text(' '.join([str(len(test))]+[str(why) for _,_,why in negative]))
if 'build' not in sys.argv:sys.exit()
for arch in ('native','wasm'):
    path=d/arch
    cc=shlex.split((path/'runtime.log').read_text().splitlines()[0])
    obj=work/(arch+'.o')
    sp.run(cc[:cc.index('-c')]+['-c',str(h),'-o',str(obj)],check=True)
    link=shlex.split((path/'link.log').read_text().splitlines()[0])
    extra='-Wl,--wrap=main' if arch=='native' else '--export=verify'
    sp.run(link[:-2]+[str(obj),extra,'-o',str(work/arch)],check=True)
