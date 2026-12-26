"""Local, isolated Chrome profile. Serve only the benchmark artifacts."""
from pathlib import Path
import http.server, threading, tempfile, subprocess as sp, sys, re, json
d=Path('.bench/stage3')
assert re.fullmatch('[a-z0-9-]+',sys.argv[1])
out=d/sys.argv[1]
out.mkdir()
done=threading.Event()
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def end_headers(self):
        self.send_header('Cross-Origin-Opener-Policy','same-origin')
        self.send_header('Cross-Origin-Embedder-Policy','require-corp')
        self.send_header('Cache-Control','no-store')
        super().end_headers()
    def do_GET(self):
        if self.path=='/':mime,file='text/html',Path(__file__).with_name('page.html')
        elif self.path=='/thread.js':mime,file='text/javascript',d/'thread.js'
        elif self.path=='/thread.wasm':mime,file='application/wasm',d/'thread.wasm'
        else:return self.send_error(404)
        data=file.read_bytes()
        self.send_response(200);self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def do_POST(self):
        if self.headers.get('Origin')!=origin or self.path not in ('/log','/result','/browser','/error'):return self.send_error(403)
        data=self.rfile.read(min(int(self.headers['Content-Length']),5000000))
        with (out/self.path[1:]).open('ab') as f:f.write(data)
        self.send_response(204);self.end_headers()
        if self.path in ('/result','/error'):done.set()
with http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler) as server,tempfile.TemporaryDirectory(dir=d) as profile:
    origin='http://127.0.0.1:'+str(server.server_port)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    with (out/'chrome.log').open('wb') as log:
        proc=sp.Popen(['google-chrome','--headless=new','--disable-background-networking','--no-first-run',
                       '--user-data-dir='+str(Path(profile).resolve()),origin],stdout=log,stderr=log)
        try:
            if not done.wait(180):raise TimeoutError(out)
        finally:proc.terminate();proc.wait(timeout=10);server.shutdown()
if (out/'error').exists():sys.exit((out/'error').read_text())
print(sp.check_output(['google-chrome','--version']).decode().strip())
print((out/'result').read_text().splitlines()[:2])
print('isolated',json.loads((out/'browser').read_text())['crossOriginIsolated'])
