"""Reuse the Stage 2 lift and derive every target, slot and workload from artifacts."""
from pathlib import Path
import csv, re, pefile
out=Path('.bench/stage3')
src=Path('.bench/stage2')
pe=pefile.PE('Driver.exe',fast_load=True)
sec,=[s for s in pe.sections if s.Name.rstrip(b'\0')==b'.text']
base=pe.OPTIONAL_HEADER.ImageBase+sec.VirtualAddress
hdr=Path('.bench/mit/runtime/cpu.h').read_text()
for name,v in [('BASE',base),('SIZE',sec.Misc_VirtualSize)]:
    hdr,n=re.subn(r'#define DISPATCH_TEXT_'+name+r' \S+',f'#define DISPATCH_TEXT_{name} {v}u',hdr)
    assert n==1
(out/'cpu.h').write_text(hdr)
entries=(src/'entries.h').read_text()
(out/'entries.h').write_text(entries)
(out/'vector.c').write_bytes((src/'vector.c').read_bytes())
(out/'matrix.c').write_bytes((src/'matrix.c').read_bytes())
pc=int(re.search(r'#define PC_vector (\d+)u',entries)[1])
assert base<=pc<base+sec.Misc_VirtualSize
matrix=(src/'matrix.c').read_text()
name=re.search(r'#define FN_matrix (\w+)',entries)[1]
target=re.search(r'#define FN_vector (\w+)',entries)[1]
assert matrix.count(target+'(c);')==4
for mode in ['indirect','nested']:
    text=matrix.replace(name+'(',mode+'(')
    if mode=='nested':
        text=text.replace(target+'(c);','remote(c);',1)
    text=text.replace(target+'(c);','DISPATCH_CALL(c,PC_vector);')
    (out/(mode+'.c')).write_text('#include "entries.h"\nvoid remote(CPU*);\n'+text)
sizes=[int(r['arena']) for r in csv.DictReader(open('.bench/uploads.tsv'),delimiter='\t')]
workers=[int(r['worker']) for r in csv.DictReader(open(src/'chain.csv'))]
ids=sorted(set(workers))
assert len(ids)==3 and len(sizes)==300 and all(not n%4 for n in sizes)
(out/'inputs.h').write_text(f'''#define FRAMES {len(sizes)}
#define MAX_BYTES {max(sizes)}
#define CALLS {matrix.count(target+'(c);')}
static const unsigned sizes[]={{ {','.join(map(str,sizes))} }};
static const int schedule[]={{ {','.join(str(ids.index(t)) for t in workers)} }};
''')
print('trace worker IDs',ids,'repeating period',len(workers),'sizes',len(sizes),'mean',sum(sizes)/len(sizes),'max',max(sizes))
print('vector target',hex(pc),'caller',name,'text',hex(base),sec.Misc_VirtualSize)
