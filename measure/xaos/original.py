"""Run the original PE with the same Wine environment as the previous benchmark."""
import csv, hashlib, os, subprocess as sp, sys
from pathlib import Path
from statistics import mean
d=Path('.bench/xaos').resolve()
sys.path.insert(0,str(Path('measure/lights').resolve()))
import trial
trial.d=d
trial.prefix=str(d/'prefix')
for name in ['local','prefix']:
    if not (d/name).exists(): (d/name).symlink_to('../lights/'+name)
(d/'wine.sh').write_bytes(Path('measure/lights/wine.sh').read_bytes())
os.chdir(d)
env=dict(os.environ,XAOS_BENCH='1',WINEPREFIX=trial.prefix)
def digest(data):
    return hashlib.sha256(data).hexdigest()
print('PE',digest(Path('blind/xaos.exe').read_bytes()),flush=True)
for i in range(1,4):
    assert not Path('pixels.bin').exists() and not Path('clock.csv').exists()
    with open(f'run{i}.log','wb') as log:
        rc=sp.run(['bash','wine.sh','blind/xaos.exe','-threads','2'],env=env,stdout=log,stderr=sp.STDOUT,timeout=90).returncode
    sp.run(['local/usr/bin/wineserver64','-w'],env=env,timeout=30,check=True)
    print(i,'exit',rc,'left',trial.remaining(),flush=True)
    assert not rc and not trial.remaining()
    rows=list(csv.DictReader(open(Path('clock.csv').replace(f'run{i}.csv'))))
    data=Path('pixels.bin').replace(f'run{i}.bin').read_bytes()
    n=320*180*4
    frames=[digest(data[j:j+n]) for j in range(0,len(data),n)]
    assert len(data)==60*n and len(set(frames))==60
    assert [int(r['frame']) for r in rows]==list(range(60))
    assert all(r['mainid']!=r['workerid'] and r['maincw']==r['workercw']=='0f7f' for r in rows)
    cpu,m,w=[mean(int(r[key]) for r in rows)/10000 for key in ('cpu100ns','main100ns','worker100ns')]
    wall=mean(int(r['ticks'])*1000/int(r['freq']) for r in rows)
    print(i,len(rows),'frames, CW',rows[0]['maincw'],rows[0]['workercw'],'ms/frame process main worker wall',cpu,m,w,wall,'sha256',digest(data),flush=True)
    assert cpu>=3 and m>0 and w>0
    if i==1: ref=data
    print('different bytes',sum(a!=b for a,b in zip(data,ref,strict=True)),flush=True)
    assert data==ref
