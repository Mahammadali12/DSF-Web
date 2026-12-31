import sys,json,csv,collections,struct
from pathlib import Path
from decimal import Decimal
d=Path('.bench')/sys.argv[1]
from paths import work as root
sites=list(csv.DictReader((root/'plan.tsv').open(),delimiter='\t'))
lookup=int(next(l for l in (root/'sites.h').read_text().splitlines() if l.startswith('#define LOOKUP')).split()[-1])
ranges=[tuple(int(n,16) for n in span.split('-')) for r in sites if int(r['pc'],16)==lookup for span in r['spans'].split(',')]
snap=d/('error.bin' if (d/'error.bin').exists() else 'diff.bin')
if snap.exists():
    totals=collections.Counter()
    data=snap.read_bytes()
    words=struct.iter_unpack('<4I',data[:-20] if snap.name=='error.bin' else data)
    frame,first,last,fail=next(words)
    print('snapshot',frame,'installed IDs',first,last,'failure',fail)
    for i,row in enumerate(sites):
        if not first<=i<=last:continue
        pc,path,started,done=next(words)
        assert pc==int(row['pc'],16) and path==int(row['fast'])
        print(row['pc'],'fast' if path else 'generic',started,done)
        totals['installed']+=1
        totals['executed']+=started>0
        totals['compared']+=done>0
        totals['fast' if path else 'generic']+=started
        totals['equal_calls']+=done
    print('totals',dict(totals))
    if fail:
        mismatch=struct.unpack_from('<5I',data,len(data)-20)
        print('first mismatch',*(f'{v:08x}' for v in mismatch))
        if fail==10:
            ref,lift=mismatch[-2:]
            print('FCW original=%04x lifted=%04x FSW original=%04x lifted=%04x XOR=%04x'%
                  (ref&65535,lift&65535,ref>>16,lift>>16,(ref^lift)>>16))
            print('status bits differing',[i for i in range(16) if (ref^lift)>>(16+i)&1])
if (d/'cpu.json').exists():
    cfg=json.loads((d/'cpu.json').read_text())
    pre,post=cfg['pre'],cfg['post']
    frames=cfg['end']-cfg['begin']
    scale=frames*1e6
    print('begin end pid',cfg['begin'],cfg['end'],cfg['pid'],'wall ms/f',(post[0]-pre[-1])/scale)
    print('tid CPU_ms/f lookup_samples lookup_period_ns lookup_sampled_ms/f')
    hits=collections.Counter()
    period=collections.Counter()
    for line in (d/'samples').open():
        tid,stamp,ns,ip,*_=line.split()
        if not pre[-1]<=int(Decimal(stamp[:-1])*10**9)<post[0]:continue
        if any(a<=int(ip,16)<b for a,b in ranges):
            hits[tid]+=1
            period[tid]+=int(ns)
    for tid in sorted(pre[2].keys()|post[2].keys()):
        if tid not in pre[2] or tid not in post[2]:
            print(tid,'incomplete');continue
        print(tid,'%.6f'%((post[2][tid][0]-pre[2][tid][0])/scale),hits[tid],period[tid],'%.6f'%(period[tid]/scale))
    print('process','%.6f'%((post[1]-pre[1])/scale),sum(hits.values()),sum(period.values()),'%.6f'%(sum(period.values())/scale))
