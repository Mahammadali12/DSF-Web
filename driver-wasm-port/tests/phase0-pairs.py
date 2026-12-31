"""Alternate the Phase 0 workers against one static browser build and drive trace."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REVS = {'before': '9f3ca765eb818f571d215fffae0c4114baa431bd',
        'after': '521fa8cd9d1c19f6032a9abb97741f354947863c'}
SOURCES = ('html/index-native.html', 'tests/free-drive.mjs')
FRAMES = 1001
# Preserve the first 120 Presents of the original trace. Coast between
# subsequent accelerator bursts to avoid outrunning the loaded highway.
TRACE = [[0,True],[120,False],[300,True],[360,False],[540,True],[600,False],[780,True],[840,False]]

def git(*args):
    return subprocess.check_output(['git', '-C', ROOT.parent, *args])

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def run_one(label, folder):
    sys.path.insert(0, str(ROOT/'x86'))
    import serve
    server = serve.server
    rev = REVS[label]
    # Keep the game worker and renderer byte-for-byte identical to the
    # requested commit. Only the page gets the shared test instrumentation.
    with tempfile.TemporaryDirectory(dir=ROOT/'build') as tmp:
        tmp = Path(tmp)
        names = git('ls-tree','-r','--name-only',rev,'driver-wasm-port/worker',
                    'driver-wasm-port/runtime').decode().splitlines()
        sources = [name.removeprefix('driver-wasm-port/') for name in names if name.endswith('.mjs')]
        for name in [*sources,*SOURCES]:
            data = git('show', rev+':driver-wasm-port/'+name)
            if name=='worker/native-page.mjs':
                page=data.decode()
                for old,new in [
                    ('world===120:world>=9001',f'world==={FRAMES}:world>=9001'),
                    ('controls({postMessage(m){', 'let traceFrame=0,trace=null,watch;const actions=new Map('+json.dumps(TRACE)+'); controls({postMessage(m){if(trace)trace.push([traceFrame,m]);'),
                    ("started=d.time;tap('ArrowUp',true);", "if(held){report({event:'error',message:'Menu input persisted into drive'});return}trace=[];started=d.time;"),
                    ('world++;\n            if(params.has', """traceFrame=world++;
            if(actions.has(traceFrame))tap('ArrowUp',actions.get(traceFrame));
            clearTimeout(watch);
            watch=setTimeout(()=>report({event:'error',message:'No driving Present for 90s',frame,trace}),90000);
            if(params.has"""),
                    ("report({event:'finished',frame,world,draws});\n            return;", "report({event:'finished',frame,world,draws,trace});\n            return;")
                ]:
                    if page.count(old)!=1:raise ValueError(old)
                    page=page.replace(old,new)
                data=page.encode()
            if name=='tests/free-drive.mjs':
                if (ROOT/name).read_bytes()!=data:raise ValueError('Changed fixture')
                continue
            dst=tmp/name
            dst.parent.mkdir(exist_ok=True)
            dst.write_bytes(data)
            server.public['/' if name=='html/index-native.html' else '/'+name]=str(dst.relative_to(ROOT))
        requested=set()
        base=server.Handler
        class Observed(base):
            def do_GET(self):
                url=self.path.split('?')[0]
                if url=='/' or url.endswith(('.wasm','.mjs','.bin','.json')):
                    requested.add(url)
                super().do_GET()
        server.Handler=Observed
        print(json.dumps(dict(event='variant',revision=rev,label=label,frames=FRAMES,
                              harness=git('rev-parse','HEAD').decode().strip())),flush=True)
        sys.argv=['serve.py','--test','free','--port','0','--timeout','900','--out',str(folder)]
        try:
            serve.main()
        finally:
            hashes={url:digest(ROOT/server.public.get(url,url.lstrip('/'))) for url in sorted(requested)}
            print(json.dumps(dict(event='files',sha256=hashes)),flush=True)

def series(path):
    path.mkdir(parents=True,exist_ok=False)
    env=dict(os.environ,DSF_LOW_DETAIL='0',DSF_MUTE='0',__NV_PRIME_RENDER_OFFLOAD='1',
             __GLX_VENDOR_LIBRARY_NAME='nvidia')
    for pair in range(1,4):
        for label in REVS:
            folder=path/f'{pair}-{label}'
            print('Starting',folder,flush=True)
            with folder.with_suffix('.log').open('x') as log:
                result=subprocess.run([sys.executable,'-B',__file__,label,str(folder)],
                                      stdout=log,stderr=subprocess.STDOUT,env=env)
            print('Exit',result.returncode,folder,flush=True)
            if result.returncode:raise SystemExit(result.returncode)

if __name__=='__main__':
    if len(sys.argv)==2:series(Path(sys.argv[1]).resolve())
    else:run_one(sys.argv[1],Path(sys.argv[2]).resolve())
