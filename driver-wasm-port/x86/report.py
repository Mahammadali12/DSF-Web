"""Measure a continuous sequence of completed browser frames, including all stalls."""
import argparse
import csv
import runpy
import json
import math
from pathlib import Path
from statistics import mean

def sound_report(rows):
    audio=[x for x in rows if x['event']=='audio']
    sound=[x['sound'] for x in rows if x['event']=='progress' and 'sound' in x]
    result={}
    output=next((x for x in rows if x['event']=='audioOutput'),None)
    if output:result.update(muted=output['muted'],connected=output['connected'])
    if audio:
        result.update(audioReports=len(audio),workletPeak=max(x['peak'] for x in audio),
                      movieUnderruns=max(x['movieUnderruns'] for x in audio))
        if 'dsChecks' in audio[-1]:
            result.update(dsChecks=audio[-1]['dsChecks'],dsRepeats=audio[-1]['dsRepeats'])
    if sound:
        result.update(directSoundPeak=max(x['peak'] for x in sound),
                      pcmBytes=max(x.get('pcmBytes',0) for x in sound))
        if 'package' in sound[-1]:result['package']=sound[-1]['package']
    return result

def movie_report(path,rows,mode):
    events=[x for x in rows if x['event'] in
            ('movieOpen','moviePause','movieSeek','movieClose','storyTransition','finished','error','stalled')]
    closes={x['id']:x for x in events if x['event']=='movieClose'}
    def full(i):
        clip=closes.get(i)
        return bool(clip and clip['ordered'] and clip['frames']==clip['decoded']==clip['last'])
    # A guest-requested close during an in-engine transition and a full
    # file decode are different observations. Keep both in every report.
    audio=sound_report(rows)
    done=next((x for x in events if x['event']=='finished'),None)
    ok=bool(done and not any(x['event']=='error' for x in events))
    if mode=='story':ok=ok and done.get('postClose')==120
    if mode=='cinematic':ok=ok and full(3)
    print(path,json.dumps(dict(mode=mode,events=events,logoComplete=full(1),storyFileComplete=full(3),
                               testFinished=ok,audio=audio),indent=2))
    return ok

def summarize(path,gate=False,runs=None):
    rows=[json.loads(line) for line in path.read_text().splitlines() if line.startswith('{')]
    mode=next((x['mode'] for x in rows if x['event']=='test'),None)
    if not gate and mode in ('story','cinematic'):return movie_report(path,rows,mode)
    if any(x['event']=='error' for x in rows):raise ValueError('Browser error')
    throttle=next((x for x in rows if x['event']=='throttle'),None)
    if not throttle:raise ValueError('Missing accelerator input in '+str(path))
    start=throttle['frame']
    frames=sorted((x for x in rows if x['event']=='frame' and x['frame']>=start),key=lambda x:x['frame'])
    if len(frames)<2 or any(x['frame']!=start+i for i,x in enumerate(frames)):
        raise ValueError('Incomplete frame sequence')
    times=[b['time']-a['time'] for a,b in zip(frames,frames[1:])]
    if not all(math.isfinite(t) and t>0 for t in times):raise ValueError('Invalid frame times')
    end=frames[-1]['frame']
    gpu=[x['ms'] for x in rows if x['event']=='gpu' and start<=x['frame']<=end]
    progress=[x for x in rows if x['event']=='progress' and start<=x['draw']['frame']<=end]
    pct=lambda p:sorted(times)[math.ceil(len(times)*p)-1]
    result=dict(start=start,end=end,seconds=sum(times)/1000,fps=1000/mean(times),
        p95_ms=pct(.95),p99_ms=pct(.99),draws=mean(x['draws'] for x in frames),
        renderer_ms=mean(x['cpuMs'] for x in frames),gpu_ms=mean(gpu) if gpu else None,
        gpuSamples=len(gpu),intervals=len(times))
    if throttle.get('power'):result['startPower']=throttle['power']
    finish=next((x for x in rows if x['event']=='finished'),{})
    result['finished']=finish.get('frame')==end
    if finish.get('power'):result['endPower']=finish['power']
    if len(progress)>1:
        a,b=progress[0],progress[-1]
        count=b['draw']['frame']-a['draw']['frame']
        if count>0:
            result.update({k:(b[k]-a[k])/count for k in ['blocks','apiCalls','wasmMs','apiMs'] if k in a and k in b})
            for key in ('lookupBlocks','uploadBlocks','clearBlocks'):
                if key in a and key in b:result[key]=((b[key]-a[key])%2**32)/count
    saves=[x['hash'] for x in rows if x['event']=='saved' and x['key'].endswith('autosave.dat') and 'hash' in x]
    restored=[x['hash'] for x in rows if x['event']=='restored' and x['key'].endswith('autosave.dat')]
    result['saveReload']=bool(saves and restored and saves[-1]==restored[-1])
    result['saveRestart']=any(x['event']=='restartCheck' and x['matched'] for x in rows)
    dispatch=next((x for x in rows if x['event']=='dispatch'),None)
    if dispatch:
        window=dispatch['to']-dispatch['from']
        def per_frame(rows):
            return {key:round(n/window,2) for key,n in rows[:10]}
        result['dispatch']=dict(frames=window,perFrame=dispatch['total']/window,
            distinct=dispatch['distinct'],topPerFrame=per_frame(dispatch['top']),
            apisPerFrame=per_frame(dispatch['apis']))
    result['audio']=sound_report(rows)
    if mode in ('free','benchmark'):
        # The worklet reports a peak for each five-second window. Omit
        # the first window after throttle because it includes the selector.
        during=[]
        for x in rows[rows.index(throttle)+1:]:
            if x['event']=='finished':break
            if x['event']=='audio':during.append(x['peak'])
        result['audio']['drivingPeaks']=during[1:]
        reports=[x for x in rows[rows.index(throttle)+1:] if x['event']=='audio' and 'dsChecks' in x]
        if len(reports)>1:
            for key in ('dsChecks','dsRepeats'):
                result['audio']['driving'+key[0].upper()+key[1:]]=reports[-1][key]-reports[0][key]
    result['timing']=sum(times)>=300000 and len(times)>=9000 and result['fps']>=30 and pct(.95)<=33.3
    print(path,json.dumps(result,indent=2))
    if not gate:return True
    def receipt(kind):
        matches=[x for x in rows if x['event']==kind]
        if len(matches)!=1:raise ValueError('Expected one '+kind+' receipt')
        return matches[0]
    test=receipt('test')
    if test['mode']!='benchmark' or test['instrumented']:raise ValueError('Expected uninstrumented benchmark')
    entry=receipt('entry')
    renderer=receipt('renderer')
    if not (entry['isolated'] and entry['shared'] and entry['tuned'] and entry['entryBlocks']==1 and renderer['shared']):
        raise ValueError('Missing isolated translated worker or shared renderer')
    if (renderer['width'],renderer['height'])!=(960,540):raise ValueError('Wrong renderer dimensions')
    if runs is not None:
        if test['run'] in runs:raise ValueError('Repeated Chrome profile run')
        settings=(test['lowDetail'],test['mute'],receipt('seed')['hash'],receipt('fixture')['sha'],renderer['device'])
        if runs and settings not in runs.values():raise ValueError('Mismatched benchmark settings or profile seed')
        runs[test['run']]=settings
    folder=path.with_suffix('')
    if not folder.is_dir():raise ValueError('Missing shot directory '+str(folder))
    if not any(x['event']=='fixture' and x['mode']=='Free Drive' for x in rows):
        raise ValueError('Missing Free Drive fixture receipt')
    if not all(x.get('driving') for x in frames):raise ValueError('Missing driving frames')
    if not any(x['event']=='finished' and x.get('frame')==end for x in rows):
        raise ValueError('Missing final frame')
    (folder/'settings.json').write_text(json.dumps({'begin':1,'every':60,'offset':start}))
    with (folder/'frames.tsv').open('w') as f:
        writer=csv.writer(f,delimiter='\t')
        writer.writerow(['frame','time_ms','cpu_ms','draws','bytes'])
        for x in frames:writer.writerow([x[k] for k in ('frame','time','cpuMs','draws','bytes')])
    # The common report accepts a non-1 first frame for browser-only logs.
    audit=runpy.run_path(str(Path(__file__).parents[1]/'tools/drive-report.py'))
    return audit['report'](folder) and result['timing']

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('logs',type=Path,nargs='+')
    parser.add_argument('--gate',action='store_true',help='Require timing and visual checks on three Free Drive runs')
    args=parser.parse_args()
    if args.gate and (len(args.logs)!=3 or len({x.resolve() for x in args.logs})!=3):parser.error('Provide three distinct runs')
    runs={}
    results=[summarize(path,args.gate,runs) for path in args.logs]
    if not all(results):raise SystemExit(1)
