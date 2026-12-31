"""Aggregate disjoint batch snapshots. Partial comparisons never count as a pass."""
from pathlib import Path
from collections import Counter
import argparse,csv,struct
from paths import work

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--verify',action='store_true',help='Require complete, successful 2910-Present snapshots for the selected plan')
parser.add_argument('runs',nargs='+')
args=parser.parse_args()
if args.verify:
    with (work/'plan.tsv').open() as f:plan=list(csv.DictReader(f,delimiter='\t'))
    if not plan:raise ValueError('Empty plan')

ok=set()
installed=set()
executed=set()
totals=Counter()
for run in args.runs:
    d=Path('.bench')/run
    data=(d/('error.bin' if (d/'error.bin').exists() else 'diff.bin')).read_bytes()
    frame,lo,hi,why=struct.unpack_from('<4I',data)
    if args.verify:
        if why or frame!=2910 or (d/'error.bin').exists() or not lo<=hi<len(plan):
            raise ValueError(f'{run} failed at frame {frame}, reason {why}')
        if len(data)!=16+16*(hi-lo+1) or (d/'batch').read_bytes()!=struct.pack('<2I',lo,hi):
            raise ValueError(f'{run} snapshot size or batch')
    for i,(p,fast,count,equal) in enumerate(struct.iter_unpack('<4I',data[16:16+16*(hi-lo+1)]),lo):
        if p in installed or count<equal:raise ValueError('Duplicate entry or impossible counters')
        if args.verify and (p,fast)!=(int(plan[i]['pc'],16),int(plan[i]['fast'])):
            raise ValueError(f'{run} unexpected function or path at index {i}')
        installed.add(p)
        if count:executed.add(p)
        if count==equal and equal:ok.add(p)
        totals['fast' if fast else 'generic']+=count
        totals['matched']+=equal
print('installed',len(installed),'executed',len(executed),'fully matched on observed calls',len(ok),
      'unverified',sorted('%08x'%p for p in installed-ok),dict(totals))
if args.verify and len(ok)!=len(plan):raise SystemExit('Incomplete Stage 4c coverage')
