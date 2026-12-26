from pathlib import Path
import collections, sys, re, struct, json
from decimal import Decimal
d=Path('.bench')/sys.argv[1]
cfg=json.loads((d/'cpu.json').read_text())
pid=cfg['pid']
pre,post=cfg['pre'],cfg['post']
start,end=pre[-1],post[0]
frames=cfg['end']-cfg['begin']
scale=1e6*frames
log=(d/'run.log').read_text()
base,size,entry_rva=[int(x,16) for x in re.search(r'imagebase=(\w+) size=(\w+) entry=(\w+)',log).groups()]
starts={int(t):int(a,16) for t,a in re.findall(r'tid=(\d+) start=(\w+)',log)}
entry=base+entry_rva
assert entry==int(re.search(r'jumping to entry point (\w+)',log)[1],16)
starts[pid]=entry
Event=collections.namedtuple('Event','time cpu tid op key pc arg')
events=sorted(Event(*e) for e in struct.iter_unpack('<QQ5I',(d/'events.bin').read_bytes()))
tasks=collections.defaultdict(list)
for e in events:tasks[e.tid].append(e)
samples=collections.defaultdict(collections.Counter)
external=collections.defaultdict(collections.Counter)
excluded=0
for line in (d/'samples').read_text().splitlines():
    tid,stamp,addr,sym,*_=line.split()
    stamp=int(Decimal(stamp[:-1])*10**9)
    if not start<=stamp<end:excluded+=1;continue
    ip=int(addr,16)
    if base<=ip<base+size:samples[int(tid)][ip]+=1
    else:external[int(tid)][(ip,sym)]+=1
