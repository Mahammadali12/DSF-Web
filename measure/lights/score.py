"""Post-hoc comparison only. This file is never imported by the translator."""
from pathlib import Path
import json,re,hashlib
import sys
d=Path(sys.argv[1]) if len(sys.argv)>1 else Path('.bench/lights')
pred=(d/'predictions.json').read_bytes()
print('prediction SHA256',hashlib.sha256(pred).hexdigest())
report=json.loads(pred)
assert report['sha256']==hashlib.sha256((d/'blind/lights.exe').read_bytes()).hexdigest()
observed={int(s,16) for s in report['functions']}
text=(d/'oracle/lights.map').read_text()
sections=set(re.findall(r'^ (\w+):\w+ +\w+H +\S+ +CODE\s*$',text,re.M))
# lld-link lists code symbols in both public and static tables without 'f'
# markers on non-debug COFF. Include all object symbols in CODE sections.
truth={int(pc,16):name for sec,name,pc in re.findall(
    r'^ (\w+):\w+ +(\S+) +([0-9a-fA-F]+) +.*\.o\s*$',text,re.M) if sec in sections}
assert sections and truth
print('map',len(truth),'found',len(observed&truth.keys()),'missed',len(truth.keys()-observed),'false',len(observed-truth.keys()))
for p in sorted(observed|truth.keys()):
    print(hex(p),truth.get(p,'FALSE'),','.join(report['functions'].get(hex(p),['MISSED'])))
