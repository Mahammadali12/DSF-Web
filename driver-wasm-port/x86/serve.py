"""Local static files and optional receipts for the isolated browser test."""
from pathlib import Path
import argparse
import json
import sys
import os
import subprocess
import tempfile
import threading
import time
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import server

for sub,files in {
    'worker':['full-worker.mjs','x86-worker.mjs','native-page.mjs','play-native.mjs','renderer-worker.mjs','pcm.mjs','shared.mjs','draw.mjs','profile.mjs','planar-decoder.mjs'],
    'build/x86':['full.wasm','full.json','tuned.wasm','shader.wasm','shader.json','shader-link.wasm'],
    'build/renderer':['host.wasm','host.mjs','movies.wasm','movies.mjs'],
}.items():
    for file in files:
        server.public[f'/{sub}/{file}']=f'{sub}/{file}'
server.public['/']='html/index-native.html'

def power_state():
    # Linux exposes power policy and supply state independently of Chrome.
    # No settings are changed. Missing platform data stays absent.
    cpu=Path('/sys/devices/system/cpu/cpu0/cpufreq')
    fields={'preference':cpu/'energy_performance_preference',
            'maximumKHz':cpu/'scaling_max_freq','governor':cpu/'scaling_governor'}
    for battery in Path('/sys/class/power_supply').glob('BAT*'):
        fields[battery.name+'Percent']=battery/'capacity'
        fields[battery.name+'Status']=battery/'status'
    result={}
    for key,path in fields.items():
        try:result[key]=path.read_text().strip()
        except OSError:pass
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=5193)
    parser.add_argument('--test',choices=['entry','menu','drive','free','benchmark','cinematic','story','packets','phase1'])
    parser.add_argument('--out',type=Path)
    parser.add_argument('--timeout',type=int,default=150)
    parser.add_argument('--profile',action='store_true',help='Take a DevTools sample in the disposable driving test')
    parser.add_argument('--breakdown',action='store_true',help='Measure every guest and API call separately (adds substantial overhead)')
    parser.add_argument('--dispatch',action='store_true',help='Count indirect dispatcher entries over 90 driving frames')
    parser.add_argument('--full',action='store_true',help='Use only the full recompile for guest execution')
    args=parser.parse_args()
    if args.full and args.dispatch:parser.error('--dispatch requires the old engine')
    if args.test=='phase1':
        args.breakdown=True
        if os.getenv('DSF_LOW_DETAIL')=='1' or os.getenv('DSF_MUTE')=='1':
            parser.error('Use default detail and audio for Phase 1')
    if args.test=='benchmark' and args.breakdown:parser.error('Keep per-call profiling separate from gate measurements')
    if args.dispatch:
        if args.test not in ('drive','free'):parser.error('--dispatch requires a short driving test')
        subprocess.run([ROOT/'.venv/bin/python','-B','x86/count.py'],check=True,cwd=ROOT)
    if args.profile and (args.test not in ('drive','free','phase1') or not args.out):parser.error('--profile requires a driving test and --out')
    profiler=None
    profile_end=None
    if args.profile and args.test=='phase1':
        profile_end=args.out.resolve()/'stop-profile'
        if profile_end.exists():parser.error('Use a fresh profiling folder')
    if args.test in ('free','benchmark','phase1'):
        server.public['/tests/free-drive.mjs']='tests/free-drive.mjs'
    if args.test=='packets':
        server.public['/worker/native-page.mjs']='tests/packets.mjs'
    complete=threading.Event()
    successful=False
    saved_hash=None
    restarted=False
    dispatch_done=False
    final_shot=None
    class Handler(server.Handler):
        def log_message(self,*args):pass
        def do_GET(self):
            if self.path!='/tests/seed':return super().do_GET()
            if (args.test not in ('free','benchmark','phase1') or self.headers.get('Sec-Fetch-Site')!='same-origin'
                    or self.headers.get('Host')!=origin[7:] or self.headers.get('X-Test-Seed')!='1'):
                return self.send_error(403)
            seed=ROOT.parent/'Ubisoft/Driver San Francisco/player/savegames/autosave.dat'
            if not seed.is_file() or seed.resolve()!=seed or seed.stat().st_size!=19704:
                return self.send_error(404)
            self.send_response(200)
            self.send_header('Content-Type','application/octet-stream')
            self.send_header('Content-Length','19704')
            self.end_headers()
            self.wfile.write(seed.read_bytes())
        def do_POST(self):
            nonlocal successful,profiler,saved_hash,dispatch_done,final_shot
            if not args.test or self.headers.get('Origin')!=origin:
                return self.send_error(403)
            size=int(self.headers['Content-Length'])
            if self.path=='/audit' and size<65536:
                data=json.loads(self.rfile.read(size))
                if data['event'] in ('throttle','finished'):data['power']=power_state()
                print(json.dumps(data),flush=True)
                if data['event']=='saved' and data['key'].endswith('autosave.dat'):
                    saved_hash=data['hash']
                if data['event']=='dispatch':
                    dispatch_done=data['total']>0 and data['to']-data['from']>=90
                if args.profile and data['event']=='throttle' and not profiler:
                    debug=(Path(profile)/'DevToolsActivePort').read_text().splitlines()[0]
                    env=dict(os.environ,DSF_TEST_DEBUG=debug,DSF_TEST_ORIGIN=origin,
                             DSF_TEST_WORKER='/worker/full-worker.mjs' if args.full else '/worker/x86-worker.mjs',DSF_TEST_PROFILE=str(args.out.resolve()/'worker.cpuprofile'))
                    if profile_end:env['DSF_PROFILE_END']=str(profile_end)
                    profiler=subprocess.Popen(['node','tests/sample-worker.mjs'],cwd=ROOT,env=env)
                done=data['event'] in ('error','startup','finished')
                if done:
                    successful=(data['event']=='startup' and args.test=='entry' and data['reason']=='Budget'
                                or data['event']=='finished' and args.test!='entry')
                    if successful and args.out and args.test in ('free','benchmark','phase1') and data['frame']%60==0:
                        final_shot=args.out/(str(data['frame'])+'.png')
                if restarted and data['event']=='restored' and data['key'].endswith('autosave.dat'):
                    done=True
                    successful=data['size']==19704 and data['hash']==saved_hash
                    print(json.dumps(dict(event='restartCheck',matched=successful,size=data['size'])),flush=True)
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
            print(json.dumps(dict(event='test',run=uuid.uuid4().hex,mode=args.test,full=args.full,power=power_state(),
                  lowDetail=os.getenv('DSF_LOW_DETAIL')=='1',mute=os.getenv('DSF_MUTE')=='1',silentOutput=True,
                  instrumented=args.profile or args.breakdown or args.dispatch)),flush=True)
            cmd=['google-chrome','--headless=new','--mute-audio','--user-data-dir='+profile,'--no-first-run',
                 '--no-default-browser-check','--disable-background-networking','--use-angle=gl',
                 '--autoplay-policy=no-user-gesture-required',origin+'/?audit&'+args.test+('&DSF_MUTE=1' if os.getenv('DSF_MUTE')=='1' else '')+('&lowDetail' if os.getenv('DSF_LOW_DETAIL')=='1' else '')]
            if args.profile:cmd.insert(1,'--remote-debugging-port=0')
            if args.test in ('cinematic','story'):cmd[1:1]=['--enable-logging=stderr','--log-level=2']
            if args.full:cmd[-1]+='&full'
            if args.breakdown:cmd[-1]+='&breakdown'
            if args.dispatch:cmd[-1]+='&dispatch'
            def launch():
                chrome=subprocess.Popen(cmd)
                try:
                    for _ in range(args.timeout):
                        if complete.wait(1):break
                        if chrome.poll() is not None:
                            raise RuntimeError(f'Chrome exited before the test finished ({chrome.returncode})')
                    else:raise TimeoutError('Browser milestone not reached')
                    if not successful:raise SystemExit(1)
                    # convertToBlob finishes asynchronously. Keep Chrome alive
                    # after the last timed Present until its PNG has arrived.
                    if final_shot is not None:
                        deadline=time.monotonic()+10
                        while not final_shot.is_file():
                            if time.monotonic()>=deadline:
                                raise TimeoutError('Missing final screenshot '+str(final_shot))
                            time.sleep(.02)
                finally:
                    try:
                        if profile_end and profiler:
                            profile_end.touch()
                            profiler.wait(timeout=30)
                    finally:
                        chrome.terminate()
                        chrome.wait(timeout=10)
            try:
                launch()
                if args.dispatch and not dispatch_done:raise RuntimeError('Missing dispatch counts')
                if args.profile and (not profiler or profiler.wait(timeout=20)):raise RuntimeError('Profiler failed')
                if args.test=='drive':
                    if not saved_hash:raise RuntimeError('Missing Story autosave')
                    restarted=True
                    successful=False
                    complete.clear()
                    cmd[-1]=origin+'/?audit&mute'+('&full' if args.full else '')
                    launch()
            finally:
                http.shutdown()

if __name__=='__main__':main()
