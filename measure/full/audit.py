"""Reconcile emitted switch arms and indirect sites with the 4a manifest."""
from pathlib import Path
import sys,csv,collections,re,pefile
out=Path('.bench/4b')/sys.argv[1]
a=Path('.bench/4a')
pe=pefile.PE('Driver.exe',fast_load=True)
sec,=[s for s in pe.sections if s.Characteristics&0x20000000]
lo=pe.OPTIONAL_HEADER.ImageBase+sec.VirtualAddress
marks=(a/'map.bin').read_bytes()
seen=bytearray(len(marks))
def records(p):
    return list(csv.DictReader(p.open(),delimiter='\t'))
calls={int(r['site'],16) for r in records(a/'indirect_calls.tsv')}
jumps={int(r['site'],16) for r in records(a/'indirect_jumps.tsv')}
traps={int(r['pc'],16):r['reason'] for r in records(out/'traps.tsv')}
control=collections.Counter()
largest=0
for f in out.glob('code*.c'):
    for line in open(f):
        if line.startswith('int page'):
            base=int(line[8:line.index('(')])*256
            n=0
            continue
        if not line.startswith('case '):continue
        offset=int(line[5:line.index(':')])
        pos=base+offset
        assert 0<marks[pos]<16 and not seen[pos]
        n+=1;largest=max(largest,n);seen[pos]=1
        pc=lo+pos
        if pc in calls:
            assert f'invoke(t,{pc}u,' in line
            control['calls']+=1
        if pc in jumps:
            assert f'tail(t,{pc}u,' in line
            control['jumps']+=1
        if pc in traps:
            assert f'fault({pc}u,{pc}u,UNSUPPORTED)' in line
            control['traps']+=1
assert control['traps']==len(traps)
if not out.name.startswith('sample'):
    assert all(bool(x)==(0<v<16) for x,v in zip(seen,marks))
    assert len(calls)==control['calls'] and len(jumps)==control['jumps']
entries=records(a/'functions.tsv')
print('roots with switch arm',sum(seen[int(r['entry'],16)-lo] for r in entries),'of',len(entries))
print('switch arms',sum(seen),'largest region arms',largest,'verified sites',dict(control))
print('trap classes',dict(collections.Counter(traps.values())))
for arch in ('native','wasm'):
    objects=list((out/arch).glob('*.o'))
    warnings=sum(f.read_text().count('warning:') for f in (out/arch).glob('*.log'))
    print(arch,'objects',len(objects),'warnings',warnings)
    assert len(objects)==len(list(out.glob('*.c')))+2
