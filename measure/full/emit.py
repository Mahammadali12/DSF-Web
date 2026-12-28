"""Static x86 -> C. Each native operation has a statically bound helper.
Share identical expressions across sites by parameterizing large constants."""
import collections,hashlib,re,sys
from pathlib import Path
import lift,pefile,liveness,x87
from iced_x86 import Decoder, FlowControl as F

out=Path(sys.argv[1])
sample=out.name.startswith('sample')
out.mkdir(parents=True,exist_ok=True)
standalone=sys.argv[2:3] in (['--raw'],['--pe'])
baseline_x87=sys.argv[2:3]==['--raw'] and sys.argv[4:]==['--mit-x87']
tls_required=False
if standalone:
    if sys.argv[2]=='--pe':
        import flatpe as raw, json, pelayout
        image=pefile.PE(sys.argv[3])
        if not image.OPTIONAL_HEADER.DATA_DIRECTORY[0].Size:
            plan=pelayout.layout(image)
            tls_required=bool(plan['tls'])
            if tls_required or plan['highlow']:
                print('preferred-base loader requirements',plan,flush=True)
                (out/'loader.json').write_text(json.dumps(plan,indent=2)+'\n')
    else:import raw
    if sys.argv[2]=='--pe' and not image.OPTIONAL_HEADER.DATA_DIRECTORY[0].Size:
        from blindpe import discover
        (lo,data,marks,spans),why=discover(image)
        (out/'predictions.json').write_text(json.dumps({
            'sha256':hashlib.sha256(Path(sys.argv[3]).read_bytes()).hexdigest(),
            'code_bytes':len(data),'routed_bytes':sum(marks),
            'functions':{hex(p):sorted(why[p]) for p in spans}},indent=2)+'\n')
    else:
        lo,data,marks,_=raw.read(sys.argv[3])
    L=lift.RawLifter(data,lo,comments=False)
else:
    a=Path('.bench/4a')
    exe=Path('Driver.exe')
    assert hashlib.sha256(exe.read_bytes()).hexdigest() in (a/'scan.log').read_text()
    L=lift.Lifter(str(exe))
    lift.split_operand=lambda v,*args,**kw:f'0x{v&0xffffffff:x}u'
    lo=L.TVA
    marks=(a/'map.bin').read_bytes()
    assert len(marks)==L.TSZ and not lo%256
    data=L.TDATA
assert lift.F_ALL==liveness.ALL
live=liveness.analyze(data,marks,lo)
(out/"live.bin").write_bytes(live)
traps=(out/'traps.tsv').open('w')
print('pc\tbytes\tassembly\treason',file=traps)
stats=collections.Counter()
pages={}
templates={}
cache={}
large=re.compile(r'\b0x[0-9a-fA-F]{3,8}u\b')
def operation(code):
    params=[]
    def param(m):
        params.append(m[0])
        return 'arg'+str(len(params))
    body=large.sub(param,code)
    if body not in templates:templates[body]=(len(templates),len(params))
    op,n=templates[body]
    assert n==len(params)
    return op,f'op{op}(c'+''.join(','+v for v in params)+');'
def atomic(i):
    m=i.mnemonic.removeprefix('lock ')
    o=i.operands
    if m=='cmpxchg8b' and o[0].type==lift.X86_OP_MEM:
        return f"typedef uint64_t Aligned __attribute__((aligned(8))); Aligned *ptr=(Aligned*)(g_mem+{L.ea(o[0].mem)});if((unsigned)ptr&7)fault(c->eip,(unsigned)ptr,UNSUPPORTED);" + """
        uint64_t old=((uint64_t)c->edx<<32)|c->eax;
        uint64_t v=((uint64_t)c->ecx<<32)|c->ebx;
        c->zf=__atomic_compare_exchange_n(ptr,&old,v,0,5,5);
        if(!c->zf){c->eax=old;c->edx=old>>32;}"""
    if o[0].type!=lift.X86_OP_MEM or o[0].size!=4:raise lift.Unsupported(m)
    addr=L.ea(o[0].mem)
    pre=f'uint32_t *ptr=(uint32_t*)(g_mem+{addr});if((unsigned)ptr&3)fault(c->eip,(unsigned)ptr,UNSUPPORTED);'
    value=L.rd(o[1]) if len(o)>1 else '1'
    v=f'uint32_t v={value};'
    if m=='xchg':
        return pre+v+'uint32_t old=__atomic_exchange_n(ptr,v,5);'+L.wr(o[1],'old')
    if m=='cmpxchg':
        return pre+v+'''uint32_t acc=c->eax, old=acc;
        __atomic_compare_exchange_n(ptr,&old,v,0,5,5);
        uint32_t r=acc-old;FLAGS_SUB_M(acc,old,r,32,63);c->eax=old;'''
    if m in ('add','xadd','sub','inc','dec'):
        op='sub' if m in ('sub','dec') else 'add'
        sign='-' if op=='sub' else '+'
        s=pre+v+f'uint32_t cf=c->cf,old=__atomic_fetch_{op}(ptr,v,5),r=old{sign}v;FLAGS_{op.upper()}_M(old,v,r,32,63);'
        if m=='xadd':s+=L.wr(o[1],'old')
        if m in ('inc','dec'):s+='c->cf=cf;'
        return s
    if m in ('or','and','xor'):
        sign={'or':'|','and':'&','xor':'^'}[m]
        return pre+v+f'uint32_t r=__atomic_fetch_{m}(ptr,v,5){sign}v; FLAGS_LOG_M(r,32,63);'
    raise lift.Unsupported(m)
def translate(pc,raw):
    i=next(L.md.disasm(raw,pc),None)
    if i is None or i.size!=len(raw):raise lift.Unsupported('decoder mismatch')
    m=i.mnemonic
    if m in ('nop','pause','fnop') or m.startswith('prefetch'):return None,';',False
    fp=x87.lower(L,i) if m.startswith('f') and not baseline_x87 else None
    if fp is not None:code=fp
    elif standalone and not baseline_x87 and m in (
        'f2xm1','fscale','fpatan','fyl2x','fyl2xp1','fprem','fprem1','fsin',
        'fcos','fsincos','fptan','frndint','fldpi','fldl2e','fldl2t','fldlg2','fldln2'):
        raise lift.Unsupported('no exact extended-precision lowering for '+m)
    elif m.startswith('lock ') or (m=='xchg' and any(x.type==lift.X86_OP_MEM for x in i.operands)):
        code=atomic(i)
    elif m=='movmskps':
        src=i.operands[1].reg-lift.X86_REG_XMM0
        code=L.wr(i.operands[0],'|'.join(f'((c->xmm[{src}].u32[{j}]>>31)<<{j})' for j in range(4)))
    elif m=='paddq':
        x,y=i.operands
        mm=x.size==8
        def lane(o,j):
            if o.type==lift.X86_OP_MEM:return 'MR64'+L.ea(o.mem,8*j)
            if mm:return f'c->mm[{o.reg-lift.X86_REG_MM0}]'
            return f'c->xmm[{o.reg-lift.X86_REG_XMM0}].u64[{j}]'
        code=''.join(f'{lane(x,j)}+={lane(y,j)};' for j in range(x.size//8))
    elif m in ('unpcklpd','psubq'):
        x,y=i.operands
        if x.type!=lift.X86_OP_REG or y.type!=lift.X86_OP_REG or x.size!=16 or y.size!=16:
            raise lift.Unsupported(m)
        dst=x.reg-lift.X86_REG_XMM0
        src=y.reg-lift.X86_REG_XMM0
        if m=='unpcklpd':code=f'c->xmm[{dst}].u64[1]=c->xmm[{src}].u64[0];'
        else:code=''.join(f'c->xmm[{dst}].u64[{j}]-=c->xmm[{src}].u64[{j}];' for j in range(2))
    elif m=='unpckhpd':
        x,y=i.operands
        dst=x.reg-lift.X86_REG_XMM0
        src=('MR64'+L.ea(y.mem,8)) if y.type==lift.X86_OP_MEM else f'c->xmm[{y.reg-lift.X86_REG_XMM0}].u64[1]'
        code=f'c->xmm[{dst}].u64[0]=c->xmm[{dst}].u64[1];c->xmm[{dst}].u64[1]={src};'
    elif m in ('sfence','lfence','mfence'):code='__atomic_thread_fence(5);'
    elif m in ('stmxcsr','ldmxcsr','cpuid','rdtsc','ffreep','wait','fwait','emms','femms'):
        raise lift.Unsupported(m)
    elif m in ('jmp','call'):
        return None,L.rd(i.operands[0]),True
    elif m.startswith('j') or m.startswith('loop'):
        cond={'jecxz':'!c->ecx','jcxz':'!(uint16_t)c->ecx','loop':'--c->ecx',
              'loope':'--c->ecx && c->zf','loopne':'--c->ecx && !c->zf'}.get(m)
        if not cond:cond=lift.CC[m[1:]]
        return None,cond,True
    else:
        code=' '.join(L.insn(i,set()))
        if not re.sub(r'/\*.*?\*/','',code).strip() or 'skipped' in code or 'no effect' in code:
            raise lift.Unsupported(m)
    if not baseline_x87 and m.startswith('f') and fp is None and m not in (
            'fnop','fldcw','fnstcw','fstcw','fwait','wait'):
        code='FX_CANCEL();'+code
    return *operation(code),False
def decl(idx,n):
    return f'void op{idx}(CPU*c'+''.join(f',unsigned arg{k+1}' for k in range(n))+')'
dec=Decoder(32,data,ip=lo)
def emit(p,n,used):
    raw=data[p:p+n];pc=lo+p;nextpc=pc+n
    dec.position=p;dec.ip=pc
    i=dec.decode();f=i.flow_control
    assert i.len==n and not i.is_invalid
    if raw==b'\xf3\xc3':return f'return popret(t,{pc}u,0);',True
    if raw==b'\xcc':return f'fault({pc}u,{pc}u,GUEST_BREAKPOINT);',True
    if raw==b'\x0f\xa2':return f'query_cpu(t,{pc}u);',False
    if raw==b'\xdb\xe2':return 'c->fsw&=0x7f00u;',False
    if raw==b'\x9b':return f'wait_x87(t,{pc}u);',False
    if i.mnemonic in (liveness.M.LDMXCSR,liveness.M.STMXCSR):
        ins=next(L.md.disasm(raw,pc))
        ea=L.ea(ins.operands[0].mem)
        if i.mnemonic==liveness.M.LDMXCSR:return f'load_mxcsr(t,{pc}u,{ea});',False
        return f'store_mxcsr(t,{ea});',False
    if f==F.RETURN and raw[0] in (194,195):
        return f'return popret(t,{pc}u,{int.from_bytes(raw[1:],"little")});',True
    if f in (F.UNCONDITIONAL_BRANCH,F.CALL) and i.near_branch_target:
        target=i.near_branch_target
        if f==F.UNCONDITIONAL_BRANCH:return f'return tail(t,{pc}u,{target}u);',True
        if target==nextpc:return f'PUSH32({nextpc}u);',False
        return f'if(invoke(t,{pc}u,{target}u,{nextpc}u))return UNWIND;',False
    try:
        # The same bytes can require different flags at different PCs.
        key=(raw,live[p])
        if key not in cache:
            L.cur_fmask=live[p]
            cache[key]=translate(pc,raw)
        op,code,control=cache[key]
        if control:
            if f==F.INDIRECT_CALL:
                stats['indirect calls']+=1
                return f'if(invoke(t,{pc}u,{code},{nextpc}u))return UNWIND;',False
            if f==F.INDIRECT_BRANCH:
                stats['indirect jumps']+=1
                return f'return tail(t,{pc}u,{code});',True
            if f==F.CONDITIONAL_BRANCH:
                return f'if({code})return tail(t,{pc}u,{i.near_branch_target}u);',False
            raise lift.Unsupported('control transfer')
        if f!=F.NEXT:raise lift.Unsupported('unhandled control')
        if op is not None:used.add(op)
        if i.has_lock_prefix or i.mnemonic in (liveness.M.XCHG,liveness.M.CMPXCHG8B):code=f"c->eip={pc}u;"+code
        return code,False
    except (lift.Unsupported,KeyError,IndexError,ValueError,AssertionError) as e:
        print(f'{pc:08x}',raw.hex(),str(i),str(e),file=traps,sep='\t')
        stats['explicit traps']+=1
        return f'fault({pc}u,{pc}u,UNSUPPORTED);',True
allpages=range((len(marks)+255)//256)
# Systematic 1-in-10 sampling spans all code, including low and high RVAs.
chosen=list(allpages)[::10] if sample else list(allpages)
for shard in range(0,len(chosen),100):
    lines=[];used=set()
    for page in chosen[shard:shard+100]:
        s=page*256
        offsets=[q for q,sz in enumerate(marks[s:s+256]) if 0<sz<=15]
        if not offsets:continue
        name=f'page{page}'
        pages[page]=name
        lines.append(f'int {name}(Thread*t){{CPU*c=&t->cpu;switch(c->eip&255u){{')
        for k,q in enumerate(offsets):
            p=s+q;n=marks[p]
            stmt,terminal=emit(p,n,used)
            stats['instructions']+=1;stats['guest bytes']+=n
            lines.append(f'case {q}:{stmt}')
            if not terminal and (k+1==len(offsets) or offsets[k+1]!=q+n):
                lines.append(f'return tail(t,{lo+p}u,{lo+p+n}u);')
        lines.append('default:fault(t->source,c->eip,HOLE);}}')
    arities=dict(templates.values())
    with (out/f'code{shard//100:04}.c').open('w') as file:
        print('#include "runtime.h"',file=file)
        if tls_required:
            # Require a loader binding on every possible entrance, including
            # callbacks on secondary threads. Missing bindings fail at link.
            print('void require_pe_tls(Thread*);',file=file)
            lines=[s.replace('CPU*c=&t->cpu;', 'require_pe_tls(t);CPU*c=&t->cpu;')
                   if s.startswith('int page') else s for s in lines]
        for idx in sorted(used):print(decl(idx,arities[idx])+';',file=file)
        print(*lines,sep='\n',file=file)
    if shard%2000==0:print('shard',shard//100,stats,flush=True)
for body,(idx,n) in templates.items():
    if idx%500==0:
        if idx:file.close()
        file=(out/f'ops{idx//500:04}.c').open('w')
        print('#include "runtime.h"',file=file)
    print(decl(idx,n)+'{'+body+'}',file=file)
file.close()
with (out/'table.c').open('w') as file:
    if not baseline_x87:print('#define X87_IMPLEMENTATION',file=file)
    print('#include "runtime.h"',file=file)
    for name in pages.values():print(f'int {name}(Thread*);',file=file)
    print(f'unsigned first={lo}u, count={len(allpages)}u;\nEntry regions[{len(allpages)}]={{',file=file)
    for page,name in pages.items():print(f'[{page}]={name},',file=file)
    print('};',file=file)
if not sample and not standalone:
    assert stats['instructions']==sum(0<n<=15 for n in marks)
    for key in ('indirect jumps','indirect calls'):
        assert stats[key]==sum(1 for _ in open(a/(key.replace(' ','_')+'.tsv')))-1
print('TOTAL',dict(stats),'regions',len(pages),'helpers',len(templates),'sources',len(list(out.glob('*.c'))))
