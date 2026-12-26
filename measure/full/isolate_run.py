"""Interleave diagnostic steps on a single pinned Chrome worker."""
from pathlib import Path
import http.server, json, os, shutil, statistics, subprocess as sp, tempfile, threading
d=Path('.bench/4b2')
event=threading.Event()
result={}
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def end_headers(self):
        self.send_header('Cross-Origin-Opener-Policy','same-origin')
        self.send_header('Cross-Origin-Embedder-Policy','require-corp')
        super().end_headers()
    def do_GET(self):
        paths={'/worker.js':Path(__file__).with_name('isolate.js'),'/ids':d/'diag.json',
               '/expected':Path('.bench/stage2/original.bin'),'/diag.wasm':d/'diag.wasm'}
        if self.path not in paths and self.path!='/':return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type',{'/':'text/html','/worker.js':'text/javascript'}.get(self.path,'application/octet-stream'))
        self.end_headers()
        if self.path=='/':return self.wfile.write(b'<script>new Worker("worker.js")</script>')
        with paths[self.path].open('rb') as f:shutil.copyfileobj(f,self.wfile)
    def do_POST(self):
        if self.headers.get('Origin')!=origin or self.path not in ('/done','/error'):return self.send_error(403)
        result[self.path]=self.rfile.read(min(int(self.headers['Content-Length']),100000)).decode()
        self.send_response(204);self.end_headers();event.set()
print(sp.check_output(['google-chrome','--version']).decode().strip(),os.sched_getaffinity(0))
with http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler) as server,tempfile.TemporaryDirectory(dir=d) as profile:
    origin='http://127.0.0.1:'+str(server.server_port)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    with (d/'chrome.log').open('wb') as log:
        proc=sp.Popen(['google-chrome','--headless=new','--disable-background-networking','--no-first-run',
                       '--user-data-dir='+str(Path(profile).resolve()),origin],stdout=log,stderr=log)
        try:assert event.wait(120)
        finally:proc.terminate();proc.wait(timeout=10);server.shutdown()
assert '/done' in result,result
(d/'isolate.json').write_text(result['/done'])
print('verified every fixture, elapsed ns per 1048576 calls',result['/done'])
labels=['original image','memory and stack inline','other operations inline','local CFG','restrict context',
        'dead flags','inline RET','direct entry','explicit locals vs restrict']
for name,rows in json.loads(result['/done']).items():
    print(name,'median ns/call, saved vs preceding step, paired median saving [quartiles]')
    prev=None
    for title,col in zip(labels,zip(*rows,strict=True),strict=True):
        if title==labels[-1]:prev=[row[4] for row in rows]
        med=statistics.median(col)/1048576
        print(title,round(med,4),end=' ')
        if prev:
            delta=[(a-b)/1048576 for a,b in zip(prev,col)]
            print(round(statistics.median(prev)/1048576-med,4),[round(x,4) for x in statistics.quantiles(delta)])
        else:print()
        prev=col
