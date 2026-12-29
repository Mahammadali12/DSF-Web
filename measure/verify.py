"""Verify local Stage 0 evidence without copying any captures into the repository."""
import csv,json,subprocess
from pathlib import Path
from PIL import Image,ImageChops

root=Path('.bench')
lines=[]
for name in ['drive1','drive2','drive3','cpu','waits','off','offcpu']:
    d=root/name
    run=(d/'run.log').read_text().splitlines()
    assert run[-1]=='0' and any('Mesa Intel' in l for l in run if l.startswith('[gl]'))
    rows=list(csv.DictReader((d/'frames.tsv').open(),delimiter='\t'))
    assert all(i==int(row['frame']) for i,row in enumerate(rows,1))
    assert all(int(a['ticks'])<int(b['ticks']) for a,b in zip(rows,rows[1:]))
    assert len(rows)>=2800
    if name.startswith('drive'):
        lines.extend(l for l in run if l.startswith(('[gl]','[perf]')))
        with Image.open(d/'drive.png') as img:
            assert ImageChops.difference(img.convert('RGB'),Image.open(d/'shot-2750.ppm')).getbbox() is None
    print(name,len(rows),'frames',sum(l.startswith('[perf]') for l in run),'perf lines')
    if (d/'schedstat.json').exists():
        before,after=json.loads((d/'schedstat.json').read_text())
        assert before.keys()==after.keys()
        for label in before:
            ns=after[label]-before[label]
            assert f'{label} {ns} ns {ns/150e6:.6f} ms/frame' in run
        print('verified',len(before),'thread deltas')
historical=root/'live/historical.log'
assert lines==(historical if historical.exists() else root/'driving-perf.log').read_text().splitlines()
lift='driver-wasm-port/tools/lift.py'
diff=subprocess.check_output(['git','diff','HEAD','--',lift])
if not diff:
    # The originally unstaged patch was committed with the measurement
    # scripts. Require an exact match to the last change to this file.
    revision=subprocess.check_output(['git','log','-1','--format=%H','--',lift],text=True).strip()
    diff=subprocess.check_output(['git','diff',revision+'^',revision,'--',lift])
assert diff==(root/'lift.diff').read_bytes()
print('Full log and lift.py patch verified')
