"""Account for the measured blocking chain and apply original-code ratios."""
from read import *
import csv, statistics
stage=Path(sys.argv[2]) if len(sys.argv)>2 else Path('.bench/stage2')
raw=json.loads((stage/'times.json').read_text())
scores=json.loads((stage/'scores.json').read_text())
deps=list(csv.DictReader((d/'dependencies.csv').open()))
present,=set(e.tid for e in events if e.op==2)
replies={e.key:e for e in tasks[present] if e.op==2}
rows=[]
for dep in deps:
    r={k:int(v) for k,v in dep.items()}
    x,y=[replies[r['frame']+i] for i in (-1,0)]
    def region(t):return [a for a in tasks[t] if x.time<a.time<y.time]
    waits=[e for e in region(present) if e.op in (10,11) and e.arg]
    la,lb,wa,wb=waits
    leader,=[e for e in region(pid) if e.op==18 and e.key==la.key and la.time<e.time<lb.time]
    release,=[e for e in region(r['worker']) if e.op==18 and e.key==wa.key and wa.time<e.time<wb.time]
    seq=tasks[release.tid]
    i=seq.index(release)
    sleep,wake=seq[i-2:i]
    assert (sleep.op,wake.op)==(12,13) and wake.key==sleep.key==1
    seq=tasks[pid]
    resume=seq[seq.index(leader)-1]
    assert resume.op==11 and resume.arg and resume.time>x.time
    # Charge both short handoffs even if concurrent. Use clock deltas,
    # excluding sleep, blocking waits, and socket CPU. Includes shim cost.
    a=wa.cpu-x.cpu-(lb.cpu-la.cpu)
    b=leader.cpu-resume.cpu
    c=release.cpu-wake.cpu
    rows.append(dict(frame=y.key,worker=release.tid,releasePC=hex(release.pc),
         sleepPC=hex(wake.pc),sleepStartedBeforeReply=int(sleep.time<x.time),
         sleepOverlap=max(0,min(wake.time,wb.time)-max(sleep.time,wa.time)),
         presentBefore=a,leaderCPU=b,workerCPU=c,presentAfter=r['tailCPU'],
         chainCPU=a+b+c+r['tailCPU'],ceiling=r['pathCeiling']))
with (stage/'chain.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
print('worker signatures',collections.Counter((r['worker'],r['sleepPC'],r['releasePC']) for r in rows))
print('sleep already in progress',sum(r['sleepStartedBeforeReply'] for r in rows),'of',len(rows))
def mean(k):return statistics.mean(r[k] for r in rows)/1e6
for k in list(rows[0])[5:]:print(k,'ms/f',mean(k))
def thread_cpu(t):
    return (post[2][str(t)][0]-pre[2][str(t)][0])/scale
serial=thread_cpu(pid)+thread_cpu(present)+mean('workerCPU')
print('serialized ms/f',serial,'main',thread_cpu(pid),'Present',thread_cpu(present),'releasing worker',mean('workerCPU'))
print('case IP allHits presentHits original_ns lifted_ns wasm_ns W/O W/L chain_ms ceiling_ms serialized_ms')
med={k:[statistics.median(arr)/1048576 for arr in zip(*v,strict=True)] for k,v in raw.items()}
ratios=[]
for j,(name,s) in enumerate(scores.items()):
    o,l,w=(med[k][j] for k in ('original','native','wasm'))
    ratio=w/o
    ratios.append(ratio)
    print(name,s['ip'],s['samples'],s['present'],*(f'{a:.6f}' for a in (o,l,w,ratio,w/l,mean('chainCPU')*ratio,mean('ceiling')*ratio,serial*ratio)))
print('PE coverage',sum(s['samples'] for s in scores.values()),sum(v.total() for v in samples.values()),
      'Present',sum(s['present'] for s in scores.values()),samples[present].total())
for label,ratio in [('equal calls',sum(med['wasm'])/sum(med['original'])),('slowest measured',max(ratios))]:
    print(label,'W/O',ratio,'chain ms',mean('chainCPU')*ratio,'ceiling ms',mean('ceiling')*ratio,'serialized ms',serial*ratio)
print('ceiling break-even W/O',25/mean('ceiling'))

if len(sys.argv)>2:
    assert (stage/'chain.csv').read_bytes()==Path('.bench/stage2/chain.csv').read_bytes()
    assert (stage/'wasm.bin').read_bytes()==Path('.bench/stage2/original.bin').read_bytes()
    worst=max(ratios)
    print('same Stage 2 chain and fixture snapshots verified')
    print('4b.1 chain gate', 'PASS' if mean('chainCPU')*worst<=25 else 'FAIL',
          'limit ms 25, slowest case', list(scores)[ratios.index(worst)],
          'chain ms',mean('chainCPU')*worst,'ceiling ms',mean('ceiling')*worst,'serialized ms',serial*worst)
