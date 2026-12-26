"""Independent byte and control-transfer checks against the stored PE and map."""
import csv, collections, re, sys, struct
from pathlib import Path
import capstone as cs, pefile
folder=Path(sys.argv[1])
def rows(name):
    with (folder/(name+'.tsv')).open() as f:
        yield from csv.DictReader(f,delimiter='\t')
pe=pefile.PE('Driver.exe')
sec,=[s for s in pe.sections if s.Characteristics&0x20000000]
base=pe.OPTIONAL_HEADER.ImageBase
lo=base+sec.VirtualAddress
code=sec.get_data()[:sec.Misc_VirtualSize]
marks=(folder/'map.bin').read_bytes()
assert len(code)==len(marks)
ins=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_32)
def sites(name):
    data=list(rows(name))
    found={int(r['site'],16) for r in data}
    assert len(found)==len(data)
    return found
# Inspect every possible FF group transfer with a second decoder, including
# prefixed instructions. Check the exact site set, not just the row count.
jmps=set();calls=set()
for m in re.finditer(b'\xff',code):
    p=m.start()
    if marks[p] in (0,17):continue
    while marks[p]==16:p-=1
    n=marks[p]
    if n<2:continue
    raw=code[p:p+n]
    if not re.match(rb'[\x26\x2e\x36\x3e\x64\x65\x66\x67\xf0\xf2\xf3]*\xff[\x10-\x2f\x50-\x6f\x90-\xaf\xd0-\xef]',raw):continue
    a,length,op,arg=next(ins.disasm_lite(raw,lo+p))
    assert length==n
    if op.endswith('jmp'):jmps.add(a)
    elif op.endswith('call'):calls.add(a)
    else:raise ValueError((hex(a),op,arg))
assert jmps==sites('indirect_jumps') and calls==sites('indirect_calls')
imports={int(r['site'],16) for r in rows('indirect_jumps') if r['class']=='IAT'}
switches=sites('switches')
guarded={int(r['site'],16) for r in rows('indirect_jumps') if r['class']=='guarded-table'}
assert guarded<=switches
assert jmps-imports-guarded==sites('unresolved_jumps')
for row in rows('switches'):
    targets=[int(v,16) for v in row['destinationsInOrder'].split(',')]
    raw=pe.get_data(int(row['table'],16)-base,len(targets)*4)
    assert raw==struct.pack('<%dI'%len(targets),*targets)
    assert all(1<=marks[t-lo]<=15 for t in targets)
print('Capstone exact match jumps',len(jmps),'calls',len(calls),'table payloads checked',len(switches))
count=0
for m in re.finditer(rb'[\x01-\x10]+',marks):
    p=m.start()
    while p<m.end():
        n=marks[p]
        assert 1<=n<=15 and marks[p+1:p+n]==b'\x10'*(n-1)
        count+=1;p+=n
    assert p==m.end()
print('instruction boundaries checked',count)
for name,field in [('issues','reason'),('exception_map','type'),('residual_ff','context'),('pointer_status','status')]:
    print(name,dict(collections.Counter(r[field] for r in rows(name))))
