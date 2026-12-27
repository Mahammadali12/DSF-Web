"""From repo root. All process status and output checks are mandatory."""
import os,subprocess as sp,re,sys,time
from pathlib import Path
d=Path('.bench/lights').resolve()
prefix=str(d/'prefix')
def remaining():
    procs=[]
    for f in Path('/proc').glob('[0-9]*/environ'):
        try:
            if ('WINEPREFIX='+prefix).encode() in f.read_bytes().split(b'\0'):
                procs.append((f.parent.name,(f.parent/'comm').read_text().strip()))
        except (PermissionError,FileNotFoundError,ProcessLookupError):pass
    return procs

def trial(label,b,l,frames=90,check=0,forced=False,exe='blind/lights.exe',wait=True):
    log=d/(label+'.log')
    env=dict(os.environ,BOXES=str(b),LIGHTS=str(l),CHECK=str(check),FRAMES=str(frames),FORCE_FAILURE=str(int(forced)))
    with log.open('wb') as f:
        proc=sp.Popen(['bash','wine.sh',exe],cwd=d,env=env,stdout=f,stderr=sp.STDOUT)
        try:status=proc.wait(timeout=60)
        except sp.TimeoutExpired:
            for pid,name in remaining():
                print(pid,name,flush=True)
                sp.run(['gdb','-q','-nx','-batch','-ex','thread apply all bt','-p',pid])
            raise
    if wait:
        sp.run([d/'local/usr/bin/wineserver64','-w'],env=dict(os.environ,WINEPREFIX=prefix),check=True,timeout=30)
        left=remaining()
        assert not left,left
    text=log.read_text(errors='replace')
    line,=re.findall(r'^BENCH (.+)$',text,re.M)
    box,light,verify,n,cpu,wall,freq=map(int,line.split())
    expected=37 if forced else 0
    print(label,'BENCH',line,'exit',status,'leftovers',0 if wait else 'deferred',
          'ms cpu %.5f wall %.5f'%(cpu/(10000*n),wall*1000/(freq*n)),flush=True)
    assert (box,light,verify,n)==(b,l,check,frames)
    assert status==expected and text.rstrip().endswith(f'FINISH {expected}'),text[-500:]
    assert text.index('BENCH ')<text.index('Window closed successfully')<text.index('FINISH ')
    assert 'Mesa Intel' in text and 'ERROR:' not in text
    return cpu/(10000*n)
if __name__=='__main__':
    if sys.argv[1]=='exit':
        for i in range(10):trial('exit%d'%i,20,1)
    elif sys.argv[1]=='fail':trial('forced',20,1,forced=True)
    elif sys.argv[1]=='scale':
        for b,l in [(128,5),(384,10),(768,17),(1536,18),(2048,20),(3072,22),(4096,24)]:
            if trial(f'scale{b}',b,l,120)>=3:
                print('selected',b,l)
                break
        else:raise RuntimeError('CPU target missed')
