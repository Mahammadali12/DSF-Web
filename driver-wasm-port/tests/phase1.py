"""Join every warmed driving interval to its guest and GPU records."""
import argparse
import ast
import csv
import json
import math
from pathlib import Path
from statistics import median
import runpy
from PIL import Image

def require(ok,message):
    if not ok:raise ValueError(message)

def stats(rows):
    results={}
    for name in rows[0]:
        if name=='frame':continue
        values=sorted(r[name] for r in rows)
        require(all(math.isfinite(v) and v>=0 for v in values),name)
        results[name]=[median(values),values[math.ceil(len(values)*.95)-1]]
    return results

def write(folder,rows):
    require(len(rows)==1000,'Expected 1000 consecutive driving intervals')
    with (folder/'phase1.tsv').open('w') as f:
        table=csv.DictWriter(f,fieldnames=rows[0],delimiter='\t')
        table.writeheader()
        table.writerows(rows)
    summary=stats(rows)
    (folder/'phase1.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(folder, '1000 intervals, median / p95')
    print('FPS',round(1000*len(rows)/sum(r['wallMs'] for r in rows),3))
    if 'blocks' in rows[0]:
        slow=sorted(rows,key=lambda r:r['wallMs'])[-50:]
        print('Slowest 50 intervals with >10M guest blocks',sum(r['blocks']>10000000 for r in slow))
    for k,(a,b) in summary.items():print(f'{k:16} {a:11.3f} {b:11.3f}')
    return summary

def compare(reports):
    """Keep every run and every interval. A nonzero range over zero fails."""
    failed=[]
    for metric in reports[0]:
        pair=[]
        for column,values in zip(('median','p95'),zip(*(s[metric] for s in reports))):
            width=max(values)-min(values)
            center=median(values)
            pct=0 if not width else 100*width/center if center else math.inf
            if pct>5:failed.append(f'{metric}.{column}')
            pair.append(round(pct,2))
        print(metric,'range / median %',*pair)
    if failed:raise SystemExit('Repeatability failed (>5%): '+', '.join(failed))
    print('Repeatability passed')

def chrome(path,full=False):
    log=[json.loads(s) for s in path.read_text().splitlines() if s.startswith('{')]
    def one(event):
        r,=[x for x in log if x['event']==event]
        return r
    require(not any(x['event'] in ('error','stalled','glError') for x in log),'Browser error')
    test=one('test')
    require(test['mode']=='phase1' and test['instrumented'] and not test['mute'] and not test['lowDetail'],'Settings')
    entry=one('entry')
    require(one('audioOutput')['connected'] and entry['shared'] and entry['isolated'],'Browser setup')
    require(test.get('full',False)==full,'Wrong test path')
    if full:
        require(entry.get('engine')=='whole' and not entry['tuned'] and len(entry['sha256'])==64,'Wrong full build')
    else:require(entry['tuned'],'Wrong path')
    renderer=one('renderer')
    require(renderer['shared'] and (renderer['width'],renderer['height'])==(960,540),'Wrong renderer')
    one('finished')
    pedals=sorted((x['index'],x['down'],x['frame']-x['index']) for x in log if x['event']=='pedal')
    anchor=pedals[0][2]
    expected=[0,120,300,360,540,600,780,840,1020,1080]
    require(pedals==[(n,i%2==0,anchor) for i,n in enumerate(expected)],'Pedal changes')
    require(anchor>=one('throttle')['frame'],'Missing throttle')
    first=anchor+180
    end=first+1000
    def indexed(kind):
        selected=[x for x in log if x['event']==kind and first<=x['frame']<=end]
        d={x['frame']:x for x in selected}
        require(len(d)==len(selected) and len(d)==1001,f'{kind} coverage {len(d)}/1001')
        return d
    frames,cost,gpu=map(indexed,['frame','cost','gpu'])
    audio=[r for r in log[log.index(frames[first]):log.index(frames[end])] if r['event']=='audio']
    require(audio and max(r['peak'] for r in audio)>0,'Silent drive')
    require(frames[first]['driving'] and frames[first]['draws']>0,'Invalid anchor')
    rows=[]
    for n in range(first+1,end+1):
        f,c=frames[n],cost[n]
        clock=c['clock']
        require(clock['fixed'] and clock['frames']==n and clock['ticks']==33300*n+clock['idle'],'Guest clock')
        require(f['driving'] and f['draws']==c['draws'] and f['draws']>0,'Invalid Present')
        rows.append(dict(frame=n,wallMs=f['time']-frames[n-1]['time'],guestMs=c['guestMs'],
            apiMs=c['apiMs'],serializeMs=c['serializeMs'],queueMs=c['queueMs'],renderMs=f['cpuMs'],
            gpuMs=gpu[n]['ms'],draws=f['draws'],calls=c['calls'],blocks=c['blocks'],
            idleMs=(clock['idle']-cost[n-1]['clock']['idle'])/1000))
    if full:
        for row in rows:row['pageEntries']=row.pop('blocks')
    folder=path.with_suffix('')
    screen=runpy.run_path(str(Path(__file__).with_name('phase0-compare.py')))['motion'](folder,first,end)
    print('warmup',anchor,first,'motion',screen)
    require(screen['passed'],'Motion check failed')
    seed=one('seed')['hash']
    return write(folder,rows), (seed,one('fixture')['sha'],renderer['device'],tuple(p[:2] for p in pedals))

def native(folder):
    log=folder.with_suffix('.log').read_text(errors='replace')
    config,seed=log.splitlines()[0].removeprefix('graphics ').split(' seed ')
    settings=ast.literal_eval(config)
    require(settings['VSync']==settings['PreciseVSync']=='0','Native VSync')
    require('[cpu] drawable 1280x720 swap 0' in log and '[sound] Wwise' in log,'Native settings or audio')
    device=next(s for s in log.splitlines() if s.startswith('[gl] '))
    if '[cpu] primed ' in log:
        count=int(log.split('[cpu] primed ')[1].split()[0])
        counts=[int(s.split()[-1]) for s in log.splitlines() if s.startswith('[cpu] programs at ')]
        require(count>0 and len(counts)==2 and counts[0]>=count,'Missing shader warmup')
        print('Programs primed / start / end',count,*counts)
    with (folder/'frames.tsv').open() as f:
        data=[{k:int(v) for k,v in r.items()} for r in csv.DictReader(f,delimiter='\t')]
    start=next(r['drive'] for r in data if r['drive'])
    measured=[r for r in data if start+180<=r['frame']<=start+1180]
    require(len(measured)==1001,'Short native run')
    require(all(not r['interval'] and r['draws']>0 and r['drive']==start for r in measured),'Native swap interval or draws')
    rows=[]
    for a,b in zip(measured,measured[1:]):
        require(b['frame']==a['frame']+1,'Native gap')
        rows.append(dict(frame=b['frame'],wallMs=(b['wall_ns']-a['wall_ns'])/1e6,
            gameCpuMs=(b['game_ns']-a['game_ns'])/1e6,renderCpuMs=(b['render_ns']-a['render_ns'])/1e6,
            draws=b['draws']))
    hits=shots=0
    for frame in range(start+180,start+1181):
        if frame%120:continue
        with Image.open(folder/f'shot-{frame}.ppm') as img:
            require(img.size==(1280,720),'Unexpected native resolution')
            shots+=1
            hits+=sum(r>205 and 105<g<215 and b<95 for r,g,b in img.crop((978,628,1175,655)).getdata())>500
    print('native start',start,'HUD',hits,shots)
    require(shots and hits>=shots*.9,'Native HUD')
    print('Intervals under 1/60 s',sum(r['wallMs']<1000/60 for r in rows))
    return write(folder,rows),(seed,tuple(sorted(settings.items())),device)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths',type=Path,nargs='+')
    parser.add_argument('--native',action='store_true')
    parser.add_argument('--full',action='store_true')
    args=parser.parse_args()
    if args.full and args.native:parser.error('Choose one execution path')
    if args.native:
        results=[native(p) for p in args.paths]
    else:
        results=[chrome(p,args.full) for p in args.paths]
    require(len(set(x[1] for x in results))==1,'Inconsistent inputs')
    reports=[s for s,_ in results]
    if args.native and len(reports)==3:
        cpu=median(r['gameCpuMs'][1] for r in reports)
        print('Median game process p95 and provisional 33.3 ms budget ratio',cpu,33.3/cpu)
    if len(reports)==3:compare(reports)
