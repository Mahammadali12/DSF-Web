"""Audit a captured full-throttle stall and the file-only verification run."""
import json
from pathlib import Path
import sys

def check(condition, message):
    if not condition:
        raise ValueError(message)

def read(path, fixed):
    rows=[json.loads(line) for line in path.read_text().splitlines() if line.startswith('{')]
    def one(event):
        value,=[r for r in rows if r['event']==event]
        return value
    variant=one('variant')
    check(variant['stall'] and variant['revision'].startswith('9f3ca76'),'Wrong revision')
    check(variant.get('replayFix')==('b4bcd31' if fixed else None),'File override')
    test=one('test')
    check(test['mode']=='free' and not any(test[k] for k in ('instrumented','mute','lowDetail')),'Settings')
    check(one('audioOutput')['connected'] and one('entry')['tuned'],'Worker or audio')
    outcome=one('finished' if fixed else 'error')
    check(outcome['trace']==[[0,dict(kind='key',scan=200,vk=38,down=True)]],'Input mismatch')
    first=one('throttle')['frame']
    last=outcome['frame']
    frames=[r for r in rows if r['event']=='frame' and first<=r['frame']<=last]
    check([f['frame'] for f in frames]==list(range(first,last+1)),'Missing or duplicate Present')
    check(all(f['driving'] and f['draws']>0 for f in frames),'Non-driving Present')
    progress=[r for r in rows if r['event']=='progress' and first<=r['draw']['frame']<=last]
    def size(r):
        return dict(r['files']).get('dng.replay',0)
    print(path,len(frames),'Presents, last',frames[-1],'max replay',max(map(size,progress)))
    if fixed:
        check(not any(r['event']=='error' for r in rows),'Browser error')
        check(len(frames)==variant['frames']==outcome['world'],'Short verification')
        crossing=next(r['draw']['frame'] for r in progress if size(r)>2**24)
        check(crossing<last,'No later Present')
        print('First sample over 16 MiB',crossing,'subsequent Presents',last-crossing)
    else:
        stuck=[r for r in progress if r['draw']['frame']==last]
        check(outcome['message']=='No driving Present for 90s' and len(stuck)>1,'Missing stall')
        check(all(r['flags']==[0]*16 and size(r)==2**24 for r in stuck),'Queue or size')
        snap=next(r for r in stuck if r['pc']=='0x85aa96' and
                  {k for k,pc in r['trace']}=={'GetLastError','WriteFile'})
        check(path.with_suffix('').joinpath(str(last)+'.png').is_file(),'Missing last Present')
        print(len(stuck),'snapshots, additional calls',stuck[-1]['apiCalls']-stuck[0]['apiCalls'])
        print(snap['flags'],snap['trace'][-2:])
        for s in snap['states']:
            print(s['id'],s['state'],s['pc'],s.get('wait',''))
    return (one('seed'),one('fixture'),one('renderer')),one('files')['sha256']

if __name__=='__main__':
    before,a=read(Path(sys.argv[1]),False)
    after,b=read(Path(sys.argv[2]),True)
    check(before==after,'Save, fixture or renderer mismatch')
    changed={k for k in a.keys()&b.keys() if a[k]!=b[k]}
    only=a.keys()^b.keys()
    print('Changed',sorted(changed),'requested by only one run',sorted(only))
    check(changed=={'/runtime/files.mjs'},'Unexpected source difference')
    check(all(k.startswith('/build/cold-') and k.endswith('.wasm') for k in only),'Unexpected requests')
