"""Measure a fresh 32-bit launch and a local Chrome worker. No game entry launch."""
import subprocess as sp, time,resource,signal,psutil,http.server,threading,tempfile,sys,json,shutil
from pathlib import Path
d=Path('.bench/4b')/sys.argv[1]
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
t=time.monotonic()
r=sp.run([d/'probe32'],capture_output=True,check=True)
elapsed=time.monotonic()-t
print('native startup through tests and exit ms',elapsed*1000,'peak KiB',resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,r.stdout.decode().strip(),flush=True)
assert b'probe=1 unwind=321' in r.stdout
for n,reason in enumerate([1,1,2,3]):
    r=sp.run([d/'probe32',str(n)],capture_output=True)
    print('native negative',n,r.returncode,r.stderr.decode().strip(),flush=True)
    assert r.returncode==-signal.SIGILL and f'reason={reason}'.encode() in r.stderr
print(sp.check_output(['google-chrome','--version']).decode().strip())
done=threading.Event()
result={}
class Server(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def end_headers(self):
        self.send_header('Cross-Origin-Opener-Policy','same-origin')
        self.send_header('Cross-Origin-Embedder-Policy','require-corp')
        self.send_header('Cache-Control','no-store')
        super().end_headers()
    def do_GET(self):
        if self.path=='/probe.wasm':
            self.send_response(200);self.send_header('Content-Type','application/wasm')
            self.send_header('Content-Length',str((d/'probe.wasm').stat().st_size));self.end_headers()
            with (d/'probe.wasm').open('rb') as f:shutil.copyfileobj(f,self.wfile)
            return
        if self.path=='/':mime,data='text/html',b'<script>new Worker("worker.js")</script>'
        elif self.path=='/worker.js':mime,data='text/javascript',Path(__file__).with_name('worker.js').read_bytes()
        else:return self.send_error(404)
        self.send_response(200);self.send_header('Content-Type',mime);self.end_headers();self.wfile.write(data)
    def do_POST(self):
        if self.headers.get('Origin')!=origin or self.path not in ('/result','/error'):return self.send_error(403)
        result[self.path]=self.rfile.read(min(int(self.headers['Content-Length']),8192)).decode()
        self.send_response(204);self.end_headers();done.set()
with http.server.ThreadingHTTPServer(('127.0.0.1',0),Server) as server,tempfile.TemporaryDirectory(dir=d) as profile:
    origin='http://127.0.0.1:'+str(server.server_port)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    with (d/'chrome.log').open('wb') as log:
        chrome=sp.Popen(['google-chrome','--headless=new','--no-first-run','--disable-background-networking',
                         '--user-data-dir='+str(Path(profile).resolve()),origin],stdout=log,stderr=log)
        p=psutil.Process(chrome.pid)
        peak=0;deadline=time.monotonic()+180
        try:
            while not done.wait(.01):
                assert time.monotonic()<deadline and chrome.poll() is None
                rss=0
                for proc in [p,*p.children(recursive=True)]:
                    try:rss+=proc.memory_info().rss
                    except psutil.NoSuchProcess:pass
                peak=max(peak,rss)
        finally:chrome.terminate();chrome.wait(timeout=10);server.shutdown()
print('Chrome process tree sampled peak RSS KiB',peak//1024)
assert '/result' in result,result
print(result['/result'])
(d/'startup.json').write_text(result['/result'])
