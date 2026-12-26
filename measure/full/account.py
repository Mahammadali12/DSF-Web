"""Check a disjoint byte partition against PE extent and write the whole complement."""
import csv,collections,itertools,re
from pathlib import Path
import pefile
a=Path('.bench/4a')
d=Path('.bench/4b')
pe=pefile.PE('Driver.exe',fast_load=True)
sec,=[s for s in pe.sections if s.Characteristics&0x20000000]
lo=sec.VirtualAddress+pe.OPTIONAL_HEADER.ImageBase
marks=(a/'map.bin').read_bytes()
assert len(marks)==sec.Misc_VirtualSize
ranges=[]
for r in csv.DictReader(open(a/'residual_ranges.tsv'),delimiter='\t'):
    l,h=int(r['start'],16),int(r['endExclusive'],16)
    role={'possible-CC-padding':'padding-candidate','possible-alignment':'padding-candidate','unknown':'unknown'}[r['class']]
    ranges.append((l,h,role,r['class']))
for m in re.finditer(b'\x11+',marks):
    ranges.append((lo+m.start(),lo+m.end(),'data','switch/remap'))
covered=bytearray(len(marks))
totals=collections.Counter()
with (d/'uncovered.tsv').open('w') as f:
    print('start\tendExclusive\tbytes\tcategory\tevidence',file=f)
    for l,h,k,r in sorted(ranges):
        assert lo<=l<h<=lo+len(marks) and not any(covered[l-lo:h-lo])
        covered[l-lo:h-lo]=b'\x01'*(h-l)
        totals[k]+=h-l
        print(f'{l:08x}\t{h:08x}\t{h-l}\t{k}\t{r}',file=f)
assert all(bool(x)==(v==0 or v==17) for x,v in zip(covered,marks))
print('uncovered',sum(covered),'bytes',dict(totals),'ranges',len(ranges))
print('decoded',len(marks)-sum(covered),'text',len(marks))
