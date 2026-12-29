"""Local replay only. Expose named files and accept bounded results from this origin."""
import http.server, threading, subprocess, os, sys, json, shutil, re, tempfile, time
from pathlib import Path

src=Path(__file__).resolve().parent
trace=Path('.bench')/sys.argv[1]/'trace'
out=Path('.bench')/sys.argv[2]
out.mkdir(mode=0o700)
web=Path('.bench/web')
live=Path('driver-wasm-port/build/renderer')
done=threading.Event()
options=dict(warm=int(sys.argv[3]),count=int(sys.argv[4]),backend=sys.argv[5] if len(sys.argv)>5 else 'gl')
options['first']=min(int(p.stem) for p in trace.glob('*.bin') if int(p.stem))
if options['backend']=='live':
    options['backend']='gl'
    web=live
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def end_headers(self):
        self.send_header('Cross-Origin-Opener-Policy','same-origin')
        self.send_header('Cross-Origin-Embedder-Policy','require-corp')
        self.send_header('Cache-Control','no-store')
        super().end_headers()
    def do_GET(self):
        name=self.path[1:]
        if name=='':
            data=f"""<script type=module>
const worker=new Worker('worker.mjs',{{type:'module'}});
worker.onerror=e=>fetch('error',{{method:'POST',body:e.message+' '+e.filename+' '+e.lineno}});
worker.postMessage({json.dumps(options)});
</script>""".encode()
            self.send_response(200); self.send_header('Content-Type','text/html');self.end_headers();self.wfile.write(data)
            return
        if re.fullmatch('[0-9]+[.]bin',name):path=trace/name
        elif name=='worker.mjs' and web==live:path=Path('driver-wasm-port/tools/replay-frames.mjs')
        elif name=='reference.mjs':path=src/'worker.mjs'
        elif name in ('worker.mjs','feed.mjs','stats.mjs','gpu.mjs'):path=src/name
        elif name in ('host.mjs','host.wasm','sm3.mjs','gpu.wasm','commands.mjs','commands.wasm'):path=web/name
        else: return self.send_error(404)
        if not path.exists():return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type',{'.wasm':'application/wasm','.mjs':'text/javascript'}.get(path.suffix,'application/octet-stream'))
        self.send_header('Content-Length',str(path.stat().st_size)); self.end_headers()
        try:
            with path.open('rb') as f:shutil.copyfileobj(f,self.wfile)
        except (BrokenPipeError,ConnectionResetError):pass
    def do_POST(self):
        name=self.path[1:]
        if self.headers.get('Origin')!=origin or not re.fullmatch('error|log|result.json|[0-9]+[.]png',name):return self.send_error(403)
        data=self.rfile.read(min(int(self.headers['Content-Length']),5000000))
        with (out/name).open('ab') as f:f.write(data)
        self.send_response(204);self.end_headers()
        if name in ('error','result.json'):done.set()

with http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler) as server, tempfile.TemporaryDirectory(dir='.bench') as profile:
    origin='http://127.0.0.1:'+str(server.server_port)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    flags=os.environ.get('CHROME_FLAGS','--headless=new --use-angle=gl --enable-webgl-developer-extensions').split()
    if os.getenv('DSF_TRACE'):
        flags.extend(['--trace-startup=devtools.timeline,v8,disabled-by-default-v8.cpu_profiler',
                      '--trace-startup-format=json','--trace-startup-duration=7',
                      '--trace-startup-file='+str((out/'chrome.json').resolve())])
    cmd=['google-chrome','--user-data-dir='+str(Path(profile).resolve()),'--no-first-run','--disable-background-networking','--disable-default-apps','--no-default-browser-check',*flags,origin]
    print(cmd,options,flush=True)
    with (out/'chrome.log').open('wb') as f:
        p=subprocess.Popen(cmd,stdout=f,stderr=f)
        try:
            if not done.wait(240):raise TimeoutError(out)
            if os.getenv('DSF_TRACE') and not (out/'error').exists():
                # A fast replay may end before Chrome drains the trace.
                for _ in range(150):
                    if (out/'chrome.json').is_file():
                        try:
                            json.loads((out/'chrome.json').read_bytes())
                            break
                        except json.JSONDecodeError:
                            pass
                    time.sleep(.1)
                else:
                    raise TimeoutError('No completed Chrome trace in '+str(out))
        finally:
            p.terminate();p.wait(timeout=10);server.shutdown()
    if (out/'error').exists():sys.exit((out/'error').read_text())
    print(json.loads((out/'result.json').read_text())['summary'])
