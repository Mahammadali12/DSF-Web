"""Reconstruct measured dependencies by handle and interval, never by CPU rank."""
from read import *
import csv,statistics
present,=set(e.tid for e in events if e.op==2)
def pairs(t):
    for a,b in zip(tasks[t],tasks[t][1:]):
        if a.op in (10,12,14,22,24,30,32):
            assert b.op==a.op+1 and b.key==a.key
            yield a,b
signals=collections.defaultdict(list)
for e in events:
    if e.op in (16,18):signals[e.key].append(e)
def source(a,b):
    return [s for s in signals[a.key] if a.time<s.time<b.time and s.tid!=a.tid]
edges=collections.defaultdict(list)
for tid in tasks:
    for a,b in pairs(tid):
        if a.op==10 and a.arg and start<=a.time<end:
            sig=source(a,b)
            k=(a.tid,hex(a.key),tuple(e.tid for e in sig))
            edges[k].append(min(end,b.time)-a.time)
for k,v in edges.items():print('waiter/handle/releasers',k,'count',len(v),'wall ms/frame',sum(v)/scale)
# Align to successful input returns, avoiding the profiler setup stall at
# BEGIN and excluding END, whose reply is held for the second snapshot.
bounds=[e for e in tasks[present] if e.op==2 and cfg['begin']<=e.key<cfg['end']]
assert len(bounds)==frames
rows=[]
for x,y in zip(bounds,bounds[1:]):
    row=dict(frame=y.key,wall=y.time-x.time,presentCPU=y.cpu-x.cpu,
             leaderWall=0,workerWall=0,writeWall=0,replyWall=0,pollWall=0,
             apiCPU=0,producerWindow=0)
    tailCPU=0
    for a,b in pairs(present):
        if not x.time<a.time<y.time:continue
        row['apiCPU']+=b.cpu-a.cpu
        dt=b.time-a.time
        if a.op==10 and a.arg:
            s,=source(a,b)
            field='leader' if s.tid==pid else 'worker'
            assert field not in row
            row[field]=s.tid
            row[field+'Wall']+=dt
            # Count the entire critical prefix once, including producer
            # work overlapping Present before the last wait began.
            row['producerWindow']=b.time-x.time
            tailStart=b.cpu
        else:
            row[{10:'pollWall',30:'writeWall',32:'replyWall'}[a.op]]+=dt
            if a.op in (30,32):
                assert 'worker' in row
                tailCPU+=b.cpu-a.cpu
    assert row['leader']==pid and row['worker']!=present
    row['activeCPU']=row['presentCPU']-row['apiCPU']
    row['tailCPU']=y.cpu-tailStart-tailCPU
    row['pathCeiling']=row['tailCPU']+row['producerWindow']
    rows.append(row)
with (d/'dependencies.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]))
    w.writeheader();w.writerows(rows)
print('Present',present,'reply-to-reply frames',rows[0]['frame'],rows[-1]['frame'],'count',len(rows))
for key in rows[0]:
    if key not in ('frame','leader','worker'):
        print(key,'ms/f',statistics.mean(r[key] for r in rows)/1e6)
print('worker releases',dict(collections.Counter(r['worker'] for r in rows)))
