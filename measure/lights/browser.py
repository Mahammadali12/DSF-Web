"""Isolated Chrome process per run. Serve only generated browser artifacts on loopback."""
import json,os,subprocess as sp,tempfile,time,threading,errno,shutil
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from trial import d
from compare import compare

page="""<!doctype html><meta charset=utf-8><title>Top Down Lights — standalone check</title>
<style>body{background:#151822;color:#ddd;font-family:sans-serif}</style>
<canvas id="canvas" width="800" height="450"></canvas>
<script>
const output=[];
const send=(url,body)=>fetch(url,{method:'POST',body});
function fail(msg){send('/done',JSON.stringify({error:String(msg),output}));}
addEventListener('error',e=>fail(e.message+' '+e.filename+':'+e.lineno));
addEventListener('unhandledrejection',e=>fail(e.reason));
console.log=console.warn=console.error=(...args)=>output.push(args.join(' '));
var Module={
    canvas:document.querySelector('canvas'), params:PARAMS, parts:[], samples:[],
    onAbort:fail,
    complete:async function(status){
        if(this.parts.length)await send('/pixels',new Blob(this.parts));
        await send('/done',JSON.stringify({status,output,samples:this.samples,completed:this.framesDone,hidden:this.hidden}));
    }
};
</script><script src="/MODE.js"></script>"""

@contextmanager
def fresh_profile():
    profile=tempfile.mkdtemp(prefix='lights-chrome-')
    try:
        yield profile
    finally:
        # Chrome may still have a child writing the profile immediately
        # after the parent exits. Require actual removal, with bounded retries.
        for attempt in range(50):
            try:shutil.rmtree(profile)
            except OSError as e:
                if e.errno!=errno.ENOTEMPTY or attempt==49:raise
            time.sleep(.1)
            if not Path(profile).exists():break
        assert not Path(profile).exists(),profile

def browser(mode,label,check,frames,snapshot=False):
    assert mode in ('strict','fast','direct','replay','repaired')
    cfg=[768,17,int(check),frames]
    result={}
    done=threading.Event()
    class Request(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            if self.path=='/':
                data=page.replace('PARAMS',json.dumps(cfg)).replace('MODE',mode).encode()
                mime='text/html'
            elif self.path in ('/'+mode+'.wasm','/'+mode+'.js'):
                data=(d/'web'/self.path[1:]).read_bytes()
                mime='application/wasm' if self.path.endswith('.wasm') else 'application/javascript'
            else:return self.send_error(404)
            self.send_response(200)
            self.send_header('Content-Type',mime)
            self.send_header('Cross-Origin-Opener-Policy','same-origin')
            self.send_header('Cross-Origin-Embedder-Policy','require-corp')
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def do_POST(self):
            length=int(self.headers['Content-Length'])
            if not 0<length<100_000_000:return self.send_error(400)
            payload=self.rfile.read(length)
            if self.path=='/pixels' and (check or snapshot):(d/(label+'.bin')).write_bytes(payload)
            elif self.path=='/done':
                result.update(json.loads(payload))
                # Preserve the log even if profile cleanup later raises.
                (d/(label+'.json')).write_text(json.dumps(result,indent=1))
            else:return self.send_error(400)
            self.send_response(204)
            self.end_headers()
            if self.path=='/done':done.set()
    with ThreadingHTTPServer(('127.0.0.1',0),Request) as http,fresh_profile() as profile:
        threading.Thread(target=http.serve_forever,daemon=True).start()
        cmd=['google-chrome','--user-data-dir='+profile,'--no-first-run','--no-default-browser-check',
             '--disable-background-networking','--disable-component-update','--disable-sync',
             '--disable-extensions','--ozone-platform=x11','--use-gl=angle','--use-angle=gl',
             '--window-size=980,660',f'http://127.0.0.1:{http.server_port}/']
        with (d/(label+'.chrome')).open('wb') as log:
            proc=sp.Popen(cmd,stdout=log,stderr=log)
            try:
                assert done.wait(180),'timeout waiting for browser result'
            finally:
                http.shutdown()
                if proc.poll() is None:proc.terminate()
                proc.wait(15)
    print(label,*(x for x in result['output'] if x.startswith(('GPU','PATHS','TRAP'))),flush=True)
    assert result.get('status')==0 and len(result['samples'])==frames,(result.get('error'),result['output'][-6:])
    if mode not in ('replay','repaired'):
        assert not result['hidden'] and result['completed']==frames+(0 if check else 12)
        print(label,'completed',result['completed'],'visible, profile removed',flush=True)
        if check:compare(label)
    return result
if __name__=='__main__':
    for m in ('strict','fast'):browser(m,'fixed-'+m,True,24)
