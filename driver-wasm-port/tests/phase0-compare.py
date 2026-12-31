"""Validate and summarize the alternating Phase 0 series. Times are milliseconds."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import runpy
import statistics
from PIL import Image, ImageChops

pair = runpy.run_path(str(Path(__file__).with_name('phase0-pairs.py')))
REVS, git = pair['REVS'], pair['git']

def require(ok, problem):
    if not ok:
        raise ValueError(problem)

def p95(times):
    return sorted(times)[math.ceil(.95*len(times))-1]

def workload(rows, first, frames, times):
    # The scheduler publishes cumulative counters about every two seconds.
    # These observations diagnose the tail, never remove frames from it.
    progress=[r for r in rows if r['event']=='progress' and first<=r['draw']['frame']<=first+1000]
    stamps={f['frame']:f['time'] for f in frames}
    high=[]
    samples=[]
    for a,b in zip(progress,progress[1:]):
        start,end=a['draw']['frame'],b['draw']['frame']
        if end<=start:continue
        work=sum(b['threads'][1:3])-sum(a['threads'][1:3])
        rate=work/(end-start)
        if rate>=1e6:high.append((start-first,end-first))
        samples.append((rate,(stamps[end]-stamps[start])/(end-start)))
    require(samples,'No scheduler samples')
    def group(busy):
        return [ms for rate,ms in samples if (rate>=1e6)==busy]
    worst=set(sorted(range(len(times)),key=times.__getitem__)[-50:])
    high_indices={i for a,b in high for i in range(a,b)}
    return dict(firstHeavy=high[0] if high else None,heavyIntervals=sum(b-a for a,b in high),
                worst50InHeavy=len(worst & high_indices),
                worst50InLast200=sum(i>=800 for i in worst),
                heavyMeanMs=statistics.mean(group(True)) if group(True) else None,
                otherMeanMs=statistics.mean(group(False)) if group(False) else None,
                p95First120Presents=p95(times[:119]),p95First800=p95(times[:800]),p95Last200=p95(times[800:]),
                renderP95=p95([f['cpuMs'] for f in frames[1:]]))

def motion(folder, first, last):
    # Match the existing tools/drive-report.py motion and HUD screen.
    previous = None
    shots = hud = longest = static = 0
    for n in range((first+59)//60*60, last+1, 60):
        with Image.open(folder/f'{n}.png') as im:
            require(im.size == (960,540), 'Wrong screenshot size')
            shots += 1
            mph = im.crop((861,453,885,467)).convert('L').load()
            hud += sum(abs(mph[x,y]-mph[x+1,y]) for x in range(23) for y in range(14)) > 4000
            area = im.crop((426,34,533,95)).convert('L')
            if previous is not None:
                delta = sum(ImageChops.difference(previous,area).histogram()[30:])
                static = static+1 if delta < 900 else 0
                longest = max(longest,static)
            previous = area
    return dict(shots=shots,hud=hud,longestLowMotion=longest,
                passed=shots>1 and hud>=shots*.9 and longest<3)

def read(path):
    rows=[json.loads(s) for s in path.read_text().splitlines() if s.startswith('{')]
    def one(key):
        results=[r for r in rows if r['event']==key]
        require(len(results)==1, f'{path} expected one {key}')
        return results[0]
    variant, test = one('variant'), one('test')
    label=variant['label']
    require(variant['revision']==REVS[label] and variant['frames']==1001,'Wrong worker or length')
    require(test['mode']=='free' and not any(test[k] for k in ('lowDetail','mute','instrumented')), 'Unexpected settings')
    require(not any(r['event'] in ('error','glError','stalled','saveError') for r in rows),'Run reported errors')
    entry=one('entry')
    require(all(entry[k] for k in ('isolated','shared','tuned','cCalls')), 'Different guest')
    renderer=one('renderer')
    require(renderer['shared'] and (renderer['width'],renderer['height'])==(960,540),'Different WebGL settings')
    audio=one('audioOutput')
    require(audio['connected'] and not audio['muted'], 'Audio disabled')
    throttle, finish=one('throttle'),one('finished')
    trace=finish['trace']
    require(trace==[[frame,dict(kind='key',scan=200,vk=38,down=down)] for frame,down in pair['TRACE']],
            'Unexpected input trace '+str(trace))
    first,last=throttle['frame'],finish['frame']
    require(last-first==1000 and finish['world']==1001,'Incomplete run')
    frames=sorted((r for r in rows if r['event']=='frame' and r['frame']>=first),key=lambda r:r['frame'])
    require([r['frame'] for r in frames]==list(range(first,last+1)), 'Duplicate, missing or extra Present')
    require(all(r['driving'] and r['draws']>0 for r in frames),'Non-driving frame')
    times=[b['time']-a['time'] for a,b in zip(frames,frames[1:])]
    require(all(math.isfinite(t) and t>0 for t in times),'Invalid timestamps')
    audios=[r['peak'] for r in rows[rows.index(throttle)+1:rows.index(finish)] if r['event']=='audio'][1:]
    require(audios and max(audios)>0, 'No driving audio')
    files=one('files')['sha256']
    for url in ['/worker/play-native.mjs','/worker/renderer-worker.mjs','/worker/shared.mjs','/worker/x86-worker.mjs']:
        expected=git('show',variant['revision']+':driver-wasm-port'+url)
        require(hashlib.sha256(expected).hexdigest()==files[url],'Worker mismatch '+url)
    # host.mjs resolves its Wasm relative to the /worker/ alias in server.py.
    for name in ('build/x86/tuned','build/x86/link','build/x86/regions','worker/host','build/renderer/movies'):
        require('/'+name+'.wasm' in files,'Missing '+name)
    graphics=next(r['hash'] for r in rows if r['event']=='saved' and r['key'].endswith('graphics.ini'))
    settings=dict(device=renderer['device'],seed=one('seed')['hash'],fixture=one('fixture')['sha'],
                  graphics=graphics,trace=trace,harness=variant['harness'])
    stats=dict(name=path.stem,revision=variant['revision'],first=first,last=last,presents=len(frames),
               intervals=len(times),median=statistics.median(times),p95=p95(times),
               fps=1000/statistics.mean(times),seconds=sum(times)/1000,draws=statistics.mean(r['draws'] for r in frames),
               motion=motion(path.with_suffix(''),first,last),audioWindows=len(audios),peak=max(audios),
               workload=workload(rows,first,frames,times),
               startPower=throttle['power'],endPower=finish['power'],logSHA256=hashlib.sha256(path.read_bytes()).hexdigest())
    return test['run'],settings,files,stats

def compare(root, partial, midpoint):
    runs=set()
    common={}
    results=[]
    settings=None
    versions={}
    for i in range(1,4):
        for label in REVS:
            path=root/f'{i}-{label}.log'
            if partial and (not path.exists() or '"event": "files"' not in path.read_text()):
                return results
            run,opts,files,stats=read(path)
            require(run not in runs, 'Reused Chrome run')
            runs.add(run)
            if settings is None:settings=opts
            require(settings==opts,'Mismatched fixture, input, renderer, graphics or harness')
            for url,h in files.items():
                if url in ('/worker/play-native.mjs','/worker/renderer-worker.mjs','/worker/shared.mjs'):
                    versions.setdefault(label,{})[url]=h
                else:
                    require(common.setdefault(url,h)==h,'Changed asset '+url)
            stats['coldModules']=sorted(url for url in files if '/cold-' in url)
            results.append(stats)
            print(path.stem, 'median %.3f p95 %.3f FPS %.3f'%(stats['median'],stats['p95'],stats['fps']),
                  stats['motion'],flush=True)
    require(len(runs)==6,'Missing comparisons')
    print('medians across runs')
    for k,label in enumerate(REVS):
        print(label, {name:round(statistics.median(r[name] for r in results[k::2]),3)
                      for name in ('median','p95','fps')})
    summary=dict(settings=settings,assets=common,workers=versions,results=results)
    if midpoint:
        REVS['midpoint']=git('rev-list','--bisect',REVS['after'],'^'+REVS['before']).decode().strip()
        run,opts,files,stats=read(midpoint)
        require(run not in runs,'Reused midpoint profile')
        stats['harness']=opts.pop('harness')
        require(opts=={k:v for k,v in settings.items() if k!='harness'},'Different midpoint settings')
        expected={**common,**versions['before']}
        require(all(expected.get(k)==v for k,v in files.items()),'Different midpoint payload')
        stats['coldModules']=sorted(url for url in files if '/cold-' in url)
        summary['midpoint']=stats
        print('midpoint median %.3f p95 %.3f FPS %.3f'%(stats['median'],stats['p95'],stats['fps']),
              stats['motion'],stats['workload'])
        require(stats['motion']['passed'],'Midpoint motion check failed')
    (root/'comparison.json').write_text(json.dumps(summary,indent=2)+'\n')
    require(all(r['motion']['passed'] for r in results),'Motion check failed. Inspect screenshots.')
    return results

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--partial',action='store_true')
    parser.add_argument('--midpoint',type=Path)
    args=parser.parse_args()
    compare(args.root,args.partial,args.midpoint)
