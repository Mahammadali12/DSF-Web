"""Run identical fixtures on both i386 binaries and a Chrome Wasm worker."""
from pathlib import Path
import http.server, threading, tempfile, subprocess as sp, json, struct, hashlib, os
import sys
d=Path(sys.argv[1]) if len(sys.argv)>1 else Path('.bench/stage2')
cases=len(json.loads((d/'scores.json').read_text()))
rounds=9
options=dict(cases=cases,rounds=rounds)
done=threading.Event()
results={}
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def end_headers(self):
        self.send_header('Cross-Origin-Opener-Policy','same-origin')
        self.send_header('Cross-Origin-Embedder-Policy','require-corp')
        super().end_headers()
    def do_GET(self):
        if self.path=='/':mime,data='text/html',b'<script>new Worker("worker.js")</script>'
        elif self.path=='/worker.js':mime,data='text/javascript',Path(__file__).with_name('worker.js').read_bytes()
        elif self.path=='/options':mime,data='application/json',json.dumps(options).encode()
        elif self.path=='/bench.wasm':mime,data='application/wasm',(d/'bench.wasm').read_bytes()
        else:return self.send_error(404)
        self.send_response(200);self.send_header('Content-Type',mime);self.end_headers();self.wfile.write(data)
    def do_POST(self):
        if self.headers.get('Origin')!=origin or self.path not in ('/check','/done','/error'):return self.send_error(403)
        results[self.path]=self.rfile.read(min(int(self.headers['Content-Length']),4000000))
        self.send_response(204);self.end_headers()
        if self.path!='/check':done.set()
print(sp.check_output(['google-chrome','--version']).decode().strip(),options)
print('affinity',os.sched_getaffinity(0))
with http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler) as server,tempfile.TemporaryDirectory(dir=d) as profile:
    origin='http://127.0.0.1:'+str(server.server_port)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    with (d/'chrome.log').open('wb') as log:
        proc=sp.Popen(['google-chrome','--headless=new','--disable-background-networking','--no-first-run',
                       '--user-data-dir='+str(Path(profile).resolve()),origin],stdout=log,stderr=log)
        try:assert done.wait(240)
        finally:proc.terminate();proc.wait(timeout=10);server.shutdown()
assert '/error' not in results,results.get('/error')
times=dict(original=[],native=[],wasm=json.loads(results['/done']))
check=results['/check']
stride,rem=divmod(len(check),cases+1)
assert stride and not rem
(d/'wasm.bin').write_bytes(check)
for k in range(rounds):
    for name in (['native','original'] if k%2 else ['original','native']):
        data=sp.check_output([d/name])
        assert len(data)==len(check)+4*cases
        snapshots=data[:stride]
        row=[]
        for i in range(cases):
            p=stride+(stride+4)*i
            snapshots+=data[p:p+stride]
            row.append(struct.unpack_from('<I',data,p+stride)[0])
        if k==0:(d/(name+'.bin')).write_bytes(snapshots)
        assert snapshots==check,(name,k,next(i for i,(a,b) in enumerate(zip(snapshots,check)) if a!=b))
        times[name].append(row)
print('all fixtures byte-identical',stride,'bytes each, SHA256 of initial + outputs',hashlib.sha256(check).hexdigest())
print('ns per 1048576 calls',times)
(d/'times.json').write_text(json.dumps(times))
