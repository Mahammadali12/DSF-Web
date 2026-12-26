"""Diagnostic variants from the existing image. Never used by the image generator."""
import json, re, csv, subprocess as sp, shlex, pefile, sys, collections
from pathlib import Path

full=Path('.bench/4b/opt1')
d=Path('.bench/4b2')
d.mkdir(exist_ok=True)
pe=pefile.PE('Driver.exe',fast_load=True)
sec,=[s for s in pe.sections if s.Characteristics&0x20000000]
base=sec.VirtualAddress+pe.OPTIONAL_HEADER.ImageBase
scores=json.loads((full/'bench/scores.json').read_text())
names=sys.argv[1:]
cases={int(scores[k]['ip'],16):k for k in names}
marks=Path('.bench/4a/map.bin').read_bytes()
pages={}
ops={}
for f in full.glob('ops*.c'):
    for match in re.finditer(r'^void (op\d+)\(([^)]*)\)\{(.*?)\}(?=\nvoid op|\n\Z)',f.read_text(),re.S|re.M):
        ops[match[1]]=(match[0].split('{')[0]+';',match[3])
opcall=re.compile(r'(op\d+)\(c([^)]*)\);')
mem=re.compile(r'MR[F0-9]|PUSH32|POP32')
def expand(m,mode):
    stmt=ops[m[1]][1]
    if mode==1 and not mem.search(stmt):return m[0]
    values=m[2].split(',')
    return '{'+re.sub(r'\barg(\d+)\b',lambda v:values[int(v[1])],stmt)+'}'
def page(i):
    if i not in pages:
        f=full/f'code{i//100:04}.c'
        text=re.search(rf'int page{i}\(.*?\ndefault:[^\n]+',f.read_text(),re.S)[0]
        pages[i]=text
    return pages[i]
pcsets={k:[] for k in cases}
for r in csv.DictReader(open('.bench/4a/blocks.tsv'),delimiter='\t'):
    if not r['owners'] or ',' in r['owners']:continue
    owner=int(r['owners'],16)
    if owner not in cases:continue
    p=int(r['start'],16)
    while p<int(r['endExclusive'],16):
        pcsets[owner].append(p)
        n=marks[p-base]
        assert 0<n<=15
        p+=n
body={}
decls=set()
source=['#include "runtime.h"']
for entry,pcs in pcsets.items():
    lines={}
    assert pcs[0]==entry
    for pc in pcs:
        i,q=divmod(pc-base,256)
        lines[pc]=re.search(rf'^case {q}:(.*)',page(i),re.M)[1]
    body[entry]=lines
    expr='\n'.join(lines.values())
    calls=opcall.findall(expr)
    key=cases[entry]
    print(key,'instructions',len(pcs),'pages',len({(p-base)//256 for p in pcs}),
          'static op calls',len(calls),'memory/stack',sum(bool(mem.search(ops[k][1])) for k,_ in calls),
          'tail',expr.count('tail('),'popret',expr.count('popret('),'probe',expr.count('probe('))
    (d/(key+'.cases')).write_text(''.join(f'{p:08x} {stmt}\n' for p,stmt in lines.items()))
    (d/(key+'.expanded')).write_text(opcall.sub(lambda m:expand(m,2),expr))
    # Disassemble the same compiled page objects before final symbol stripping.
for i,text in pages.items():
    decls.add(f'int page{i}(Thread*);')
    for op,_ in opcall.findall(text):decls.add(ops[op][0])
    obj=full/'wasm'/f'code{i//100:04}.o'
    asm=sp.check_output(['llvm-objdump','-dr','--no-show-raw-insn',f'--disassemble-symbols=page{i}',obj],text=True)
    (d/f'page{i}.asm').write_text(asm)
    print('page',i,'br_table',asm.count('br_table'),'relocated calls',asm.count('R_WASM_FUNCTION_INDEX_LEB'))
source.extend(sorted(decls))
for mode in (1,2):
    for i,text in pages.items():
        source.append(opcall.sub(lambda m:expand(m,mode),text.replace(f'int page{i}(',f'int v{mode}_{i}(')))
def fuse(entry,mode):
    name=f'v{mode}_{(entry-base)//256}'
    qualifier='restrict' if mode>=4 else ''
    lines=[f'int {name}(Thread*{qualifier} t){{CPU*c=&t->cpu;',
           f'if(c->eip!={entry}u)return page{(entry-base)//256}(t);']
    regs='eax ebx ecx edx esp ebp esi edi cf of af pf sf zf'.split()
    if mode==8:
        lines.extend(['#undef RG_','#define RG_(x) _r_##x','LR_ENTER;'])
    for p,stmt in body[entry].items():
        assert 'invoke(' not in stmt and 'fault(' not in stmt
        stmt=opcall.sub(lambda m:expand(m,2),stmt)
        stmt=re.sub(r'return tail\(t,\d+u,(\d+)u\);',r'goto L\1;',stmt)
        if mode==8:
            stmt=re.sub(r'c->(\w+)',lambda m:'_r_'+m[1] if m[1] in regs else m[0],stmt)
            if 'return popret(' in stmt:stmt=''.join(f'c->{r}=_r_{r};' for r in regs)+stmt
        if 5<=mode<=6:
            # Diagnostic only. These two closed integer CFGs each overwrite
            # all flags on every exit. Elide intermediate AF writes and
            # already-dead shift flags. Retain the complete exit flags.
            stmt=re.sub(r'(FLAGS_\w+_M\([^;]+,)0x0([4c])u',lambda m:m[1]+('0u' if m[2]=='4' else '8u'),stmt)
            if 'SETZSP_M' in stmt:
                stmt=re.sub(r'SETZSP_M\([^;]+; c->cf=.*?c->af=0;', '',stmt)
        if mode==6:
            stmt=re.sub(r'return popret\(t,(\d+)u,(\d+)\);',
                        r'{t->source=\1u;POP32(c->eip);c->esp+=\2u;return RETURNED;}',stmt)
        lines.append(f'L{p}:;'+stmt)
    lines.append('__builtin_trap();}')
    if mode==8:lines.extend(['#undef RG_','#define RG_(x) c->x'])
    return '\n'.join(lines)
for mode in (3,4,5,6,8):
    for entry in cases:source.append(fuse(entry,mode))
source.append('void activate(unsigned mode){switch(mode){')
for mode in (0,1,2,3,4,5,6,8):
    source.append(f'case {mode}:')
    for i in pages:
        variant=mode and (mode<=2 or base+i*256 in {p&~255 for p in cases})
        source.append(f'regions[{i}]='+ (f'v{mode}_{i}' if variant else f'page{i}')+';')
    source.append('break;')
source.append('}}')
# Measure the residual invoke/page overhead separately. The caller uses the
# same bench.c loops, same stack setup, the same v6 body and return check.
source.append('static inline int direct(Thread*t,U src,U dst,U resume){CPU*c=&t->cpu;int rc;switch(dst){')
for entry in cases:
    source.append(f'case {entry}u:PUSH32(resume);t->source=src;c->eip=dst;rc=v6_{(entry-base)//256}(t);break;')
source.append('''default:return invoke(t,src,dst,resume);}
if(rc==UNWIND)return UNWIND;
if(rc!=RETURNED||c->eip!=resume)fault(t->source,c->eip,WRONG_RETURN);return 0;}
#define invoke direct
#define run direct_run
#define prepare direct_prepare
#define footprint direct_size
#include "bench.c"''')
(d/'diag.c').write_text('\n'.join(source))
flags=shlex.split((full/'wasm/runtime.log').read_text().splitlines()[0])
flags=flags[:flags.index('-c')]
cc=flags+['-DFULL_IMAGE','-Imeasure/cpu','-I'+str(full/'bench'),'-c',str(d/'diag.c'),'-o',str(d/'diag.o')]
print(shlex.join(cc))
sp.run(cc,check=True)
cmd=shlex.split((full/'bench/wasm.link').read_text())[:-2]
sp.run(cmd+[str(d/'diag.o'),'--export=activate','--export=direct_run','--export=direct_prepare','-o',str(d/'diag.wasm')],check=True)
(d/'diag.json').write_text(json.dumps({name:list(scores).index(name) for name in names}))
