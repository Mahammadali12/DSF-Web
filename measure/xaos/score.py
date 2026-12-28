"""Post-generation comparison only. Never imported by the generator."""
from pathlib import Path
from collections import Counter
import csv,hashlib,json,re,pefile

d=Path('.bench/xaos')
out=Path('measure/xaos')
b=d/'round2'
p=(b/'predictions.json').read_bytes()
print('predictions sha256',hashlib.sha256(p).hexdigest())
obj=json.loads(p)
exe=(d/'blind/xaos.exe').read_bytes()
assert hashlib.sha256(exe).hexdigest()==obj['sha256']
found={int(k,16):v for k,v in obj['functions'].items()}
print('code',obj['code_bytes'],'routed',obj['routed_bytes'],'unrouted',obj['code_bytes']-obj['routed_bytes'])
print('predicted',len(found),'evidence',Counter(v for vals in found.values() for v in vals))
# The GNU map lists globals but omits file-local static functions. Keep
# that literal comparison and a second score with local text symbols.
section=(d/'oracle/xaos.map').read_text().split('\n.text ',1)[1].split('\n.data ',1)[0]
public={int(a,16):s for a,s in re.findall(r'^ +0x([\da-f]+) +([A-Za-z_][^\s]*)$',section,re.M)}
text={}
for row in (d/'oracle/nm.txt').read_text().splitlines():
    m=re.fullmatch(r'([\da-f]+) [tT] (_\S+)',row)
    if m and m[2].lstrip('_') not in ('CTOR_LIST__','DTOR_LIST__'):
        text[int(m[1],16)]=m[2]
for label,oracle in [('GNU map',public),('map + local/link text labels',public|text)]:
    print(label,'total',len(oracle),'found',len(found.keys()&oracle.keys()),'missed',
          len(oracle.keys()-found.keys()),'unmatched predictions',len(found.keys()-oracle.keys()))
with (out/'discovery.csv').open('w') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow(['va','evidence','map','linked_text'])
    for a in sorted(found.keys()|public.keys()|text.keys()):
        w.writerow([hex(a),' '.join(found.get(a,[])),public.get(a,''),text.get(a,'')])
traps=list(csv.DictReader((b/'traps.tsv').open(),delimiter='\t'))
print('trap sites',len(traps),Counter(t['assembly'].split()[0] for t in traps))
pe=pefile.PE(data=exe)
print('entry',hex(pe.OPTIONAL_HEADER.ImageBase+pe.OPTIONAL_HEADER.AddressOfEntryPoint))
total=0
with (out/'imports.txt').open('w') as f:
    for dll in pe.DIRECTORY_ENTRY_IMPORT:
        print(dll.dll.decode(),len(dll.imports))
        total+=len(dll.imports)
        for s in dll.imports:
            print(hex(s.address),dll.dll.decode(),s.name.decode() if s.name else s.ordinal,file=f)
print('IAT entries',total,'static, reachability unknown')
for va in json.loads((b/'loader.json').read_text())['tls']['callbacks']:
    print('TLS',hex(va),found[va],text.get(va))
# A missing *entry prediction* can still have executable switch arms.
base=pe.OPTIONAL_HEADER.ImageBase+next(s.VirtualAddress for s in pe.sections if s.Characteristics&0x20000000)
arms=set()
for unit in sorted(b.glob('code*.c')):
    for line in unit.read_text().splitlines():
        page=re.match(r'int page(\d+)\(Thread\*t\)\{',line)
        if page:
            region=base+int(page[1])*256
        case=re.match(r'case (\d+):',line)
        if case:
            arms.add(region+int(case[1]))
print('router arms',len(arms))
for name,oracle in [('public',public),('combined',public|text)]:
    missed=oracle.keys()-found.keys()
    print(name,'missed with route',len(missed&arms),'without route',len(missed-arms))
print('predictions absent from map confirmed by local/link labels',len((found.keys()-public.keys())&text.keys()))
print('unmatched by both, grouped by evidence',Counter(k for a in found.keys()-(public|text).keys() for k in found[a]))
