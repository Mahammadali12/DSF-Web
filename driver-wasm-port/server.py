"""Read-only local origin. No guest execution or frame processing occurs here."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json, re, hashlib

PORT=5192
HERE=Path(__file__).resolve().parent
BUILD=HERE/'build'
manifest=json.loads((BUILD/'files.json').read_text())
rows=manifest['files']
fingerprint=hashlib.sha256(json.dumps(rows,sort_keys=True,separators=(',',':')).encode()).hexdigest()
if fingerprint!='4621d2f59d4ef3764e7306296d85fa8afb04ab90d6e9aca872003460b7717102':
    raise ValueError('Unrecognized game file manifest')
assets=sorted(rows)
public={'/':'index.html',**{'/runtime/'+p.name:'runtime/'+p.name for p in (HERE/'runtime').glob('*.mjs')}}
for name in ('dispatch.bin','layout.json','driver.wasm','video-decoder.wasm','files.json','missing.json'):
    public['/build/'+name]='build/'+name
for name in ('host.mjs','host.wasm'):
    public['/worker/'+name]='build/renderer/'+name
mime={'.html':'text/html; charset=utf-8','.json':'application/json','.wasm':'application/wasm','.mjs':'text/javascript'}
class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def end_headers(self):
        for header,value in [('Cross-Origin-Opener-Policy','same-origin'),('Cross-Origin-Embedder-Policy','require-corp'),
                             ('Cross-Origin-Resource-Policy','same-origin'),('X-Content-Type-Options','nosniff'),
                             ('Content-Security-Policy',"default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'unsafe-inline'; frame-ancestors 'none'"),
                             ('Cache-Control','no-store')]:
            self.send_header(header,value)
        super().end_headers()
    def do_GET(self):
        host=self.headers.get('Host')
        if host not in (f'localhost:{PORT}',f'127.0.0.1:{PORT}') or self.headers.get('Sec-Fetch-Site','none') not in ('none','same-origin'):
            return self.send_error(403)
        if self.headers.get('Origin','http://'+host)!='http://'+host:return self.send_error(403)
        uri=self.path.partition('?')[0]
        m=re.fullmatch(r'/asset/([0-9]{1,4})',uri)
        if m and int(m[1])<len(assets):
            name=assets[int(m[1])]
            path=HERE.parent/name
            r=re.fullmatch('bytes=([0-9]{1,10})-([0-9]{1,10})',self.headers.get('Range',''))
            if not r:return self.send_error(416)
            a,b=map(int,r.groups())
            size=rows[name][0]
            if a>b or b>=size or b-a>=1048576:return self.send_error(416)
        elif re.fullmatch(r'/build/cold(?:[.]bin|-[0-9]{1,3}[.]wasm)',uri):
            path=BUILD/uri.rsplit('/',1)[1]
        elif uri in public:
            path=HERE/public[uri]
        elif re.fullmatch(r'/worker/[^/]+\.mjs',uri):
            path=HERE/uri[1:]
        elif re.fullmatch(r'/renderer/[^/]+\.mjs',uri):
            path=HERE/uri[1:]
        elif re.fullmatch(r'/html/[^/]+\.html',uri):
            path=HERE/uri[1:]
        elif re.fullmatch(r'/build/(?:x86|renderer)/.+',uri):
            path=HERE/uri[1:]
        else:return self.send_error(404)
        if path.resolve()!=path or not path.is_file():return self.send_error(404)
        with path.open('rb') as f:
            if m:
                if path.stat().st_size!=size:return self.send_error(409)
                f.seek(a)
                data=f.read(b-a+1)
                self.send_response(206)
                self.send_header('Content-Range',f'bytes {a}-{b}/{size}')
            else:
                data=f.read()
                self.send_response(200)
            self.send_header('Content-Type',mime.get(path.suffix,'application/octet-stream'))
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            self.wfile.write(data)
if __name__=='__main__':
    ThreadingHTTPServer(('127.0.0.1',PORT),Handler).serve_forever()
