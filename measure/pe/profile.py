"""Compare inclusive integration intervals to elapsed time in the trace build."""
from trials import d
import statistics
log=(d/'integrate.log').read_text().splitlines()
for line in (d/'speed.log').read_text().splitlines():
    if 'profile wall' not in line:continue
    mode=line.split()[0]
    wall=list(map(int,line.split()[4:]))
    lanes=[[],[]]
    for row in log:
        _,lane,cw,steps,seed,t= row.split()
        if int(cw)==(127 if mode=='single' else 639):
            assert (steps,seed)==('128','1234')
            lanes[int(lane)].append(int(t))
    assert len(lanes[0])==len(lanes[1])==len(wall)==8
    fractions=[max(a,b)/t for a,b,t in zip(*lanes,wall,strict=True)]
    assert max(fractions)<=1
    print(mode,'integration median share %.2f%%'%(100*statistics.median(fractions[1:])))
