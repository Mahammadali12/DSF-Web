"""Check the two delivery paths and report the six warmed, paired drives."""
from pathlib import Path
from statistics import median
import argparse
import contextlib
import io
import json
import runpy

def load(name):
    return runpy.run_path(str(Path(__file__).with_name(name+'.py')))

phase1=load('phase1')
require=phase1['require']
order=load('phase2')['ORDER']
modules={'on':{'regions.wasm','regions.json','link.wasm'},
         'off':{'shader.wasm','shader.json','shader-link.wasm'}}
prefix='/build/x86/'
special={prefix+file for files in modules.values() for file in files}

def audit(path):
    label=path.stem
    variant=label.split('-')[1]
    on=variant=='on'
    with contextlib.redirect_stdout(io.StringIO()):
        stats,identity=phase1['chrome'](path)
    log=[json.loads(line) for line in path.read_text().splitlines() if line.startswith('{')]
    def one(kind):
        row,=[r for r in log if r['event']==kind]
        return row
    test=one('test')
    v=one('variant')
    require(v['on']==on and test['silentOutput'],'Variant or playback')
    entry=one('entry')
    require(entry['isolated'] and entry['shared'] and entry['staticBlocks']==281093,'Shared CPU')
    require(entry['cBlocks']==1200*on and entry['cCalls']==int(on),'Wrong overlay')
    files=one('files')['sha256']
    require(files.keys()&special=={prefix+f for f in modules[variant]},'Unexpected Wasm path')
    for needed in (prefix+'tuned.wasm','/worker/host.wasm','/worker/play-native.mjs','/build/dispatch.bin'):
        require(needed in files,needed)
    start=next(r['frame'] for r in log if r['event']=='pedal' and r['index']==0)+180
    end=start+1000
    cost={r['frame']:r for r in log if r['event']=='cost' and start<=r['frame']<=end}
    counters=[cost[n]['cCalls'] for n in range(start,end+1)]
    require(counters==sorted(counters),'Unexpected counter reset')
    calls=counters[-1]-counters[0]
    require(calls>0 if on else not any(counters),'No driving coverage or unexpected replacements')
    blocks=sum(cost[n]['blocks'] for n in range(start+1,end+1))
    times={r['frame']:r['time'] for r in log if r['event']=='frame'}
    progress=[r for r in log if r['event']=='progress' and start<=r['draw']['frame']<=end]
    for key in ('lookupBlocks','uploadBlocks','clearBlocks'):
        require(progress[-1][key]!=progress[0][key],key+' inactive')
    settings={r['hash'] for r in log if r['event']=='saved' and r['key'].endswith('graphics.ini')}
    require(len(settings)==1,'Graphics settings')
    row=dict(label=label,first=start,last=end,intervals=end-start,
             fps=1000000/(times[end]-times[start]),callsToRegions=calls,
             regionPercent=100*calls/blocks,medianP95=stats)
    return row,(identity,settings.pop(),v['base'],v['harness']),files,test['run']

def report(folder,partial):
    rows={}
    ids=set()
    digests={}
    inputs=set()
    for name in order:
        path=folder/(name+'.log')
        if partial and (not path.exists() or '"event": "files"' not in path.read_text()):break
        row,key,files,run=audit(path)
        require(run not in ids,'Repeated Chrome session')
        inputs.add(key)
        ids.add(run)
        for url,sha in files.items():
            filekey=url+('-'+name.split('-')[1] if url=='/worker/x86-worker.mjs' else '')
            require(digests.setdefault(filekey,sha)==sha,'Changed file '+filekey)
        rows[name]=row
        print(name,'wall, guest median/p95',*[round(x,3) for m in ('wallMs','guestMs') for x in row['medianP95'][m]],
              'FPS',round(row['fps'],3),'region calls',row['callsToRegions'],'%',round(row['regionPercent'],5))
    if partial and len(rows)!=6:return
    require(len(inputs)==1,'Inconsistent test configuration')
    (seed,fixture,device,pedals),graphics,base,harness=inputs.pop()
    summary={}
    for metric in ('wallMs','guestMs'):
        def values(arm):return [rows[f'{i}-{arm}']['medianP95'][metric] for i in range(1,4)]
        on,off=values('on'),values('off')
        pairs=[[100*(y-x)/x for x,y in zip(a,b)] for a,b in zip(on,off)]
        aggregate={arm:list(map(median,zip(*values(arm)))) for arm in ('on','off')}
        spread={arm:[100*(max(a)-min(a))/median(a) for a in zip(*values(arm))] for arm in ('on','off')}
        summary[metric]=dict(aggregate=aggregate,offMinusOnPercent=pairs,spreadPercent=spread)
        print(metric,summary[metric])
    result=dict(base=base,harness=harness,seed=seed,fixture=fixture,device=device,graphics=graphics,
                pedals=pedals,runs=list(rows.values()),summary=summary,sha256=digests)
    (folder/'comparison.json').write_text(json.dumps(result,indent=2)+'\n')

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder',type=Path)
    cli.add_argument('--partial',action='store_true')
    args=cli.parse_args()
    report(args.folder,args.partial)
