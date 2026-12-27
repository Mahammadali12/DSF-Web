"""Check path attribution against the router and the full-image object flags."""
from pathlib import Path
import csv,shlex,re,hashlib
root=Path('.bench/4b/sites')
link=shlex.split((root/'native/link.log').read_text().splitlines()[0])
table=(root/'table.c').read_text()
base=int(re.search(r'first=(\d+)u',table)[1])
flags=shlex.split((root/'native/runtime.log').read_text().splitlines()[0])
flags=flags[:flags.index('-c')]
h=hashlib.sha256()
n=0
for obj in link:
    if not obj.endswith('.o') or Path(obj).stem in ('runtime','unwind'):continue
    o=Path(obj)
    cmd=shlex.split(o.with_suffix('.log').read_text().splitlines()[0])
    assert flags==cmd[:cmd.index('-c')]
    h.update(o.read_bytes())
    n+=1
print(n,'B objects in link order',h.hexdigest())
print(*flags)
with Path('.bench/d/plan.tsv').open() as f:
    for site in csv.DictReader(f,delimiter='\t'):
        pc=int(site['pc'],16)
        page=(pc-base)//256
        assert f'[{page}]=page{page},' in table
        src=(root/f'code{page//100:04}.c').read_text()
        fn=next(line for line in src.splitlines() if line.startswith(f'int page{page}(Thread*t){{'))
        guard=f'if(c->eip=={pc}u)return body{pc}(t);'
        assert (guard in fn)==bool(int(site['fast']))
        assert 'switch(c->eip&255u)' in fn or f'return slow{page}(t)' in fn
        print(site['pc'],page,'body' if guard in fn else 'switch')
