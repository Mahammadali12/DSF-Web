"""Post-hoc operation counts. No names or profile data supplied to the translator."""
from pathlib import Path
from collections import Counter
from bisect import bisect_right
import sys,json,pefile
from iced_x86 import Decoder,FlowControl as F
d=Path('.bench')/sys.argv[1]
pe=pefile.PE(str(d/'blind/lights.exe'))
sec=pe.sections[0]
ins={i.ip:i for i in Decoder(32,sec.get_data()[:sec.Misc_VirtualSize],
                            ip=pe.OPTIONAL_HEADER.ImageBase+sec.VirtualAddress)}
names={int(r.split()[0],16):r.split()[1] for r in (d/'score.txt').read_text().splitlines()[2:]}
roots=sorted(names)
fused={int(r.split()[0],16) for r in (d/'fast/fused.tsv').read_text().splitlines()[1:]}
for label in sys.argv[2:] or ['browser-fast','counts']:
    r=json.loads((d/(label+'.json')).read_text())
    total=Counter()
    calls=Counter()
    by=Counter()
    for row in r['output']:
        if row.startswith('PATHS '):guest,relaxed,imports=map(int,row.split()[1:])
        if not row.startswith(('X87 ','TO ','FROM ')):continue
        kind,p,*nums=row.split()
        pc=int(p,16)
        n=int(nums[0])
        if kind=='X87':
            name=names[roots[bisect_right(roots,pc)-1]]
            assert str(ins[pc]).startswith('f')
            for path,value in zip(('strict','relaxed'),map(int,nums)):
                total[path]+=value
                by[name,path]+=value
        elif kind=='TO':calls[names[pc]]+=n
        elif pc==0:total['entry or callback']+=n
        elif ins[pc].flow_control==F.CALL:
            total['static']+=n
            if ins[pc].near_branch_target in fused:total['to fused']+=n
        else:total['dynamic']+=n
    assert calls.total()==guest==total['static']+total['entry or callback']+total['dynamic']
    print(label,dict(total),'fast x87 %.6f%%'%(100*total['relaxed']/(total['relaxed']+total['strict'])))
    print('target counts',calls.most_common(15))
    print('top x87',by.most_common(15))
