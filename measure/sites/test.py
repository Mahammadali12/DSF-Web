"""Run the linked B conformance probes outside the timed benchmark."""
import resource, signal, subprocess as sp
from pathlib import Path
d=Path('.bench/sites')
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
n,*errors=map(int,(d/'expected.txt').read_text().split())
sp.run([d/'native'],check=True)
print('i686 arm checks passed',n)
for i,why in enumerate(errors,1):
    r=sp.run([d/'native',str(i)],stderr=sp.PIPE,text=True)
    print(r.returncode,r.stderr.strip())
    assert r.returncode==-signal.SIGILL and f'reason={why}' in r.stderr
sp.run(['node','-e',"""
const fs=require('node:fs');
const [n,...errors]=fs.readFileSync('.bench/sites/expected.txt','utf8').split(' ').map(Number);
const moduleBytes=fs.readFileSync('.bench/sites/wasm');
let got;
const {exports:e}=new WebAssembly.Instance(new WebAssembly.Module(moduleBytes),
  {env:{fault:(src,dst,why)=>{got=why;console.log('trap',src.toString(16),dst.toString(16),why)}}});
if(e.verify(0)!==n)throw Error('arm tests');
console.log('Wasm arm checks passed',n);
for(let i=0;i<errors.length;i++){
    got=null;
    try {e.verify(i+1);throw Error('unexpected return')}
    catch(err){if(!(err instanceof WebAssembly.RuntimeError)||got!==errors[i])throw err}
}
"""],check=True)
