"""Compare the diagnostic execution traces at the same guest PCs."""
import json,re
from pathlib import Path
from collections import Counter

def read(build):
    d=Path('.bench')/build
    r=json.loads((d/'counts.json').read_text())
    assert r['completed']==132 and not r['hidden']
    ops=Counter()
    routed=Counter()
    for line in r['output']:
        if line.startswith('X87 '):
            _,pc,s,f=line.split()
            ops[int(pc,16)]=int(s)+int(f)
        if line.startswith('FROM '):
            _,pc,n=line.split()
            routed[int(pc,16)]=int(n)
    text=''.join(p.read_text() for p in (d/'fast').glob('code*.c'))
    direct={int(pc) for pc in re.findall(r'enter\d+\(t,(\d+)u,\d+u\)',text)}
    return ops,routed,direct

base,calls,_=read('lights2-regions')
for i in (1,2):
    ops,routed,bindings=read(f'lights2-r{i}-counts')
    print('round',i,'x87 total',ops.total(),'delta executed sites',len((ops-base)+(base-ops)))
    assert ops==base
    replaced=calls-routed
    print('prior dispatcher calls',calls.total(),'removed',replaced.total(),
          'at direct sites',sum(n for pc,n in replaced.items() if pc in bindings),
          'additional',sum((routed-calls).values()),'remaining',routed.total())
    assert set(replaced)<=bindings and routed[0]==calls[0]
