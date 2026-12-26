from read import *
print('frame range',cfg['begin']+1,cfg['end'],'leader',pid,'wall ms/f',(end-start)/scale,'outside interval',excluded)
print('thread changes',pre[2].keys() ^ post[2].keys(),'untracked',set(tasks)-set(map(int,pre[2])))
total=0
print('TID Start CPU/f offCPU/f ready/f PE nonPE top PCs(samples)')
for t in sorted(pre[2].keys() & post[2].keys(),key=int):
    cpu,ready,switches=[b-a for a,b in zip(pre[2][t],post[2][t])]
    total+=cpu
    tid=int(t); pcs=samples[tid]
    print(t,f'{starts[tid]:08x}',f'{cpu/scale:.6f} {(end-start-cpu)/scale:.6f} {ready/scale:.6f}',pcs.total(),external[tid].total(),*(f'{a:08x}({n})' for a,n in pcs.most_common(3)))
print('sum ms/f',total/scale,'clock ms/f bounds',(post[1]-pre[3])/scale,(post[3]-pre[1])/scale,'core equivalents',total/(end-start))
for t in sorted(tasks):
    e=[a for a in tasks[t] if start<=a.time<end]
    print(t,collections.Counter((a.op,hex(a.key) if a.op<30 else '-') for a in e if a.op%2==0).most_common(12),external[t].most_common(2))
print('creates',len(starts)-1,'nonleader tasks',len(pre[2])-1,'unmatched create',starts.keys()-set(map(int,pre[2])))
print('samples in PE',sum(c.total() for c in samples.values()),'outside PE',sum(c.total() for c in external.values()))
print('outside PE symbols',collections.Counter(a for c in external.values() for _,a in c.elements()).most_common(15))
print('process minus leader ms/f',(total-post[2][str(pid)][0]+pre[2][str(pid)][0])/scale)
with (d/'counts.tsv').open('w') as out:
    for t in sorted(pre[2],key=int):
        for a,n in samples[int(t)].most_common():print(t,hex(a),n,'Driver',file=out,sep='\t')
        for (a,s),n in external[int(t)].most_common():print(t,hex(a),n,s,file=out,sep='\t')
