"""Export all browser samples, including any invalid runs. Score only accepted sets."""
from pathlib import Path
import csv,json,statistics
import os
d=Path('.bench')/os.getenv('BUILD','lights2')
out=Path(__file__).resolve().parent
if d.name!='lights2':out=d
def read(path):return json.loads(path.read_text())
with (out/'timings.csv').open('w') as f:
    log=csv.writer(f,lineterminator='\n')
    log.writerow('attempt,valid,frame,active_ms,interval_ms,tick_ms,guest_ms,gl_ms,verify_ms,focus,visibility,canvas_hit'.split(','))
    for p in sorted(d.glob('trial*-web-*.json')):
        r=read(p)
        valid=not p.with_suffix('.invalid').exists()
        if not valid:print('INVALID',p.stem,p.with_suffix('.invalid').read_text())
        if valid:assert len(r['samples'])==len(r['split'])==120
        for i,((a,t),(gl,tick,focus,state)) in enumerate(zip(r.get('samples',[]),r.get('split',[]))):
            webfast='-fast-' in p.stem
            log.writerow([p.stem,int(valid),i,a,t,tick,tick-gl if webfast else '',
                          gl if webfast else '',a-tick,int(focus),state,int(r['sight']['frames'][12+i][3])])
print('trial original_ms native_ms direct_ms fast_ms native/orig fast/orig fast/direct GL_ms guest_ms verify_ms p95_ms max_ms')
for k in range(1,4):
    o,n,w,x=[read(d/f'trial{k}-{s}.result') for s in ('win-original','win-fast','web-direct','web-fast')]
    assert n['paths']==x['paths']
    a=x['active']
    assert abs(x['guest']+x['gl']+x['verify']-a)<1e-6
    print(k,*('%.5f'%v for v in [o['wall'],n['wall'],w['active'],a,n['wall']/o['wall'],
           a/o['wall'],a/w['active'],x['gl'],x['guest'],x['verify'],x['p95'],x['peak']]))
    print('  p95/active ratio checks',x['p95']<=33.3,a/o['wall']<=5,
          'strict dispatcher share %.5f%%'%(100*(1-x['paths'][1]/x['paths'][0])))
print('invalid attempts',len(list(d.glob('trial*.invalid'))))
# Cross-check raw captures against the persisted accepted results.
import re
with (out/'visibility.csv').open('w') as f:
    log=csv.writer(f,lineterminator='\n')
    log.writerow('attempt,first_ms,last_ms,samples,focused,visible,overlap_samples,obscured_events,focus_out,max_gap_ms'.split(','))
    for p in sorted(d.glob('trial*.result')):
        result=read(p)
        label=result['label']
        if '-web-' in label:
            r=read(d/(label+'.json'))
            start,end=[r['sight']['frames'][i][0] for i in (12,-1)]
            assert result['p95']==sorted(a[1] for a in r['samples'])[113]
            assert result['active']==statistics.fmean(a[0] for a in r['samples'])
        else:
            text=(d/(label+'.log')).read_text()
            a,b,c,e=map(int,re.search(r'^CLOCK (.+)$',text,re.M)[1].split())
            start,end=[(q-116444736000000000)/10000 for q in ((a<<32)+b,(c<<32)+e)]
            ticks,hz=map(int,re.search(r'^BENCH (.+)$',text,re.M)[1].split()[-2:])
            assert result['wall']==1000*ticks/(120*hz)
        with (d/(label+'.x11')).open() as x:
            rows=[list(map(float,r)) for r in list(csv.reader(x))[1:] if start<=float(r[0])<=end]
        times=[start]+[r[0] for r in rows]+[end]
        gap=max(y-x for x,y in zip(times,times[1:]))
        assert rows and gap<=100 and all(r[1:]==[1,1,0,0,0] for r in rows)
        log.writerow([label,start,end,len(rows),*[int(sum(c)) for c in list(zip(*rows))[1:]],round(gap,3)])
