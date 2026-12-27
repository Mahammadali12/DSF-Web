"""Aggregate disjoint batch snapshots. Partial comparisons never count as a pass."""
from pathlib import Path
from collections import Counter
import struct,sys

ok=set()
installed=set()
executed=set()
totals=Counter()
for run in sys.argv[1:]:
    d=Path('.bench')/run
    data=(d/('error.bin' if (d/'error.bin').exists() else 'diff.bin')).read_bytes()
    frame,lo,hi,why=struct.unpack_from('<4I',data)
    for p,fast,count,equal in struct.iter_unpack('<4I',data[16:16+16*(hi-lo+1)]):
        assert p not in installed and count>=equal
        installed.add(p)
        if count:executed.add(p)
        if count==equal and equal:ok.add(p)
        totals['fast' if fast else 'generic']+=count
        totals['matched']+=equal
print('installed',len(installed),'executed',len(executed),'fully matched on observed calls',len(ok),
      'unverified',sorted('%08x'%p for p in installed-ok),dict(totals))
