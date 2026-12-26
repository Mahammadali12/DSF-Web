"""Audit measured IDs, uploads, timings and final RGB against the native frame."""
import json,sys
from pathlib import Path
from PIL import Image
import numpy as np

native,web=[Path('.bench')/a for a in sys.argv[1:]]
packets=[list(map(int,l.split()[1:])) for l in (native/'run.log').read_text().splitlines() if l.startswith('[trace]')]
result=json.loads((web/'result.json').read_text())
rows=result['rows']
ids=[r['id'] for r in rows]
assert len(ids)>=300 and ids==list(range(ids[0],ids[-1]+1))
seen=[p for p in packets if ids[0]<=p[0]<=ids[-1]]
assert [p[0] for p in seen]==ids and all((native/'trace'/f'{f}.bin').stat().st_size==size for f,d,u,b,size,k in seen)
print('captured',len(packets),'measured',len(ids),'range',ids[0],ids[-1])
print('draw packets, texture uploads, payload bytes, trace bytes',*np.sum(seen,axis=0)[1:5])
print('texture upload frames',*[p[0] for p in seen if p[2]])
print(result['summary'])
for key in ('cpu','gpu'):
    samples=np.array([r[key] for r in rows])
    assert np.all(samples>0)
    print(key,'p95 ms',np.percentile(samples,95))
a=np.asarray(Image.open(native/f'shot-{ids[-1]}.ppm'),float)
b=np.asarray(Image.open(web/f'{ids[-1]}.png').convert('RGB'),float)
assert a.shape==b.shape==(540,960,3)
delta=np.abs(a-b)
print('final RGB',a.shape,'mean absolute error',delta.mean(),'p99',np.percentile(delta,99),'max',delta.max())
print('errors',len(result['errors']))
