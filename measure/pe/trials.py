"""Determinism, input sensitivity and both precision modes."""
import subprocess as sp
from pathlib import Path
d=Path('.bench/pe')
cases=[(cw,n,s) for n,s in [(1,42),(32,42),(32,43),(96,1234)] for cw in (0x7f,0x27f)]
def run(cmd,inputs):
    data=''.join(f'{cw:x} {n} {s}\n' for cw,n,s in inputs)
    lines=sp.check_output(cmd,input=data,text=True).splitlines()
    assert len(lines)==len(inputs)
    out=[]
    for line,(cw,n,s) in zip(lines,inputs):
        word,count,seed,a,b,ns=line.split()
        assert (int(word,16),int(count),int(seed))==(cw,n,s) and a!=b
        out.append((a,b,int(ns)))
    return out
if __name__=='__main__':
    inputs=cases*3
    result=run([d/'original'],inputs)
    checks=[(a,b) for a,b,_ in result]
    assert checks==checks[:len(cases)]*3 and len(set(checks))==len(cases)
    for key,(a,b,_) in zip(cases,result):
        print('%04x %u %u'%key,a,b)
    print('original identical across 3 rounds, 2 threads')
