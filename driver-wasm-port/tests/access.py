"""Make the real translator checks callable on arbitrary addresses in Node."""
import sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'x86'))
from tune import L,access_checks,bodies,code,uleb,read,wat2wasm,out

src=L.preamble([])
for grouped in (0,1):
    param='(param i32)' if grouped else ''
    for width in (8,16,32,64,128):
        for mode in (1,2):
            expr=L.check(SimpleNamespace(ip=0x5a23),L.get('eax'),width,mode==2)
            src.append(f'(func (export "at{grouped}_{width}_{mode}") {param} (result i32) {L.LOCALS} '
                       +expr.replace('@@FLUSH@@','')+')')
raw=bytes(wat2wasm('\n'.join(src)+')'))
start,p,end=code(raw)
n,_=read(raw,p)
result=bytearray(uleb(n))
rewrite=access_checks(L,bodies)
for i,body in enumerate(bodies(raw)):
    body,count=rewrite(body)
    assert count==int(i>=n-20)
    result+=uleb(len(body))+body
(out/'test-access.wasm').write_bytes(raw[:start+1]+uleb(len(result))+result+raw[end:])
