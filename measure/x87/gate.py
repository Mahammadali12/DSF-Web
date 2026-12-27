"""Same 32-op chains and historical pre-correction medians as the original run."""
import re,statistics,subprocess as sp
from cases import patterns
from toolchain import d

history=sp.check_output(['git','show','1277184:PORT_STATUS.md'],text=True).split('## Standalone x87 correction')[1]
before=re.findall(r'^((?:chain|fast)_(?:root|div|rev)) 3200000 .*median_ns/op ([\d.]+)$',history,re.M)[:12]
assert len(before)==12
ids=(d/'ids').read_text().splitlines()
v=patterns(64)
passed=True
for arch,cmd,baseline in [('native',[d/'after/test'],before[:6]),
                          ('wasm',['node','measure/x87/node.js',d/'after/test.wasm'],before[6:])]:
    params=[]
    def add(op,a=0,b=0,n=1):
        params.append(f'{ids.index(op)} {a:x} {b:x} {n}\n')
    for seeded in [True,False]:
        for op,_ in baseline:
            add('reset87',0x27f)
            if seeded:add('sqrt64',v['inexact'])
            # Exact chains keep PE clear on every iteration. FDIVR already
            # alternates 2 and 1.5 exactly with numerator 3.
            a,b=v['inexact'],v['three']
            if not seeded:
                if op.endswith('root'):a=v['one']
                if op.endswith('_div'):b=v['inexact']
            for n in [20000]+[100000]*5:
                add(op,a,b,n)
                add('status_after')
    lines=iter(sp.check_output(['taskset','-c','3',*cmd],input=''.join(params),text=True).splitlines())
    for seeded in [True,False]:
        for op,ref in baseline:
            assert next(lines).split()[-1]=='0000'
            if seeded:assert next(lines).split()[-1]=='0020'
            times=[]
            for _ in range(6):
                times.append(int(next(lines)))
                sw=next(lines).split()[-1]
                assert sw==('0020' if seeded else '0000'),(arch,op,sw)
            ns=statistics.median(times[1:])/3200000
            print(arch,op,sw,*times[1:],'ns/op %.4f'%ns,end=' ' if seeded else '\n')
            if seeded:
                ratio=ns/float(ref)
                passed &= ratio<=1.5
                print('ref',ref,'ratio %.4f'%ratio,'PASS' if ratio<=1.5 else 'FAIL')
    assert next(lines,None) is None
print('PE set gate','PASS' if passed else 'FAIL')
raise SystemExit(0 if passed else 1)
