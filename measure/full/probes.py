"""Extract test sites from the emitted subset, never invent an address."""
import csv,sys,re,pefile
from pathlib import Path
out=Path(sys.argv[1])
pe=pefile.PE('Driver.exe',fast_load=True)
s,=[s for s in pe.sections if s.Characteristics&0x20000000]
lo=pe.OPTIONAL_HEADER.ImageBase+s.VirtualAddress
m=Path('.bench/4a/map.bin').read_bytes()
data=s.get_data()[:len(m)]
pages={int(n) for n in re.findall(r'\[(\d+)\]=page',(out/'table.c').read_text())}
roots={int(r['entry'],16)-lo for r in csv.DictReader(open('.bench/4a/functions.tsv'),delimiter='\t')}
def pick(expr,cond):
    return next(x.start() for x in re.finditer(expr,data,re.S)
        if x.start()//256 in pages and (x.end()-1)//256 in pages and cond(x.start()))
leaf=pick(b'\xb8....\xc3',lambda k:k in roots and m[k]==5 and m[k+5]==1)
ind=pick(b'\xff\xe0',lambda k:m[k]==2)
interior=pick(b'\xc2..',lambda k:m[k]==3 and k not in roots and 0<int.from_bytes(data[k+1:k+3],'little')<=64)
caller=pick(b'\xff\xd0\xc3',lambda k:m[k]==2 and m[k+2]==1)
gap=next(k for k,v in enumerate(m) if v==16 and k//256 in pages)
bad=int(next(csv.DictReader(open(out/'traps.tsv'),delimiter='\t'))['pc'],16)
tests=dict(LEAF=lo+leaf,RESULT=int.from_bytes(data[leaf+1:leaf+5],'little'),INDIRECT=lo+ind,
    INTERIOR=lo+interior,ADJUST=int.from_bytes(data[interior+1:interior+3],'little'),
    CALLER=lo+caller,GAP=lo+gap,BAD=bad)
if not out.name.startswith('sample'):
    # ADD EAX,ECX followed by RET, called via the real register caller.
    tests['SUM_LEAF']=lo+pick(b'\x03\xc1\xc3',lambda k:m[k]==2 and m[k+2]==1)
print('fixtures',tests)
(out/'probe.h').write_text(''.join(f'#define {k} {v}u\n' for k,v in tests.items()))
