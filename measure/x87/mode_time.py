"""Time lifted chains. Compare the original 962-byte suite to rebuilt 5ac70aa."""
import collections,statistics,subprocess as sp
from modes import bits,call,cmd,words,d
from toolchain import d as base

def bench(command,cases,n,warm,samples):
    rows=[]
    oracle=[]
    for cw,op,a,b,seed in cases:
        oracle.append(call('reset87',cw))
        rows.append(call('reset87',cw))
        if seed:
            rows.append(call('sqrt64',bits(2)))
            oracle.append(call('sqrt64',bits(2)))
        oracle.append(call(op,a,b))
        for count in [warm]+[n]*samples:
            rows.extend([call(op,a,b,n=count),call('status_after')])
    expected=iter(sp.check_output(cmd("oracle"),input="".join(oracle),text=True).splitlines())
    lines=iter(sp.check_output(['taskset','-c','3',*command],input=''.join(rows),text=True).splitlines())
    for cw,op,a,b,seed in cases:
        assert next(lines)==next(expected)
        if seed:
            actual=next(lines)
            assert actual==next(expected) and int(actual.split()[-1],16)&32
        status=next(expected).split()[-1]
        times=[]
        for j in range(samples+1):
            times.append(int(next(lines)))
            assert next(lines).split()[-1]==status,(cw,op,status)
        yield (cw,op,seed),times[1:]
    assert next(lines,None) is None

def compare(target,raw):
    cases=[]
    for seed in (True,False):
        for prefix in ('chain_','fast_'):
            for name in ('root','div','rev'):
                a=1 if not seed and name=='root' else 2
                b=2 if not seed and name=='div' else 3
                cases.append((0x27f,prefix+name,bits(a),bits(b),seed))
    totals=collections.defaultdict(list)
    # Alternate order across four rounds to reduce frequency drift bias.
    for j in range(4):
        for label in (['reference','after'] if j%2==0 else ['after','reference']):
            path=base/label
            command=[path/'test'] if target=='native' else ['node','measure/x87/node.js',path/'test.wasm']
            for key,times in bench(command,cases,100000,20000,5):
                print(target,j,label,*key,*times,file=raw)
                totals[label,key].extend(times)
    for cw,op,seed in list(dict.fromkeys(key for label,key in totals)):
        ref,new=[statistics.median(totals[label,(cw,op,seed)])/3200000 for label in ['reference','after']]
        print('027f',target,op,'set' if seed else 'clear','%.4f %.4f %.4fx'%(ref,new,new/ref),
              'REGRESSION' if new>1.1*ref else 'ok')

def matrix(target,raw):
    ops=['bench_add','bench_sub','bench_mul','chain_div','chain_rev','chain_root','bench_float','bench_int']
    cases=[(cw,op,bits(2.5 if op!='bench_float' else 1+2.**-24),bits(3),True)
           for cw in words for op in ops]
    results=collections.defaultdict(list)
    for (cw,op,seed),times in bench(cmd(target),cases,4096,2048,5):
        print(target,f'{cw:04x}',op,*times,file=raw)
        results[cw].append(statistics.median(times)/(4096*32))
    print('target CW',*ops)
    for cw,values in results.items():print(target,f'{cw:04x}',*('%.3f'%v for v in values))
if __name__=='__main__':
    with (d/'compare.ns').open('w') as raw:
        for target in ('native','wasm'):compare(target,raw)
    with (d/'matrix.ns').open('w') as raw:
        for target in ('native','wasm'):matrix(target,raw)
