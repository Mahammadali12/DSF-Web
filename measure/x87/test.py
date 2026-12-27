from pathlib import Path
import sys,collections,subprocess as sp,statistics
from cases import cases,patterns
d=Path('.bench/x87')
mode=sys.argv[1]
ids=(d/'ids').read_text().splitlines()
rows=list(cases())
v=patterns(64)
def run(cmd,params):
    buf=''.join(f'{ids.index(op)} {a:x} {b:x} {n}\n' for op,a,b,n in params)
    lines=sp.check_output(['taskset','-c','3',*cmd],input=buf,text=True).splitlines()
    assert len(lines)==len(params)
    return lines
def bench(cmd,file):
    params=[]
    n=100000
    for op in ['chain_root','chain_div','chain_rev','fast_root','fast_div','fast_rev']:
        params.extend([('reset87',0x27f,0,1),(op,v['inexact'],v['three'],20000)])
        params.extend([(op,v['inexact'],v['three'],n)]*5)
    out=run(cmd,params)
    with file.open('w') as f:
        for j in range(0,len(params),7):
            ns=list(map(int,out[j+2:j+7]))
            print(params[j+1][0],n*32,*ns,'median_ns/op',round(statistics.median(ns)/(n*32),4),file=f)
    print(file.read_text(),end='')
def verify(name,cmd):
    params=[]
    for op,label,a,b in rows:
        if ':' not in label or label.endswith(':clear'):params.append(('reset87',0x27f,0,1))
        params.append((op,a,b,1))
    trace=iter(run(cmd,params))
    data=[]
    for op,label,a,b in rows:
        if ':' not in label or label.endswith(':clear'):
            init=next(trace)
            assert init=='0000000000000000 027f 0000 0000 0000 0000',init
        data.append(f'{op} {label} {a:016x} {b:016x} '+next(trace))
    file=d/mode/(name+'.txt')
    file.write_text('\n'.join(data)+'\n')
    print(name,'records',len(data))
    print(*[line for line in data if 'sticky:' in line or 'clean:' in line],sep='\n')
    if mode=='hardware':
        states={x.split()[1]:x.split()[-1] for x in data if ':' in x.split()[1]}
        assert states=={'clean:clear':'0000','clean:zero':'0004','clean:negative':'0005',
                        'sticky:clear':'0000','sticky:seed':'0020','sticky:zero':'0024',
                        'sticky:negative':'0025','final:after':'0000'},states
        return True
    ref=(d/'hardware/oracle.txt').read_text().splitlines()
    mismatches=[(x,y) for x,y in zip(ref,data,strict=True) if x!=y]
    file.with_suffix('.diff').write_text(''.join(f'{x}\n{y}\n' for x,y in mismatches))
    print(name,'mismatches',len(mismatches),'result',sum(x.split()[4]!=y.split()[4] for x,y in mismatches),
          'status',sum(x.split()[5:]!=y.split()[5:] for x,y in mismatches))
    print(dict(collections.Counter(x.split()[0] for x,y in mismatches)))
    # Recreate the nonzero incoming FSW at a call boundary separately.
    seed=next(i for i,x in enumerate(rows) if x[1]=='sticky:seed')
    initial=int(ref[seed].split()[-1],16)
    assert initial==0x20
    transfer=run(cmd,[('reset87',0x27f,0,1),('reset87',initial,0,0)]+
                     [(op,a,b,1) for op,_,a,b in rows[seed+1:seed+3]])
    expected=[x.split()[4:] for x in ref[seed+1:seed+3]]
    print('transferred hardware FSW %04x'%initial,'then zero/negative',transfer[2:])
    if mode=='before':assert [x.split()[-1] for x in transfer[2:]]==['0020','0020']
    else:assert [x.split() for x in transfer[2:]]==expected
    if '--verify-only' not in sys.argv:bench(cmd,d/mode/(name+'.timing'))
    return not mismatches
if mode=='hardware':verify('oracle',[d/mode/'test'])
else:
    results=[verify('native',[d/mode/'test']),verify('wasm',['node','measure/x87/node.js',d/mode/'test.wasm'])]
    if mode=='before':assert not any(results)
    elif not all(results):sys.exit(1)
