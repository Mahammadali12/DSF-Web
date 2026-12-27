"""Generate bounded single-entry fast paths from the exact emitted instruction arms.

No fixture names, profiles, or inferred targets. Every original page and
alternate entry remains available. A rejected body uses the ordinary router.
"""
import csv, re, sys, collections
from pathlib import Path
from iced_x86 import Decoder, FlowControl as F
import pefile

out=Path(sys.argv[1])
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
def generate(root,arms):
    spans=blocks[root]
    require(spans and spans[0][0]==root and sum(b-a for a,b in spans)==sizes[root],'ownership')
    require(spans[-1][1]-root<=512,'span')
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
    for p in pcs:
        stmt=arms[p]
        decoder.position=p-base
        decoder.ip=p
        i=decoder.decode()
        assert i.len==marks[p-base]
        f=i.flow_control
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
            stmt=opcall.sub(expand,stmt)
            require('fault(' not in stmt and 'trap(' not in stmt and '__atomic' not in stmt,'fault/atomic')
            require(not re.search(r'\bc\b(?!->)|\bop\d+\(',stmt),'opaque CPU access')
            stmt=localize(stmt)
        lines.append((p,stmt))
    require(returns,'no return')
    stats['instructions']+=len(pcs)
    stats['calls']+=calls
    stats['returns']+=returns
    return '\n'.join([f'static inline int body{root}(Thread*t){{CPU*c=&t->cpu;LR_ENTER;']+
                     [(f'L{p}:;' if p in labels else '')+s for p,s in lines]+['}'])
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
for unit,path in enumerate(files):
    text=path.read_text()
    arms=getarms(text)
    if unit+1<len(files):arms.update(getarms(files[unit+1].read_text()))
    guards=collections.defaultdict(list)
    bodies=[]
    for root in byunit[unit]:
        try:body=generate(root,arms)
        except Fallback as e:
            stats[str(e)]+=1
            continue
        bodies.append(body)
        guards[(root-base)//256].append(f'if(c->eip=={root}u)return body{root}(t);')
        print(f'{root:08x}',sizes[root],path.name,sep='\t',file=records)
    def add_guards(m):
        return m[0]+''.join(guards[int(m[1])])
    text=re.sub(r'int page(\d+)\(Thread\*t\)\{CPU\*c=&t->cpu;',add_guards,text)
    intro='\n'.join(['#undef RG_','#define RG_(x) _r_##x',*bodies,'#undef RG_','#define RG_(x) c->x'])
    path.write_text(text.replace('#include "runtime.h"','#include "runtime.h"\n'+intro,1))
    stats['entries']+=len(bodies)
records.close()
print('fused',dict(stats))
