"""Capture both sides of the same test. Require matching control flow."""
import resource, subprocess as sp
from pathlib import Path
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
procs=[(name,sp.Popen(cmd,stdout=sp.PIPE,stderr=sp.STDOUT))
       for name,cmd in [('native',['.bench/eh/native']),('wasm',['node','measure/eh/test.js'])]]
traces=[]
for name,p in procs:
    out=p.communicate(timeout=45)[0].decode()
    text=f'{name} exit {p.returncode}\n'+out
    print(text,end='')
    Path('.bench/eh/'+name+'.log').write_text(text)
    traces.append([row.split()[:2] for row in out.splitlines()])
assert all(p.returncode==0 for _,p in procs)
assert traces[0]==traces[1]
