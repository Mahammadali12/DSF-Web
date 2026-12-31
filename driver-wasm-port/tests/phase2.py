"""Compare the original integer overlay with the same tuned driver and shader helpers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
BASE='a061684'
ORDER=['1-on','1-off','2-off','2-on','3-on','3-off']

def git(*args):
    return subprocess.check_output(['git','-C',ROOT.parent,*args]).decode().strip()

def worker(name):
    return git('show',BASE+':driver-wasm-port/worker/'+name)+'\n'

def replace(source,old,new,n=1):
    if source.count(old)!=n:raise ValueError(old)
    return source.replace(old,new)

def one(folder,on,entry):
    sys.path.insert(0,str(ROOT/'x86'))
    import serve
    server=serve.server
    # Isolate the changed table entries. Both arms keep shaderLookup,
    # shaderUpload and clearFourth, and use the identical tuned dispatcher.
    code=worker('x86-worker.mjs')
    if not on:
        for old,new in [('x86/regions','x86/shader'),('x86/link','x86/shader-link'),
                        ('manifest.slots','manifest.slots??{}'),('hooks.entered.value!==layout.entry','false'),
                        ('hooks.calls.value','0'),('manifest.cBlocks','0')]:
            code=replace(code,old,new,2 if old in ('x86/regions','hooks.calls.value') else 1)
    play=replace(worker('play-native.mjs'),'hooks.calls.value','hooks.calls?.value??0')
    play=replace(play,"event:'cost',frame,","event:'cost',frame,cCalls:hooks.calls?.value??0,")
    with tempfile.TemporaryDirectory(dir=ROOT/'build') as tmp:
        for name,src in [('x86-worker.mjs',code),('play-native.mjs',play)]:
            path=Path(tmp)/name
            path.write_text(src)
            server.public['/worker/'+name]=str(path.relative_to(ROOT))
        seen=set()
        class Receipt(server.Handler):
            def do_GET(self):
                uri=self.path.partition('?')[0]
                if uri=='/' or uri.endswith(('.json','.mjs','.wasm','.bin')):seen.add(uri)
                super().do_GET()
        server.Handler=Receipt
        print(json.dumps(dict(event='variant',on=on,base=BASE,harness=git('rev-parse','HEAD'))),flush=True)
        sys.argv=['serve.py','--test','entry' if entry else 'phase1','--port','0','--timeout','900','--out',str(folder)]
        try:serve.main()
        finally:
            files={}
            for url in sorted(seen):
                path=ROOT/server.public.get(url,url[1:])
                if path.is_file():
                    with path.open('rb') as f:files[url]=hashlib.file_digest(f,'sha256').hexdigest()
            print(json.dumps(dict(event='files',sha256=files)),flush=True)

def series(folder):
    folder.mkdir(parents=True,exist_ok=False)
    env=dict(os.environ,DSF_MUTE='0',DSF_LOW_DETAIL='0',__NV_PRIME_RENDER_OFFLOAD='1',
             __GLX_VENDOR_LIBRARY_NAME='nvidia')
    for arm in ORDER:
        print('Starting',arm,flush=True)
        with (folder/(arm+'.log')).open('xb') as log:
            subprocess.run([sys.executable,'-B',__file__,'--one',arm.split('-')[1],str(folder/arm)],
                           env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
        print('Completed',arm,flush=True)

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder',type=Path)
    cli.add_argument('--one',choices=['on','off'])
    cli.add_argument('--entry',action='store_true')
    args=cli.parse_args()
    if args.one:one(args.folder.resolve(),args.one=='on',args.entry)
    else:series(args.folder.resolve())
