"""Correlate the guest worker CPU profile with Present and scheduler boundaries."""
import argparse
from bisect import bisect_right
from collections import Counter,defaultdict
import csv
import json
import re
import runpy
from pathlib import Path
from statistics import mean,median

ROOT=Path(__file__).resolve().parents[2]
phase1=runpy.run_path(str(Path(__file__).with_name('phase1.py')))
require=phase1['require']

def owners():
    # A grouped Wasm function can have several entries. Use the first
    # block's static owners and keep ambiguity visible in the output.
    table=[]
    with (ROOT/'.bench/4a/blocks.tsv').open() as f:
        for row in csv.DictReader(f,delimiter='\t'):
            table.append((int(row['start'],16),int(row['endExclusive'],16),row['owners']))
    table.sort()
    starts=[p[0] for p in table]
    def resolve(name):
        if not re.fullmatch('[bgr][0-9a-fA-F]{6,8}',name):return None
        pc=int(name[1:],16)
        i=bisect_right(starts,pc)-1
        if i<0 or pc>=table[i][1]:return 'unmapped'
        return table[i][2] or 'unowned'
    return resolve

def full_owners():
    # A single Wasm page can inline multiple functions. Retain every
    # candidate instead of assigning the entire page to the first block.
    base=0x401000
    pages=defaultdict(set)
    with (ROOT/'.bench/4a/blocks.tsv').open() as f:
        for row in csv.DictReader(f,delimiter='\t'):
            lo=(int(row['start'],16)-base)//256
            hi=(int(row['endExclusive'],16)-1-base)//256
            for index in range(lo,hi+1):
                pages[index].update((row['owners'] or 'unowned').split(','))
    def resolve(name):
        if re.fullmatch(r'(?:body|enter)\d+',name):
            return '%08x'%int(re.search(r'\d+',name)[0])
        if re.fullmatch(r'(?:page|slow)\d+',name):
            index=int(name[4:])
            return ','.join(sorted(pages[index])) or 'unmapped'
    return resolve

def merged(run):
    files=sorted(run.glob('worker.cpuprofile.*')) or [run/'worker.cpuprofile']
    out=dict(nodes=[],samples=[],timeDeltas=[])
    gaps=[]
    for path in files:
        part=json.loads(path.read_text())
        if not out['nodes']:
            out.update(startTime=part['startTime'],timestamps=part['timestamps'])
            last=out['startTime']
        else:
            gaps.append(part['startTime']-out['endTime'])
        base=len(out['nodes'])
        for node in part['nodes']:
            node['id']+=base
            if 'children' in node:node['children']=[i+base for i in node['children']]
            out['nodes'].append(node)
        if part['timeDeltas']:
            part['timeDeltas'][0]+=part['startTime']-last
            last+=sum(part['timeDeltas'])
        out['samples'].extend(i+base for i in part['samples'])
        out['timeDeltas'].extend(part['timeDeltas'])
        out['endTime']=part['endTime']
        for name in ('stop','stopped'):out['timestamps'][name]=part['timestamps'][name]
    require(len({r['id'] for r in out['nodes']})==len(out['nodes']),'ID collision')
    print(len(files),'profiles. Time between recordings (ms)',sum(gaps)/1000)
    return out

def read(path,full=False,*,budget=None):
    _,inputs=phase1['chrome'](path,full)
    unit='pageEntries' if full else 'blocks'
    streams=defaultdict(dict)
    run=path.with_suffix('')
    with (run/'phase1.tsv').open() as f:
        rows={int(row['frame']):row for row in csv.DictReader(f,delimiter='\t')}
    slow=set(sorted(rows,key=lambda n:float(rows[n]['wallMs']))[-50:])
    held_out=slow
    if budget is not None:
        held_out=slow.union(sorted(rows,key=lambda n:float(rows[n]['guestMs']))[-50:])
    first,last=min(rows)-1,max(rows)
    chunks=defaultdict(dict)
    for line in path.open():
        if not line.startswith('{'):continue
        r=json.loads(line)
        n=r.get('frame',0)
        if not first<=n<=last:continue
        event=r['event']
        if event=='residency':chunks[n][r['offset']]=r['spans']
        elif event in ('cost','threads'):streams[event][n]=r
    info=streams['threads']
    starts=[];ids=[]
    require(len(info)==1001,'Incomplete thread report')
    origin=info[first]['origin']
    results=[]
    for n in rows:
        t=info[n]
        require(t['origin']==origin and t['begin']==info[n-1]['end'],'Missing timeline')
        sample=[v for off,chunk in sorted(chunks[n].items()) for v in chunk]
        require(len(sample)==t['length'] and sample[0]==t['begin'],'Thread switches missing')
        starts.extend(sample[::2]);ids.extend(sample[1::2])
        times=[v or 0 for v in t['times']]
        before={tid:b for tid,b,*_ in info[n-1]['tasks']}
        blocks={tid:b-before.get(tid,0) for tid,b,*_ in t['tasks']}
        require(sum(blocks.values())==streams['cost'][n]['blocks'],'Missing blocks')
        require(abs(sum(times)-streams['cost'][n]['guestMs'])<0.001,'Missing guest time')
        record=dict(frame=n,slow=int(n in slow),wallMs=rows[n]['wallMs'],guestMs=rows[n]['guestMs'])
        for tid in sorted(blocks):
            record[f'ms{tid}']=times[tid] if tid<len(times) else 0
            record[f'{unit}{tid}']=blocks[tid]
        results.append(record)
    require(starts==sorted(starts),'Unordered thread activity')
    with (run/'threads.tsv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=results[-1],delimiter='\t')
        w.writeheader();w.writerows(results)
    for label in (0,1):
        items=[r for r in results if r['slow']==label]
        print('Slow' if label else 'Other',len(items),'intervals. Mean guest ms, million',unit)
        for tid in sorted(blocks):
            ms=mean(r.get(f'ms{tid}',0) for r in items)
            work=mean(r.get(f'{unit}{tid}',0) for r in items)/1e6
            if ms>=.01:print(tid,round(ms,3),round(work,4))
    profile=merged(run)
    stamps=profile['timestamps']
    start,stop=profile['startTime']/1000,profile['endTime']/1000
    for t,a,b in [(start,'start','started'),(stop,'stop','stopped')]:
        require(stamps[a]['mono']-1<=t<=stamps[b]['mono']+1,'Incompatible host clock')
    offsets=[x['epoch']-x['mono'] for x in stamps.values()]
    print('Clock offsets',offsets)
    require(max(offsets)-min(offsets)<5,'Host time discontinuity')
    # Choose a sub-ms alignment using only recorded thread IDs in the
    # warm, non-tail samples. Report agreement separately for the tail.
    delta=median(offsets)+.5-origin
    bounds=[info[n]['end'] for n in range(first,last+1)]
    require((start+delta)*1000<bounds[0]<bounds[-1]<(stop+delta)*1000,'Short profile')
    require(len(profile['samples'])==len(profile['timeDeltas']),'Missing sample times')
    nodes={r['id']:r for r in profile['nodes']}
    parents={k:r['id'] for r in nodes.values() for k in r.get('children',[])}
    def task(k):
        while k:
            name=nodes[k]['callFrame']['functionName']
            if name.startswith('guestThread') and name[11:].isdigit():return int(name[11:])
            k=parents.get(k)
        return 0
    by_node={k:task(k) for k in nodes}
    samples=[]
    us=profile['startTime']
    for k,dt in zip(profile['samples'],profile['timeDeltas']):
        us+=dt
        t=us+delta*1000
        if by_node[k] and bounds[0]<=t<bounds[-1]:
            samples.append((t,by_node[k],k))
    require(len(samples)>1000,'Missing labeled samples')
    def votes(correction):
        return sum(ids[bisect_right(starts,t+correction)-1]==tid for t,tid in training)
    training=[(t,tid) for t,tid,_ in samples[::9]
              if bounds[0]+3000<t<bounds[-1]-3000 and first+bisect_right(bounds,t) not in held_out]
    correction=max(range(-2500,2501,25),key=votes)
    print('Alignment adjustment us',correction)
    resolve=full_owners() if full else owners()
    counts=defaultdict(Counter);blocks_seen=defaultdict(Counter);agree=Counter();total=Counter()
    mapped={name:resolve(name) for name in {node['callFrame']['functionName'] for node in nodes.values()}}
    def enclosing(k):
        # Attribute an instruction helper to its nearest translated caller.
        # The sample is still counted only once, at its self frame.
        while k:
            owner=mapped.get(nodes[k]['callFrame']['functionName'])
            if owner:return owner
            k=parents.get(k)
    for t,tid,k in samples:
        t+=correction
        if not bounds[0]<=t<bounds[-1]:continue
        name=nodes[k]['callFrame']['functionName']
        frame=first+bisect_right(bounds,t)
        key=('slow' if frame in slow else 'other',tid)
        total[key]+=1
        match=ids[bisect_right(starts,t)-1]==tid
        agree[key]+=match
        if budget is not None:budget(frame,tid,name,enclosing(k),match)
        counts[key][mapped[name] or '['+name+']']+=1
        blocks_seen[key][name]+=1
    with (run/'hot.tsv').open('w') as f:
        w=csv.writer(f,delimiter='\t')
        w.writerow(('frames','tid','group','function','samples','threadSamples'))
        for key,count in sorted(total.items()):
            for group,counter in [('owner',counts[key]),('wasm',blocks_seen[key])]:
                for name,hits in counter.most_common():w.writerow([*key,group,name,hits,count])
            if count>=100:
                print(key,count,'samples, scheduler agreement',round(100*agree[key]/count,2),
                      'owners',counts[key].most_common(6),'functions',blocks_seen[key].most_common(5))
    for tid in (2,3):
        key=('slow',tid)
        require(total[key]>100 and agree[key]/total[key]>.9,'Weak slow frame attribution')
    return results,inputs

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('log',type=Path)
    cli.add_argument('--full',action='store_true')
    args=cli.parse_args()
    read(args.log,args.full)
