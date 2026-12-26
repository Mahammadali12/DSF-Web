"""Use the explicit Stage 2 ceiling and the slowest ratio of medians."""
import json,statistics,sys,hashlib
from pathlib import Path
stage=Path('.bench/stage2')
d=Path('.bench/4b')/sys.argv[1]/'bench'
inputs=(stage/'original.bin').read_bytes()
assert all((d/(x+'.bin')).read_bytes()==inputs for x in ('original','native','wasm'))
assert (d/'scores.json').read_bytes()==(stage/'scores.json').read_bytes()
print('fixture SHA256',hashlib.sha256(inputs).hexdigest())
raw=json.loads((d/'times.json').read_text())
cases=json.loads((d/'scores.json').read_text())
assert all(len(rows)==9 and all(len(r)==len(cases) for r in rows) for rows in raw.values())
med={name:[statistics.median(col)/1048576 for col in zip(*rows)] for name,rows in raw.items()}
print('| Case | PC | Original ns | Native ns | Wasm ns | Wasm / original | Ceiling ms |')
print('|---|---|---:|---:|---:|---:|---:|')
ratios={}
ceiling=4.360659
for i,(k,s) in enumerate(cases.items()):
    o,l,w=(med[x][i] for x in ('original','native','wasm'))
    r=ratios[k]=w/o
    print(f"| {k} | {s['ip']} | {o:.4f} | {l:.4f} | {w:.4f} | {r:.6f} | {r*ceiling:.4f} |")
worst=max(ratios,key=ratios.get)
r=ratios[worst]
print('slowest',worst,'ratio',r,'every ratio <= 5.73',r<=5.73,'ceiling',ceiling,'projected ms',r*ceiling,'limit 25','PASS' if r*ceiling<=25 else 'FAIL')
