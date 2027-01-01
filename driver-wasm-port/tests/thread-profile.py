"""Record thread residency and DevTools CPU samples in a separate diagnostic drive."""
from pathlib import Path
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'x86'))
import serve

def patch(name,edits,folder):
    src=(ROOT/name).read_text()
    for target,replacement in edits:
        if src.count(target)!=1:raise ValueError(target)
        src=src.replace(target,replacement)
    dest=Path(folder)/Path(name).name
    dest.write_text(src)
    serve.server.public['/'+name]=str(dest.relative_to(ROOT))

def main():
    if len(sys.argv)!=2 and sys.argv[2:]!=['--full']:
        raise SystemExit('usage: thread-profile.py OUTPUT [--full]')
    args=sys.argv[2:]
    output=Path(sys.argv[1]).resolve()
    if output.exists():raise ValueError('Use a fresh profile directory')
    with tempfile.TemporaryDirectory(dir=ROOT/'build') as tmp:
        # Profiling never changes the scheduler's budget, blocks or waits.
        patch('runtime/process.mjs',[
            ('let observeFrame,reported=0;',"""let observeFrame,reported=0;
    // A named caller survives in the V8 sampling stack. Time boundaries
    // are recorded separately to cross-check per-thread attribution.
    const runners=[null,"""+','.join('function guestThread%d(pc,fuel){return run(pc,fuel)}'%i
                                     for i in range(1,33))+"""];
    let times=[],events=[],thread,begin=0,wasmAt=0;
    const micros=()=>Math.round(performance.now()*1000);
    function switched(){
        const id=tasks.current.id;
        if(id===thread)return;
        if(thread!==undefined)times[thread]=(times[thread]||0)+wasmMs-wasmAt;
        thread=id;wasmAt=wasmMs;
        events.push(micros(),thread);
    }
    function snapshot(){
        switched();
        const end=micros();
        times[thread]=(times[thread]||0)+wasmMs-wasmAt;
        const profile={begin,end,origin:performance.timeOrigin,times,events,
            tasks:tasks.threads.map(t=>[t.id,t.blocks,t.start,t.wait?.reason])};
        times=[];events=[end,thread];begin=end;wasmAt=wasmMs;
        return profile;
    }
    switched();"""),
            ('pc=result.pc;slice=blocks+apiCalls;','pc=result.pc;switched();slice=blocks+apiCalls;'),
            ('try{pc=run(pc,Math.min','try{pc=(runners[thread]??run)(pc,Math.min'),
            ('observeFrame({frame:reported,','observeFrame({threadProfile:snapshot(),frame:reported,')
        ],tmp)
        patch('worker/play-native.mjs',[
            ('const {frame}=current;',"""const {frame}=current;
            if(anchor!==undefined&&frame-anchor>=175){
                const {events,...info}=current.threadProfile;
                for(let i=0;i<events.length;i+=4000)postMessage({event:'residency',
                    frame,offset:i,spans:events.slice(i,i+4000)});
                postMessage({event:'threads',frame,length:events.length,...info});
            }""")
        ],tmp)
        sys.argv=['serve.py','--test','phase1','--profile','--port','0','--timeout','1000','--out',str(output),*args]
        serve.main()

if __name__=='__main__':main()
