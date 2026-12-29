"""Local static files and optional receipts for the isolated browser test."""
from pathlib import Path
import argparse
import json
import sys
import os
import subprocess
import tempfile
import threading

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import server

for sub,files in {
    'worker':['x86-worker.mjs','native-page.mjs','play-native.mjs','renderer-worker.mjs','pcm.mjs','shared.mjs','draw.mjs'],
    'build/x86':['regions.wasm','regions.json','link.wasm'],
    'build/renderer':['host.wasm','host.mjs','movies.wasm','movies.mjs'],
}.items():
    for file in files:
        server.public[f'/{sub}/{file}']=f'{sub}/{file}'
server.public['/']='html/index-native.html'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=5193)
    parser.add_argument('--test',choices=['entry','menu','drive'])
    parser.add_argument('--out',type=Path)
    parser.add_argument('--timeout',type=int,default=150)
    args=parser.parse_args()
    complete=threading.Event()
    successful=False
    class Handler(server.Handler):
        def log_message(self,*args):pass
        def do_POST(self):
            nonlocal successful
            if not args.test or self.headers.get('Origin')!=origin:
                return self.send_error(403)
            size=int(self.headers['Content-Length'])
            if self.path=='/audit' and size<65536:
                data=json.loads(self.rfile.read(size))
                print(json.dumps(data),flush=True)
                done=data['event'] in ('error','startup','finished')
                if done:
                    successful=(data['event']=='startup' and args.test=='entry' and data['reason']=='Budget'
                                or data['event']=='finished' and args.test!='entry')
            elif args.out and self.path.startswith('/shot/') and self.path[6:].isdigit() and size<3000000:
                (args.out/(self.path[6:]+'.png')).write_bytes(self.rfile.read(size))
                done=False
            else:
                return self.send_error(400)
            self.send_response(204)
            self.end_headers()
            if done:complete.set()
    with server.ThreadingHTTPServer(('127.0.0.1',args.port),Handler) as http:
        server.PORT=http.server_address[1]
        origin=f'http://127.0.0.1:{server.PORT}'
        print(origin,flush=True)
        if not args.test:
            http.serve_forever()
            return
        if args.out:args.out.mkdir(exist_ok=True,parents=True)
        threading.Thread(target=http.serve_forever,daemon=True).start()
        with tempfile.TemporaryDirectory(dir=ROOT/'build') as profile:
            cmd=['google-chrome','--headless=new','--user-data-dir='+profile,'--no-first-run',
                 '--no-default-browser-check','--disable-background-networking','--use-angle=gl',
                 '--autoplay-policy=no-user-gesture-required',origin+'/?audit&'+args.test]
            chrome=subprocess.Popen(cmd)
            try:
                if not complete.wait(args.timeout):raise TimeoutError('Browser milestone not reached')
                if not successful:raise SystemExit(1)
            finally:
                chrome.terminate()
                chrome.wait(timeout=10)
                http.shutdown()

if __name__=='__main__':main()
