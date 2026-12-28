"""Unmodified original/translated executables. No replacement of a valid trial."""
from check import d,trial,b
import subprocess,sys,csv,json,re,math
from statistics import fmean
from contextlib import contextmanager
N=120
hooks="""
const sight={events:[],frames:[],cover:[]};
const stamp=()=>performance.timeOrigin+performance.now();
for(const e of ['blur','visibilitychange','focus','pagehide'])
    window.addEventListener(e,()=>sight.events.push([stamp(),e,document.hasFocus(),document.visibilityState]));
const canvas=document.querySelector('canvas');
const observer=new IntersectionObserver(entries=>{
    for(const e of entries)sight.cover.push([performance.timeOrigin+e.time,e.intersectionRatio,e.isVisible]);
},{trackVisibility:true,delay:100,threshold:[0,1]});
observer.observe(canvas);
const raf=window.requestAnimationFrame.bind(window);
window.requestAnimationFrame=cb=>raf(t=>{
    if(Number.isInteger(Module.framesDone)){
        const r=canvas.getBoundingClientRect();
        sight.frames.push([stamp(),document.hasFocus(),document.visibilityState,
            document.elementFromPoint(r.left+r.width/2,r.top+r.height/2)===canvas]);
    }
    cb(t);
});
"""
b.page=b.page.replace('var Module=',hooks+'var Module=').replace('status,output,split','sight,status,output,split')
class Invalid(Exception): pass
def trace(label,start,end):
    with (d/(label+'.x11')).open() as f:
        rows=[list(map(float,row)) for row in list(csv.reader(f))[1:] if start<=float(row[0])<=end]
    bad=[row for row in rows if row[1:]!=[1,1,0,0,0]]
    times=[start]+[row[0] for row in rows]+[end]
    gap=max(b-a for a,b in zip(times,times[1:]))
    print(label,'X11',len(rows),'samples, focus lost',sum(not r[1] or r[5]>0 for r in rows),
          'invisible',sum(not r[2] for r in rows),'covered',sum(bool(r[3] or r[4]) for r in rows),
          'max gap ms %.3f'%gap,'window',start,end)
    if bad or not rows or gap>100:raise Invalid(('X11',bad[:3],gap))

@contextmanager
def monitor(label,title):
    with (d/(label+'.x11')).open('x') as log:
        proc=subprocess.Popen([d/'watch',title],stdout=log)
        try:yield
        finally:
            if proc.poll() is None:proc.terminate()
            proc.wait(5)
def windows(label,mode):
    with monitor(label,'top down lights'):
        cpu=trial.trial(label,768,17,N,exe='timed/'+mode+'.exe')
    text=(d/(label+'.log')).read_text()
    a,b,c,e=map(int,re.search(r'^CLOCK (.+)$',text,re.M)[1].split())
    start,end=[(q-116444736000000000)/10000 for q in ((a<<32)+b,(c<<32)+e)]
    ticks,hz=map(int,re.search(r'^BENCH (.+)$',text,re.M)[1].split()[-2:])
    wall=1000*ticks/(N*hz)
    assert abs(end-start-N*wall)<25
    paths=None
    if mode=='fast':
        paths=[int(i,16) for i in re.search(r'^PATHS (.+)$',text,re.M)[1].split()]
        print(label,'PATHS',*paths)
    trace(label,start,end)
    return dict(cpu=cpu,wall=wall,paths=paths)

def web(label,mode):
    with monitor(label,'Top Down Lights'):
        try:r=b.browser(mode,label,False,N)
        except AssertionError:
            if (d/(label+'.json')).exists():
                err=json.loads((d/(label+'.json')).read_text())
                if err.get('hidden') or 'hidden, clipped' in str(err.get('error')):raise Invalid('visibility')
            raise
    s=r['sight']
    assert len(s['frames'])==N+13 and len(r['split'])==N
    start,end=s['frames'][12][0],s['frames'][-1][0]
    print(label,'DOM',len(s['frames']),'callbacks, events',s['events'],'canvas intersections',s['cover'])
    trace(label,start,end)
    if (any(not f or v!='visible' or not clear for t,f,v,clear in s['frames'])
        or any(not f or v!='visible' for h,w,f,v in r['split'])
        or any(start<=t<=end and (not f or v!='visible') for t,e,f,v in s['events'])):
        raise Invalid('document focus or visibility')
    cover=[e for e in s['cover'] if e[0]<=start][-1:]+[e for e in s['cover'] if start<e[0]<=end]
    if not cover or any(frac<1 or not visible for t,frac,visible in cover):raise Invalid('canvas coverage')
    active,interval=zip(*r['samples'])
    assert all(0<a<=t for a,t in r['samples'])
    p95=sorted(interval)[math.ceil(.95*N)-1]
    paths=None
    if mode=='fast':
        line,=[s for s in r['output'] if s.startswith('PATHS ')]
        paths=list(map(int,line.split()[1:]))
    host=fmean(h for h,w,f,v in r['split'])
    tick=fmean(w for h,w,f,v in r['split'])
    out=dict(active=fmean(active),p95=p95,peak=max(interval),tick=tick,
             verify=fmean(active)-tick,paths=paths)
    if mode=='fast':out.update(gl=host,guest=tick-host)
    print(label,json.dumps(out))
    return out

def run(k,part):
    path=d/f'trial{k}-{part}.result'
    if path.exists():return json.loads(path.read_text())
    kind,mode=part.split('-')
    for n in range(1,5):
        label=f'trial{k}-{part}-{n}'
        if (d/(label+'.x11')).exists():
            assert (d/(label+'.invalid')).exists(),label
            continue
        try:
            data=(windows if kind=='win' else web)(label,mode)
        except Invalid as e:
            print(label,'INVALID',e,flush=True)
            (d/(label+'.invalid')).write_text(str(e))
            raise
        data['label']=label
        path.write_text(json.dumps(data))
        print(label,'VALID')
        return data
    raise Invalid('attempt limit')
if __name__=='__main__':
    for k in range(1,4):
        orig=run(k,'win-original')
        native=run(k,'win-fast')
        direct=run(k,'web-direct')
        fast=run(k,'web-fast')
        assert native['paths']==fast['paths']
        ratio=fast['active']/orig['wall']
        nw=native['wall']/orig['wall']
        print('trial',k,'native/orig %.5f web/orig %.5f web/direct %.5f p95 %.5f'%(
              nw,ratio,fast['active']/direct['active'],fast['p95']),
              'PASS' if max(nw,ratio)<=5 and fast['p95']<=33.3 else 'FAIL')
