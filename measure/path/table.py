"""Generate the review table across both PE and host samples."""
from read import *
print('| TID | Start | CPU | Off CPU | Wait APIs | Ready | Top sampled IPs (hits), * outside PE |')
print('|---:|---|---:|---:|---:|---:|---|')
for t in sorted(pre[2], key=int):
    cpu,ready,_=[b-a for a,b in zip(pre[2][t],post[2][t])]
    tid=int(t)
    counts=samples[tid].copy()
    for (ip,sym),n in external[tid].items():counts[ip]+=n
    hot=' '.join(f'{ip:08x}{"" if ip in samples[tid] else "*"}({n})' for ip,n in counts.most_common(3))
    intervals=[]
    for a,b in zip(tasks[tid],tasks[tid][1:]):
        if a.op not in (10,12,14,22,24,30,32) or b.op!=a.op+1:continue
        if a.time<end and b.time>start:
            intervals.append(min(end,b.time)-max(start,a.time))
    api=f'{sum(intervals)/scale:.4f}' if intervals else '—'
    top=f'`{hot}`' if hot else '—'
    print(f'| {tid} | {starts[tid]:08x} | {cpu/scale:.4f} | {(end-start-cpu)/scale:.4f} | {api} | {ready/scale:.4f} | {top} |')
