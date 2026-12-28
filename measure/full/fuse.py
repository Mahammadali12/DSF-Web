"""Generate bounded single-entry fast paths from the exact emitted instruction arms.

No fixture names, profiles, or inferred targets. Every original page and
alternate entry remains available. A rejected body uses the ordinary router.
"""
import csv, re, sys, collections
from pathlib import Path
from iced_x86 import Decoder, FlowControl as F, Mnemonic as M
import pefile

out=Path(sys.argv[1])
wide=sys.argv[2:3]==['--pe'] and sys.argv[4:]==['fast']
limit=4096 if wide else 512
if sys.argv[2:3] in (['--raw'],['--pe']):
    if sys.argv[2]=='--pe':import flatpe as raw
    else:import raw
    base,data,marks,blocks=raw.read(sys.argv[3])
    sizes={pc:end-pc for pc,[(start,end)] in blocks.items() if end-pc<=limit}
    decoder=Decoder(32,data,ip=base)
    stats=collections.Counter()
else:
    a=Path('.bench/4a')
    pe=pefile.PE('Driver.exe',fast_load=True)
    section,=[s for s in pe.sections if s.Characteristics&0x20000000]
    base=pe.OPTIONAL_HEADER.ImageBase+section.VirtualAddress
    marks=(a/'map.bin').read_bytes()
    decoder=Decoder(32,section.get_data(),ip=base)
    stats=collections.Counter()
    def rows(name):
        with (a/(name+'.tsv')).open() as f:yield from csv.DictReader(f,delimiter='\t')
    sizes={int(r['entry'],16):int(r['reachableBytes']) for r in rows('functions')
           if int(r['reachableBytes'])<=512 and not int(r['indirectJumps'])}
    blocks=collections.defaultdict(list)
    for r in rows('blocks'):
        if ',' in r['owners'] or not r['owners']:continue
        root=int(r['owners'],16)
        if root in sizes:blocks[root].append((int(r['start'],16),int(r['endExclusive'],16)))
mode=None
if sys.argv[2:3]==['--pe'] and sys.argv[4:]:
    import fast
    mode,=sys.argv[4:]
    if mode not in fast.modes:raise ValueError(mode)
    ins={}
    for offset,n in enumerate(marks):
        if 0<n<=15:
            decoder.position=offset
            decoder.ip=base+offset
            i=decoder.decode()
            assert not i.is_invalid and i.len==n
            ins[i.ip]=i
    live=(out/'live.bin').read_bytes()
    allow_fp=not fast.observable(ins.values())
    print('PE mode',mode,'status elision allowed',allow_fp)
# Reconstitute the unparameterized C from the shared operation definitions.
ops={}
for f in out.glob('ops*.c'):
    for m in re.finditer(r'^void (op\d+)\([^)]*\)\{(.*?)\}(?=\nvoid op|\n\Z)',f.read_text(),re.S|re.M):
        ops[m[1]]=m[2]
assert len(ops)==sum(f.read_text().count('\nvoid op') for f in out.glob('ops*.c'))
opcall=re.compile(r'(op\d+)\(c([^)]*)\);')
def expand(m):
    values=m[2].split(',')
    return '{'+re.sub(r'\barg(\d+)\b',lambda v:values[int(v[1])],ops[m[1]])+'}'
# Combine repeated arithmetic only within a fall-through region. Preserve
# branch labels, every interior case, and the volatile read at each step.
series_ops={name for name,body in ops.items() if body.startswith(('FX_ROOT','FX_DIV'))}
def series(stmt,n):
    if stmt=='{FX_ROOT();}':return f'FX_SERIES(FX_RUN_ROOT,0,{n});'
    m=re.fullmatch(r'\{FX_DIV\(0,fx_unpack\(MR64\((.+)\),64\),([01])\);\}',stmt)
    if m:return f'FX_SERIES(FX_RUN_{"REV" if m[2]=="1" else "DIV"},{m[1]},{n});'

def combine(lines,router=False):
    def expr(s):
        if not router:return s
        if not s.startswith('case '):return ''
        match=opcall.fullmatch(s.split(':',1)[1])
        return expand(match) if match and match[1] in series_ops else ''
    j=0
    while j<len(lines):
        line=lines[j]
        stmt=expr(line)
        if not stmt.startswith(('{FX_DIV','{FX_ROOT')):
            j+=1
            continue
        end=j+1
        while end<min(j+64,len(lines)) and expr(lines[end])==stmt:
            end+=1
        n=end-j
        run=series(stmt,n) if n>=2 else None
        if run:
            if router:
                lines[j]=line.split(':',1)[0]+f':{run}goto fx_end{j};'
                lines[end-1]+=f' fx_end{j}:;'
            else:
                lines[j:end]=[run]+['']*(n-1)
            stats['grouped router' if router else 'grouped fused']+=n
        j=end
    return '\n'.join(lines)
regs='eax ebx ecx edx esp ebp esi edi cf pf af zf sf of'.split()
field=re.compile(r'\bc->('+'|'.join(regs)+r')\b')
save=''.join(f'c->{r}=_r_{r};' for r in regs)
reload='LR_FG;LR_FF;'
def localize(s):return field.sub(r'_r_\1',s)
# Label targets, fallthroughs and call continuations must all belong to this
# body. Unknown external jumps, faulting operations and opaque CPU helpers
# use the original fully synchronized page implementation.
class Fallback(Exception):pass
def require(cond,reason):
    if not cond:raise Fallback(reason)
# These operations cannot write integer registers or flags. In particular
# FNSTSW AX is not included. RET still writes ESP and EIP as usual.
fp_only={M.FLD,M.FST,M.FSTP,M.FLD1,M.FLDZ,M.FXCH,M.FSQRT,M.FDIV,M.FDIVR,M.FDIVP,M.FDIVRP}
def generate(root,arms):
    spans=blocks[root]
    require(spans and spans[0][0]==root and sum(b-a for a,b in spans)==sizes[root],'ownership')
    require(spans[-1][1]-root<=limit,'span')
    pcs=[]
    for low,high in spans:
        p=low
        while p<high:
            n=marks[p-base]
            assert 0<n<=15
            pcs.append(p)
            p+=n
        assert p==high
    internal=set(pcs)
    labels=set()
    lines=[]
    calls=returns=0
    pure_fp=bool(series_ops)
    for p in pcs:
        stmt=arms[p]
        decoder.position=p-base
        decoder.ip=p
        i=decoder.decode()
        assert i.len==marks[p-base]
        f=i.flow_control
        if f!=F.RETURN and i.mnemonic not in fp_only:pure_fp=False
        if wide and i.mnemonic==M.UD2:
            require(stmt.startswith('fault('),'unknown fault')
            lines.append((p,save+f'c->eip={p}u;'+stmt))
            continue
        if f not in (F.UNCONDITIONAL_BRANCH,F.RETURN):
            require(i.next_ip in internal,'external continuation')
        if f==F.RETURN:
            match=re.fullmatch(r'return popret\(t,(\d+)u,(\d+)\);',stmt)
            require(match,'special return')
            assert int(match[1])==p
            stmt=f't->source={p}u;POP32(c->eip);_r_esp+={match[2]}u;{save}return RETURNED;'
            returns+=1
        elif f in (F.UNCONDITIONAL_BRANCH,F.CONDITIONAL_BRANCH):
            dest=i.near_branch_target
            require(dest in internal,'external jump')
            suffix=f'return tail(t,{p}u,{dest}u);'
            require(stmt.endswith(suffix),'special jump')
            labels.add(dest)
            stmt=localize(stmt[:-len(suffix)])+f'goto L{dest};'
        elif f in (F.CALL,F.INDIRECT_CALL) and stmt.startswith('if(invoke('):
            # invoke evaluates the target before pushing. An unwind returns
            # immediately without writing the caller's stale locals.
            assert stmt.endswith('return UNWIND;')
            stmt=save+stmt+reload
            calls+=1
        else:
            require(f==F.NEXT or stmt.startswith('PUSH32('),'opaque')
            require(not stmt.startswith(('query_cpu(', 'wait_x87(', 'load_mxcsr(', 'store_mxcsr(')), 'control state')
            stmt=opcall.sub(expand,stmt)
            require('fault(' not in stmt and 'trap(' not in stmt and '__atomic' not in stmt,'fault/atomic')
            require(not re.search(r'\bc\b(?!->)|\bop\d+\(',stmt),'opaque CPU access')
            stmt=localize(stmt)
        lines.append((p,stmt))
    require(returns,'no return')
    stats['instructions']+=len(pcs)
    stats['calls']+=calls
    stats['returns']+=returns
    prefix=guard=''
    if mode=='fast':
        lines=fast.predicates(lines,labels,live,base,ins,stats)
    if mode and allow_fp and (not calls or wide) and fast.eligible(ins,pcs):
        try:prefix,guard=fast.versions(root,lines,labels,ins,mode,save,stats)
        except fast.Strict:stats['strict fallback']+=1
    # Leaf XMM state, including high lanes and NaN bits, stays in typed
    # locals. No locals cross a call or a fault. Guest pointers may alias
    # each other, but the thread-owned context is separate from guest RAM.
    if mode:
        lines=[(p,fast.count_fp(ins[p],False)+s) for p,s in lines]
    body=combine([(f'L{p}:;' if p in labels else '')+s for p,s in lines])
    # Avoid spilling unchanged GPRs across the cold x87 helpers.
    if pure_fp:body=body.replace(save,'c->esp=_r_esp;')
    init=''
    if not calls:
        xmm=sorted(set(re.findall(r'c->xmm\[([0-7])\]',body)))
        for j in xmm:
            field=f'c->xmm[{j}]'
            init+=f'__typeof__({field}) x{j}={field};'
            body=body.replace(field,f'x{j}')
        flush=''.join(f'c->xmm[{j}]=x{j};' for j in xmm)
        body=body.replace('return RETURNED;',flush+'return RETURNED;')
        stats['xmm locals']+=len(xmm)
    if sys.argv[2:3]==['--pe']:
        init=f'\n#ifdef TRACE_ENTRY\nTRACE_ENTRY(t,{root}u);\n#endif\n'+init
    qual='' if calls else 'restrict '
    return prefix+f'static inline int body{root}(Thread*{qual}t){{CPU*c=&t->cpu;LR_ENTER;{init}\n'+guard+body+'\n}'

# Bind a direct CALL to an eligible leaf in the same translation unit.
# Keep invoke for indirect calls, redirects and all other destinations.
# Use the original push, checked continuation and immediate unwind exit.
direct=re.compile(r'invoke\(t,(\d+)u,(\d+)u,(\d+)u\)')
def bind(match):
    src,dst,resume=map(int,match.groups())
    if dst not in leaves:return match[0]
    bound.add(dst)
    stats['direct leaf calls']+=1
    return f'enter{dst}(t,{src}u,{resume}u)'
def entry(dst):
    page=(dst-base)//256
    return f"""int page{page}(Thread*);
static inline int enter{dst}(Thread*t,U src,U resume){{
    if(regions[{page}]!=page{page})return invoke(t,src,{dst}u,resume);
    CPU*c=&t->cpu;
    PUSH32(resume);
    t->source=src;c->eip={dst}u;
    int rc=body{dst}(t);
    if(rc==UNWIND)return UNWIND;
    if(rc!=RETURNED || c->eip!=resume)fault(t->source,c->eip,WRONG_RETURN);
    return 0;
}}"""
def getarms(text):
    arms={}
    for line in text.splitlines():
        if line.startswith('int page'):
            addr=base+256*int(line[8:line.index('(')])
        elif line.startswith('case '):
            pos,stmt=line[5:].split(':',1)
            arms[addr+int(pos)]=stmt
    return arms
records=(out/'fused.tsv').open('w')
print('entry\tbytes\tunit',file=records)
files=sorted(out.glob('code*.c'))
byunit=collections.defaultdict(list)
for root in sorted(sizes):byunit[(root-base)//25600].append(root)
all_bodies=set()
for unit,path in enumerate(files):
    text=path.read_text()
    arms=getarms(text)
    if unit+1<len(files):arms.update(getarms(files[unit+1].read_text()))
    guards=collections.defaultdict(list)
    bodies={}
    for root in byunit[unit]:
        try:body=generate(root,arms)
        except Fallback as e:
            stats[str(e)]+=1
            continue
        bodies[root]=body
        guards[(root-base)//256].append(f'if(c->eip=={root}u)return body{root}(t);')
        print(f'{root:08x}',sizes[root],path.name,sep='\t',file=records)
    if wide:
        # Emit a uniform, separately addressable C entry for each body.
        # Bind static calls in a second pass after all units are known.
        all_bodies.update(bodies)
    leaves={r for r,b in bodies.items() if 'invoke(' not in b}
    bound=set()
    callers=[b if wide else direct.sub(bind,b) for r,b in bodies.items() if r not in leaves]
    if mode:
        # Count every executed router instruction as strict. No increments
        # on an unselected switch arm or in its unused optimized sibling.
        tagged=[]
        for line in text.splitlines():
            if line.startswith('int page'):
                pagebase=base+256*int(line[8:line.index('(')])
            if line.startswith('case '):
                pos,stmt=line[5:].split(':',1)
                line='case '+pos+':'+fast.count_fp(ins[pagebase+int(pos)],False)+stmt
            tagged.append(line)
        text='\n'.join(tagged)+'\n'
    if series_ops:
        text=combine(text.split('\n'),True)
    # Keep the large alternate-entry switches out of the hot entry function.
    def add_guards(m):
        page=int(m[1])
        if page not in guards:return m[0]
        return (f'static int slow{page}(Thread*);\n'+m[0]+''.join(guards[page])+
                f'return slow{page}(t);}}\nstatic __attribute__((noinline)) int slow{page}(Thread*t){{CPU*c=&t->cpu;')
    text=re.sub(r'int page(\d+)\(Thread\*t\)\{(?:require_pe_tls\(t\);)?CPU\*c=&t->cpu;',add_guards,text)
    # Match parity8 with a single population-count operation on Wasm.
    loc=['#undef RG_','#define RG_(x) _r_##x']
    ctx=['#undef RG_','#define RG_(x) c->x']
    intro='\n'.join(['#define parity8(v) (!__builtin_parity((uint8_t)(v)))',
        *loc,*(bodies[r] for r in sorted(leaves)),*ctx,
        *(entry(r) for r in sorted(bound)),*loc,*callers,*ctx])
    path.write_text(text.replace('#include "runtime.h"','#include "runtime.h"\n'+intro,1))
    stats['entries']+=len(bodies)
records.close()
if wide:
    sites=set()
    def bind_body(m):
        pc,dst,ret=map(int,m.groups())
        if dst not in all_bodies:return m[0]
        sites.add(pc)
        return f'enter{dst}(t,{pc}u,{ret}u)'
    # On the same guarded CW with no live slots, leaf locals can use the
    # caller's register variables. Retain the emulated push, checked RET,
    # region override and the complete slow call on a redirected page.
    straight_call=re.compile(re.escape(save)+
        r'if\(invoke\(t,(\d+)u,(\d+)u,(\d+)u\)\)return UNWIND;'+re.escape(reload)+
        r'if\(c->top \|\| t->x87_busy \|\| c->fcw!=(\d+)u\)return tail\(t,\1u,\3u\);')
    def inline_leaf(m):
        pc,dst,resume,cw=map(int,m.groups())
        if (dst,cw) not in fast.straight:return m[0]
        stats['inline leaf clones']+=1
        page=(dst-base)//256
        return (f'{{extern int page{page}(Thread*);if(regions[{page}]==page{page}){{'
                f'PUSH32({resume}u);t->source={pc}u;c->eip={dst}u;'
                +fast.straight[dst,cw]+
                f'if(c->eip!={resume}u){{{save}fault(t->source,c->eip,WRONG_RETURN);}}'
                +'}else{'+m[0]+'}}')
    for unit,path in enumerate(files):
        text=direct.sub(bind_body,straight_call.sub(inline_leaf,path.read_text()))
        used={int(x) for x in re.findall(r'enter(\d+)\(t,',text)}
        declarations=''.join(f'int enter{x}(Thread*,U,U);\n' for x in sorted(used))
        text=text.replace('#include "runtime.h"','#include "runtime.h"\n'+declarations,1)
        for dst in sorted(set(byunit[unit])&all_bodies):
            wrapper=entry(dst).replace('static inline int enter','int enter')
            wrapper=wrapper.replace('    if(rc==UNWIND)',"""    while(rc==NEXT){
        U page=(c->eip-first)>>8;
        if(page>=count || !regions[page])fault(t->source,c->eip,HOLE);
        rc=regions[page](t);
    }
    if(rc==UNWIND)""")
            text+='\n'+wrapper+'\n'
        path.write_text(text)
    stats['direct call sites']=len(sites)
print('fused',dict(stats))
